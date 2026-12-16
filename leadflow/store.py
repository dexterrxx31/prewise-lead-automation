import contextlib
import fcntl
import json
import os
import sqlite3
import time
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS leads (
    id TEXT PRIMARY KEY, source TEXT NOT NULL, status TEXT NOT NULL, owner TEXT,
    contact TEXT NOT NULL, fields TEXT NOT NULL, decision TEXT NOT NULL,
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL, expires_at TEXT
);
CREATE TABLE IF NOT EXISTS identities (
    kind TEXT NOT NULL, value TEXT NOT NULL, lead_id TEXT NOT NULL REFERENCES leads(id),
    PRIMARY KEY (kind, value)
);
CREATE TABLE IF NOT EXISTS inbox (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, event_id TEXT NOT NULL,
    digest TEXT NOT NULL, body TEXT, result TEXT,
    UNIQUE (source, event_id)
);
CREATE TABLE IF NOT EXISTS activity (
    id INTEGER PRIMARY KEY, lead_id TEXT NOT NULL REFERENCES leads(id),
    event INTEGER REFERENCES inbox(id), kind TEXT NOT NULL, detail TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox (
    id INTEGER PRIMARY KEY, event INTEGER NOT NULL UNIQUE REFERENCES inbox(id),
    lead_id TEXT NOT NULL REFERENCES leads(id), kind TEXT NOT NULL,
    payload TEXT NOT NULL, next_status TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS deliveries (
    action_id INTEGER PRIMARY KEY REFERENCES outbox(id), delivered_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS bookings (
    lead_id TEXT PRIMARY KEY REFERENCES leads(id), slot TEXT UNIQUE NOT NULL,
    provider TEXT NOT NULL DEFAULT 'Google Meet', state TEXT NOT NULL DEFAULT 'simulated'
);
CREATE TABLE IF NOT EXISTS reviews (
    lead_id TEXT PRIMARY KEY REFERENCES leads(id), priority TEXT NOT NULL,
    reason TEXT NOT NULL, opened_at TEXT NOT NULL, accepted_at TEXT
);
CREATE TABLE IF NOT EXISTS errors (
    id INTEGER PRIMARY KEY, event INTEGER NOT NULL REFERENCES inbox(id),
    stage TEXT NOT NULL, reason TEXT NOT NULL, at TEXT NOT NULL
);
"""

TRANSITIONS = {
    "new": {"qualifying"},
    "qualifying": {"scored"},
    "scored": {"clarifying", "followup_sent", "booking_pending", "booked", "parked", "review"},
    "clarifying": {"qualifying", "parked", "review"},
    "followup_sent": {"qualifying", "review"},
    "booking_pending": {"booked", "review"},
    "booked": {"review"},
    "parked": {"qualifying", "review"},
    "review": set(),
    "opted_out": set(),
}


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def retry_write(operation):
    for attempt in range(3):
        try:
            return operation()
        except (sqlite3.OperationalError, OSError):
            if attempt == 2:
                raise
            time.sleep(0.05 * 2 ** attempt)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.spool = self.path.with_name(self.path.name + ".recovery")

    @contextlib.contextmanager
    def worker(self):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        lock_path = self.path.with_name(self.path.name + ".worker")
        descriptor = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        with os.fdopen(descriptor, "rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    @contextlib.contextmanager
    def connect(self):
        descriptor = os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600)
        os.close(descriptor)
        with contextlib.closing(sqlite3.connect(self.path, timeout=0.5)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys = ON")
            db.executescript(SCHEMA)
            with db:
                yield db

    def defer(self, event, digest, stage):
        # Separate filesystem queue for errors that SQLite could not record.
        import tempfile

        self.spool.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = self.spool / f"{digest}.json"
        if target.exists():
            return
        descriptor, temporary = tempfile.mkstemp(dir=self.spool)
        try:
            with os.fdopen(descriptor, "w") as handle:
                handle.write(dump({"event": event, "digest": digest, "stage": stage}))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)

    @staticmethod
    def log(db, lead_id, event, kind, detail, now):
        db.execute("INSERT INTO activity(lead_id,event,kind,detail,at) VALUES(?,?,?,?,?)",
                   (lead_id, event, kind, dump(detail), now))

    def transition(self, db, lead_id, event, status, now, expires=None):
        previous = db.execute("SELECT status FROM leads WHERE id=?", (lead_id,)).fetchone()["status"]
        if previous == status:
            return
        if status not in TRANSITIONS[previous] and status != "opted_out":
            raise ValueError(f"invalid transition: {previous} -> {status}")
        db.execute("UPDATE leads SET status=?, updated_at=?, expires_at=? WHERE id=?",
                   (status, now, expires, lead_id))
        self.log(db, lead_id, event, "transition", {"from": previous, "to": status}, now)

    @staticmethod
    def error(db, event, stage, reason, now):
        db.execute("INSERT INTO errors(event,stage,reason,at) VALUES(?,?,?,?)",
                   (event, stage, reason, now))
