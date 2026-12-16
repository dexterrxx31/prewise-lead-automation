import hashlib
import json
import re
import sqlite3
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from .agent import Agent
from .intake import Event, IntakeError, normalize
from .policy import NO_FUNDS, guard, has, qualify, questions, score
from .store import Store, dump, retry_write


MAX_MESSAGES = 3
MIN_CONFIDENCE = 0.70


class DeliveryError(RuntimeError):
    pass


def simulated_delivery(action):
    return None


def utc_now():
    return datetime.now(UTC).replace(microsecond=0)


class Workflow:
    def __init__(self, path, agent=None, clock=utc_now, deliver=simulated_delivery):
        self.store = Store(path)
        self.agent = agent or Agent()
        self.clock = clock
        self.deliver = deliver

    def handle(self, source, payload):
        event = normalize(source, payload)
        digest = hashlib.sha256(dump(asdict(event)).encode()).hexdigest()
        with self.store.worker():
            try:
                event_id, replayed = retry_write(lambda: self.capture(event, digest))
                self.process_pending()
                self.dispatch()
                return self.result(event_id, replayed)
            except (sqlite3.OperationalError, OSError):
                self.store.defer(asdict(event), digest, "crm_write")
                return {"route": "retry_queued", "source": source, "event_id": event.event_id}

    def capture(self, event, digest, recovery=None):
        with self.store.connect() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO inbox(source,event_id,digest,body) VALUES(?,?,?,?)",
                (event.source, event.event_id, digest, dump(asdict(event))),
            )
            row = db.execute("SELECT id,digest FROM inbox WHERE source=? AND event_id=?",
                             (event.source, event.event_id)).fetchone()
            if row["digest"] != digest:
                raise IntakeError("event id was already used for a different payload")
            if recovery:
                self.store.error(db, row["id"], recovery, "retry_from_disk", self.clock().isoformat())
            return row["id"], cursor.rowcount == 0

    def process_pending(self):
        with self.store.connect() as db:
            pending = db.execute("SELECT * FROM inbox WHERE body IS NOT NULL ORDER BY id").fetchall()
        for row in pending:
            event = Event(**json.loads(row["body"]))
            flag = guard(event)
            selection = re.fullmatch(r"slot\s+([12])[.!]?", event.message, re.I)
            extraction = self.agent.skipped(flag or "booking_reply") if flag or selection else self.agent.extract(event.model_text())
            retry_write(lambda: self.apply(row, event, extraction, flag, selection))

    def apply(self, row, event, extraction, flag, selection):
        now = self.clock()
        stamp = now.isoformat()
        event_id = row["id"]
        with self.store.connect() as db:
            aliases = event.aliases()
            matches = {
                identity["lead_id"]
                for kind, value in aliases.items()
                for identity in db.execute("SELECT lead_id FROM identities WHERE kind=? AND value=?", (kind, value))
            }
            collision = len(matches) > 1
            previous = None
            if matches and (not collision or flag == "opt_out"):
                previous = db.execute("SELECT * FROM leads WHERE id=?", (min(matches),)).fetchone()
            if collision and flag != "opt_out":
                flag = "identity_conflict"
            lead_id = previous["id"] if previous else uuid.uuid4().hex[:12]
            contact = json.loads(previous["contact"]) if previous else {}
            if not collision:
                contact.update(event.contact())
            if not previous:
                db.execute("INSERT INTO leads VALUES(?,?,?,NULL,?,?,?,?,?,NULL)",
                           (lead_id, event.source, "new", dump(contact), "{}", "{}", stamp, stamp))
                self.store.log(db, lead_id, event_id, "created", {"source": event.source}, stamp)
            db.execute("UPDATE leads SET contact=?, updated_at=? WHERE id=?", (dump(contact), stamp, lead_id))
            if not collision:
                db.executemany("INSERT OR IGNORE INTO identities VALUES(?,?,?)",
                               [(kind, value, lead_id) for kind, value in aliases.items()])
            self.store.log(db, lead_id, event_id, "input", {
                "source": event.source, "sha256": row["digest"], "characters": len(event.message),
                "contact_fields": sorted(event.contact()),
            }, stamp)
            self.store.log(db, lead_id, event_id, "extraction", extraction.audit(), stamp)
            if extraction.source == "fallback":
                self.store.error(db, event_id, "model", extraction.attempts[-1]["status"], stamp)

            status = previous["status"] if previous else "new"
            fields = qualify(event, extraction.fields, flag)
            decision = asdict(score(fields, bool(aliases or contact), extraction.ok, bool(flag)))
            if previous and (flag or selection or status in {"booking_pending", "booked", "opted_out", "review"}):
                fields = json.loads(previous["fields"])
                decision = json.loads(previous["decision"])
            elif status == "clarifying" and previous["expires_at"] > stamp and fields["in_scope"]:
                prior = json.loads(previous["fields"])
                fields = {key: value or prior[key] for key, value in fields.items()}
                if has(NO_FUNDS, event.message):
                    fields["budget"] = None
                decision = asdict(score(fields, bool(aliases or contact), extraction.ok))
            db.execute("UPDATE leads SET fields=?, decision=? WHERE id=?", (dump(fields), dump(decision), lead_id))
            if collision and flag == "opt_out":
                for match in matches - {lead_id}:
                    self.suppress(db, match, event_id, stamp)
            route = self.route(db, lead_id, event_id, status, flag, selection, fields, decision, now)
            self.store.log(db, lead_id, event_id, "decision", {
                "route": route, **decision, "service": fields["need"],
                "has_budget": bool(fields["budget"]), "timeline": fields["timeline"],
                "has_decision_maker": fields["decision_maker"],
            }, stamp)
            final_status = db.execute("SELECT status FROM leads WHERE id=?", (lead_id,)).fetchone()["status"]
            result = {
                "lead_id": lead_id, "event_id": event.event_id, "source": event.source,
                "normalized_contact_fields": sorted(event.contact()), "merged_identity": bool(previous),
                "fields": fields, "score": decision, "route": route, "status": final_status,
                "extraction": extraction.audit(), "guard": flag,
            }
            db.execute("UPDATE inbox SET body=NULL,result=? WHERE id=?", (dump(result), event_id))

    def route(self, db, lead, event, status, flag, selection, fields, decision, now):
        stamp = now.isoformat()
        if status == "opted_out" or flag == "opt_out":
            self.suppress(db, lead, event, stamp)
            return "opted_out"
        if status == "new" or status in {"parked", "clarifying", "followup_sent"}:
            self.store.transition(db, lead, event, "qualifying", stamp)
            self.store.transition(db, lead, event, "scored", stamp)
        if flag:
            return self.review(db, lead, event, flag, decision["label"], stamp)
        if status == "scored" and db.execute(
            "SELECT 1 FROM outbox WHERE lead_id=? AND state='pending'", (lead,),
        ).fetchone():
            return "action_pending"
        if status == "review":
            return "human_review"
        if status == "booked":
            return "already_booked"
        if status == "booking_pending":
            if selection:
                return self.book(db, lead, event, int(selection[1]) - 1, now, decision)
            return "awaiting_slot"
        if selection or decision["confidence"] < MIN_CONFIDENCE:
            priority_label = "Hot" if fields["budget"] and fields["timeline"] == "near" else decision["label"]
            return self.review(db, lead, event, "low_confidence", priority_label, stamp)
        if decision["label"] == "Cold":
            self.store.transition(db, lead, event, "parked", stamp)
            return "parked"
        if decision["label"] == "Hot":
            slots = self.slots(db, now)
            message = (f"Thanks for your {fields['need']} enquiry. Choose a simulated Google Meet consultation. "
                       f"Reply SLOT 1 for {slots[0]} or SLOT 2 for {slots[1]}. Times are UTC.")
            return self.enqueue(db, lead, event, "booking_offer", "booking_pending", message,
                                decision, stamp, slots=slots)
        if status == "followup_sent":
            self.store.transition(db, lead, event, "followup_sent", stamp)
            return "already_followed_up"
        missing = questions(fields)
        if status != "clarifying" and missing:
            return self.enqueue(db, lead, event, "clarification", "clarifying",
                                f"Thanks for your {fields['need']} enquiry. " + " ".join(missing),
                                decision, stamp, questions=missing)
        return self.enqueue(db, lead, event, "warm_followup", "followup_sent",
                            f"Thanks for your {fields['need']} enquiry. Reply when you would like to discuss the project.",
                            decision, stamp)

    def suppress(self, db, lead, event, stamp):
        self.store.transition(db, lead, event, "opted_out", stamp)
        db.execute("UPDATE outbox SET state='suppressed' WHERE lead_id=? AND state='pending'", (lead,))

    def review(self, db, lead, event, reason, label, now):
        self.store.transition(db, lead, event, "review", now)
        db.execute("UPDATE leads SET owner='sales_queue' WHERE id=? AND owner IS NULL", (lead,))
        db.execute("UPDATE outbox SET state='suppressed' WHERE lead_id=? AND state='pending'", (lead,))
        db.execute(
            """INSERT INTO reviews(lead_id,priority,reason,opened_at) VALUES(?,?,?,?)
               ON CONFLICT(lead_id) DO UPDATE SET reason=excluded.reason,
               priority=CASE WHEN reviews.priority='high' THEN 'high' ELSE excluded.priority END""",
            (lead, "high" if label == "Hot" or reason == "sensitive" else "normal", reason, now),
        )
        self.store.log(db, lead, event, "handover", {"reason": reason}, now)
        return "human_review"

    @staticmethod
    def slots(db, now):
        taken = {row["slot"] for row in db.execute("SELECT slot FROM bookings WHERE slot>?", (now.isoformat(),))}
        choices = []
        day = now
        while len(choices) < 2:
            day += timedelta(days=1)
            for hour in (10, 14):
                slot = day.replace(hour=hour, minute=0, second=0).isoformat()
                if slot not in taken and len(choices) < 2:
                    choices.append(slot)
        return choices

    def book(self, db, lead, event, index, now, decision):
        stamp = now.isoformat()
        offer = db.execute(
            "SELECT payload FROM outbox WHERE lead_id=? AND kind='booking_offer' AND state='sent' ORDER BY id DESC",
            (lead,),
        ).fetchone()
        slot = json.loads(offer["payload"])["slots"][index] if offer else ""
        if slot <= stamp or db.execute("SELECT 1 FROM bookings WHERE slot=?", (slot,)).fetchone():
            return self.review(db, lead, event, "slot_unavailable", "Hot", stamp)
        route = self.enqueue(db, lead, event, "booking_confirmation", "booked",
                             f"Your simulated Google Meet consultation is reserved for {slot} UTC.",
                             decision, stamp, slot=slot)
        if route != "booking_confirmation":
            return route
        db.execute("INSERT INTO bookings(lead_id,slot) VALUES(?,?)", (lead, slot))
        self.store.transition(db, lead, event, "booked", stamp)
        self.store.log(db, lead, event, "booking", {"slot": slot, "provider": "Google Meet", "simulated": True}, stamp)
        return route

    def enqueue(self, db, lead, event, kind, next_status, message, decision, now, **detail):
        count = db.execute("SELECT COUNT(*) FROM outbox WHERE lead_id=? AND state IN ('pending','sent')",
                           (lead,)).fetchone()[0]
        if count >= MAX_MESSAGES:
            return self.review(db, lead, event, "message_cap", decision["label"], now)
        db.execute("INSERT INTO outbox(event,lead_id,kind,payload,next_status) VALUES(?,?,?,?,?)",
                   (event, lead, kind, dump({"message": message, "simulated": True, **detail}), next_status))
        return kind

    def dispatch(self):
        with self.store.connect() as db:
            pending_ids = [row["id"] for row in db.execute("SELECT id FROM outbox WHERE state='pending' ORDER BY id")]
        for action_id in pending_ids:
            for attempt in range(3):
                done = retry_write(lambda: self.deliver_once(action_id))
                if done:
                    break
                time.sleep(0.05 * 2 ** attempt)

    def deliver_once(self, action_id):
        now = self.clock()
        stamp = now.isoformat()
        with self.store.connect() as db:
            action = db.execute("SELECT * FROM outbox WHERE id=?", (action_id,)).fetchone()
            if action["state"] != "pending":
                return True
            lead = db.execute("SELECT * FROM leads WHERE id=?", (action["lead_id"],)).fetchone()
            event = action["event"]
            if lead["status"] in {"opted_out", "review"}:
                db.execute("UPDATE outbox SET state='suppressed' WHERE id=?", (action_id,))
                self.store.log(db, lead["id"], event, "suppressed", {"action": action["kind"]}, stamp)
                return True
            attempts = action["attempts"] + 1
            db.execute("UPDATE outbox SET attempts=? WHERE id=?", (attempts, action_id))
            try:
                self.deliver(dict(action))
            except DeliveryError:
                self.store.error(db, event, "delivery", "simulated_delivery_error", stamp)
                if attempts < 3:
                    return False
                db.execute("UPDATE outbox SET state='failed' WHERE id=?", (action_id,))
                self.review(db, lead["id"], event, "delivery_failed", json.loads(lead["decision"])["label"], stamp)
                return True
            db.execute("INSERT INTO deliveries VALUES(?,?)", (action_id, stamp))
            db.execute("UPDATE outbox SET state='sent' WHERE id=?", (action_id,))
            expiry = (now + timedelta(hours=48)).isoformat() if action["next_status"] == "clarifying" else None
            self.store.transition(db, lead["id"], event, action["next_status"], stamp, expiry)
            self.store.log(db, lead["id"], event, "delivered", {"action": action["kind"], "simulated": True}, stamp)
            return True

    def result(self, event, replayed=False):
        with self.store.connect() as db:
            row = db.execute("SELECT result FROM inbox WHERE id=?", (event,)).fetchone()
            data = json.loads(row["result"])
            action = db.execute("SELECT kind,payload,state,attempts FROM outbox WHERE event=?", (event,)).fetchone()
            data["replayed"] = replayed
            if action:
                data["action"] = {**dict(action), "payload": json.loads(action["payload"])}
                data["status"] = db.execute("SELECT status FROM leads WHERE id=?", (data["lead_id"],)).fetchone()["status"]
                if action["state"] == "failed":
                    data["route"] = "human_review"
            return data

    def recover(self):
        count = 0
        with self.store.worker():
            for path in sorted(self.store.spool.glob("*.json")):
                entry = json.loads(path.read_text())
                event = Event(**entry["event"])
                retry_write(lambda: self.capture(event, entry["digest"], entry["stage"]))
                path.unlink()
                count += 1
            self.process_pending()
            self.dispatch()
        return count

    def expire(self):
        now = self.clock().isoformat()
        with self.store.worker(), self.store.connect() as db:
            leads = db.execute("SELECT id FROM leads WHERE status='clarifying' AND expires_at<=?", (now,)).fetchall()
            for lead in leads:
                self.store.transition(db, lead["id"], None, "parked", now)
                self.store.log(db, lead["id"], None, "clarification_expired", {"route": "parked"}, now)
        return len(leads)

    def accept_review(self, lead, owner):
        now = self.clock().isoformat()
        with self.store.worker(), self.store.connect() as db:
            cursor = db.execute(
                """UPDATE reviews SET accepted_at=?
                   WHERE lead_id=? AND accepted_at IS NULL AND
                   EXISTS(SELECT 1 FROM leads WHERE id=? AND status='review')""",
                (now, lead, lead),
            )
            if not cursor.rowcount:
                return False
            db.execute("UPDATE leads SET owner=?,updated_at=? WHERE id=?", (owner, now, lead))
            self.store.log(db, lead, None, "handover_accepted", {}, now)
        return True
