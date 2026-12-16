import argparse
import json
import os
import sqlite3
import sys
from pathlib import Path

from .agent import Agent
from .calendar import GoogleCalendar
from .dashboard import export_dashboard
from .intake import IntakeError, text
from .workflow import Workflow


def inspect(workflow, lead_id=None):
    with workflow.store.connect() as db:
        if lead_id is None:
            return [
                {"lead_id": row["id"], "source": row["source"], "status": row["status"],
                 "owner": row["owner"], "score": json.loads(row["decision"]).get("label")}
                for row in db.execute("SELECT * FROM leads ORDER BY rowid")
            ]
        row = db.execute("SELECT * FROM leads WHERE id=?", (lead_id,)).fetchone()
        if row is None:
            raise IntakeError("unknown lead")
        history = [{**dict(item), "detail": json.loads(item["detail"])} for item in db.execute(
            """SELECT a.kind,a.detail,a.at,i.source,i.event_id
               FROM activity a LEFT JOIN inbox i ON a.event=i.id
               WHERE a.lead_id=? ORDER BY a.id""", (lead_id,),
        )]
        review = db.execute("SELECT * FROM reviews WHERE lead_id=?", (lead_id,)).fetchone()
        booking = db.execute("SELECT * FROM bookings WHERE lead_id=?", (lead_id,)).fetchone()
        errors = db.execute(
            """SELECT DISTINCT e.id,e.stage,e.reason,e.at
               FROM errors e JOIN activity a ON a.event=e.event WHERE a.lead_id=? ORDER BY e.id""",
            (lead_id,),
        )
        return {
            **{key: row[key] for key in ("id", "source", "owner", "status", "created_at", "updated_at")},
            "contact_fields": sorted(json.loads(row["contact"])),
            "fields": json.loads(row["fields"]), "score": json.loads(row["decision"]),
            "history": history, "review": dict(review) if review else None,
            "booking": dict(booking) if booking else None, "errors": [dict(item) for item in errors],
        }


def main():
    parser = argparse.ArgumentParser(description="Local lead automation with simulated delivery")
    parser.add_argument("--db", default=os.environ.get("LEADFLOW_DB", "data/leads.sqlite"))
    parser.add_argument("--prompt", choices=("v1", "v2"), default="v2")
    commands = parser.add_subparsers(dest="command", required=True)
    intake = commands.add_parser("ingest")
    intake.add_argument("source", choices=("instagram", "website"))
    intake.add_argument("file", help="Path to payload JSON, or - for stdin")
    lookup = commands.add_parser("crm")
    lookup.add_argument("lead_id", nargs="?")
    review = commands.add_parser("accept")
    review.add_argument("lead_id")
    review.add_argument("owner")
    commands.add_parser("recover")
    commands.add_parser("expire")
    dashboard = commands.add_parser("dashboard")
    dashboard.add_argument("--out", type=Path, default=Path("artifacts/dashboard.html"))
    args = parser.parse_args()
    try:
        calendar = None
        if args.command in {"ingest", "recover"}:
            calendar_id = os.environ.get("LEADFLOW_GOOGLE_CALENDAR_ID")
            token = os.environ.get("LEADFLOW_GOOGLE_ACCESS_TOKEN")
            if bool(calendar_id) != bool(token):
                raise IntakeError("set both Google Calendar environment variables, or leave both unset")
            if calendar_id:
                calendar = GoogleCalendar(calendar_id, token)
        workflow = Workflow(args.db, Agent(args.prompt), calendar=calendar)
        if args.command == "ingest":
            payload = json.load(sys.stdin) if args.file == "-" else json.loads(Path(args.file).read_text())
            output = workflow.handle(args.source, payload)
        elif args.command == "crm":
            output = inspect(workflow, args.lead_id)
        elif args.command == "accept":
            output = {"accepted": workflow.accept_review(args.lead_id, text(args.owner, "owner", 80, required=True))}
        elif args.command == "recover":
            output = {"recovered": workflow.recover()}
        elif args.command == "dashboard":
            output = {"dashboard": str(export_dashboard(workflow.store, args.out))}
        else:
            output = {"expired": workflow.expire()}
    except (IntakeError, OSError, sqlite3.Error, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 2 if isinstance(output, dict) and output.get("route") == "retry_queued" else 0


if __name__ == "__main__":
    raise SystemExit(main())
