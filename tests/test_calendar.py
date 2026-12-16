import io
import json
import sqlite3
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlparse

from leadflow.__main__ import inspect
from leadflow.agent import Agent, FIELDS
from leadflow.calendar import GoogleCalendar
from leadflow.workflow import Workflow


class CalendarTransport:
    def __init__(self):
        self.events = {}
        self.inserts = []
        self.busy = [{"start": "2026-12-17T10:15:00+00:00", "end": "2026-12-17T10:45:00+00:00"}]
        self.failure = None
        self.polls = 0

    def __call__(self, request, timeout):
        assert request.get_header("Authorization") == "Bearer test-only"
        assert timeout == 5
        path = urlparse(request.full_url).path
        if path.endswith("/freeBusy"):
            assert json.loads(request.data)["items"] == [{"id": "calendar@example.test"}]
            return self.reply({"calendars": {"calendar@example.test": {"busy": self.busy}}})
        if request.get_method() == "GET":
            event_id = path.rsplit("/", 1)[1]
            if event_id not in self.events:
                self.error(request, 404)
            self.polls += 1
            return self.reply(self.events[event_id])
        payload = json.loads(request.data)
        assert urlparse(request.full_url).query == "conferenceDataVersion=1&sendUpdates=none"
        assert payload["conferenceData"]["createRequest"]["conferenceSolutionKey"]["type"] == "hangoutsMeet"
        assert "attendees" not in payload
        self.inserts.append(payload)
        event = payload | {"status": "confirmed"}
        if self.failure != "pending":
            event["conferenceData"] = {"entryPoints": [
                {"entryPointType": "video", "uri": "https://meet.google.com/abc-defg-hij"},
            ]}
        self.events[payload["id"]] = event
        if self.failure == "conflict":
            self.error(request, 409)
        return self.reply(payload | {"status": "confirmed"})

    @staticmethod
    def reply(data):
        return io.BytesIO(json.dumps(data).encode())

    @staticmethod
    def error(request, code):
        raise HTTPError(request.full_url, code, "Test response", {}, None)


class CalendarTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.transport = CalendarTransport()
        self.calendar = GoogleCalendar("calendar@example.test", "test-only", self.transport, sleep=lambda _: None)
        self.flow = Workflow(
            Path(directory.name) / "crm.sqlite",
            Agent(complete=lambda _system, _user: (json.dumps(dict.fromkeys(FIELDS)), None)),
            clock=lambda: datetime(2026, 12, 16, tzinfo=UTC),
            calendar=self.calendar,
        )

    def handle(self, event_id, message):
        return self.flow.handle("website", {
            "submission_id": event_id, "message": message, "contact": {"email": "lead@example.test"},
        })

    def offer(self):
        return self.handle("offer", "Need a website in 2 weeks. Budget INR 75000.")

    def test_offer_checks_availability_and_confirmation_uses_provider_meet_link(self):
        offer = self.offer()
        slots = offer["action"]["payload"]["slots"]
        self.assertEqual(slots, ["2026-12-17T14:00:00+00:00", "2026-12-18T10:00:00+00:00"])
        self.assertEqual(self.transport.inserts, [])

        result = self.handle("slot", "SLOT 1")
        self.assertEqual((result["route"], result["status"]), ("booking_confirmation", "booked"))
        booking = inspect(self.flow, result["lead_id"])["booking"]
        self.assertEqual((booking["state"], booking["slot"]), ("confirmed", slots[0]))
        self.assertEqual(result["action"]["payload"]["meet_url"], "https://meet.google.com/abc-defg-hij")
        self.assertEqual(len(self.transport.inserts), 1)
        self.assertGreater(self.transport.polls, 0)
        self.assertTrue(self.handle("slot", "SLOT 1")["replayed"])
        self.assertEqual(len(self.transport.inserts), 1)

    def test_slot_taken_after_offer_goes_to_review(self):
        self.offer()
        self.transport.busy.append({"start": "2026-12-17T14:00:00Z", "end": "2026-12-17T14:30:00Z"})
        result = self.handle("slot", "SLOT 1")
        self.assertEqual(result["route"], "human_review")
        self.assertNotIn("action", result)
        self.assertEqual(self.transport.inserts, [])

    def test_conflict_reconciles_existing_provider_event(self):
        self.offer()
        self.transport.failure = "conflict"
        result = self.handle("slot", "SLOT 1")
        self.assertEqual(result["route"], "booking_confirmation")
        self.assertEqual(len(self.transport.inserts), 1)

    def test_sqlite_retry_reuses_provider_event(self):
        self.offer()
        log = self.flow.store.log
        failed = False

        def fail_once(db, lead_id, event, kind, detail, now):
            nonlocal failed
            if kind == "booking" and not failed:
                failed = True
                raise sqlite3.OperationalError("write interrupted")
            log(db, lead_id, event, kind, detail, now)

        with patch.object(self.flow.store, "log", side_effect=fail_once):
            result = self.handle("slot", "SLOT 1")
        self.assertEqual(result["route"], "booking_confirmation")
        self.assertTrue(failed)
        self.assertEqual(len(self.transport.inserts), 1)

    def test_unavailable_meet_link_hands_over_without_confirmation(self):
        self.offer()
        self.transport.failure = "pending"
        result = self.handle("slot", "SLOT 1")
        self.assertEqual(result["route"], "human_review")
        self.assertNotIn("action", result)
        audit = inspect(self.flow, result["lead_id"])
        self.assertEqual(audit["review"]["reason"], "meet_link_unavailable")
        self.assertEqual(audit["errors"][0]["stage"], "calendar")
        event_id = next(item["detail"]["event_id"] for item in audit["history"] if item["kind"] == "calendar_recovery")
        self.assertIn(event_id, self.transport.events)

    def test_switching_calendar_after_offer_goes_to_review(self):
        self.offer()
        self.flow.calendar = None
        result = self.handle("slot", "SLOT 1")
        self.assertEqual(result["route"], "human_review")
        self.assertEqual(inspect(self.flow, result["lead_id"])["review"]["reason"], "calendar_changed")
        self.assertEqual(self.transport.inserts, [])
