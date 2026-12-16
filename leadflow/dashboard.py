import json
import os
from html import escape
from pathlib import Path
from string import Template
from tempfile import NamedTemporaryFile

from .intake import IntakeError


TEMPLATE = Path(__file__).with_name("dashboard.html")


def row_html(lead):
    score = json.loads(lead["decision"])
    label = score.get("label", "Pending")
    status = lead["status"].replace("_", " ")
    confidence = score.get("confidence")
    if confidence is not None:
        confidence = f"{confidence:.0%}"
    priority = lead["priority"] if lead["status"] == "review" and not lead["accepted_at"] else None
    reason = lead["reason"] if lead["status"] == "review" else ", ".join(score.get("reasons", []))
    values = (
        lead["id"], lead["source"].title(), label, confidence, status.title(),
        priority.title() if priority else None, lead["owner"], reason,
    )
    cells = "".join(f"<td>{escape(str(value) if value else 'n/a')}</td>" for value in values)
    return f'<tr data-status="{escape(status)}">{cells}</tr>'


def export_dashboard(store, path):
    path = path.resolve()
    if path.suffix.lower() != ".html" or path == store.path.resolve() or (
        path.exists() and store.path.exists() and path.samefile(store.path)
    ):
        raise IntakeError("dashboard output must be an HTML file separate from the database")
    leads = []
    if store.path.exists():
        with store.connect() as db:
            leads = db.execute(
                """SELECT l.id,l.source,l.status,l.owner,l.decision,r.priority,r.reason,r.accepted_at
                   FROM leads l LEFT JOIN reviews r ON l.id=r.lead_id
                   ORDER BY CASE WHEN l.status='review' AND r.accepted_at IS NULL
                             THEN CASE WHEN r.priority='high' THEN 0 ELSE 1 END ELSE 2 END,
                             l.updated_at DESC,l.id"""
            ).fetchall()
    summary = {
        "Leads": len(leads),
        "Hot leads": sum(json.loads(lead["decision"]).get("label") == "Hot" for lead in leads),
        "Waiting for review": sum(lead["status"] == "review" and not lead["accepted_at"] for lead in leads),
        "Booked": sum(lead["status"] == "booked" for lead in leads),
    }
    statuses = sorted({lead["status"].replace("_", " ") for lead in leads})
    html = Template(TEMPLATE.read_text()).substitute(
        summary="".join(f"<div><dt>{label}</dt><dd>{total}</dd></div>" for label, total in summary.items()),
        options="".join(f'<option value="{escape(status)}">{escape(status.title())}</option>' for status in statuses),
        rows="\n".join(map(row_html, leads)),
    )
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(html)
            file.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)
    return path
