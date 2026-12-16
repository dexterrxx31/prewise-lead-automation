import hashlib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta


BASE_URL = "https://www.googleapis.com/calendar/v3"
DURATION = timedelta(minutes=30)
MEET_URL = re.compile(r"https://meet\.google\.com/[a-z0-9-]+")


class CalendarError(RuntimeError):
    def __init__(self, reason, status=None, event_id=None):
        super().__init__(reason)
        self.status = status
        self.event_id = event_id


class GoogleCalendar:
    def __init__(self, calendar_id, token, open_url=urllib.request.urlopen, sleep=time.sleep):
        self.calendar_id = calendar_id
        self.reference = hashlib.sha256(calendar_id.encode()).hexdigest()[:16]
        self.events = f"/calendars/{urllib.parse.quote(calendar_id, safe='')}/events"
        self.token = token
        self.open_url = open_url
        self.sleep = sleep

    def request(self, path, payload=None):
        headers = {"Authorization": f"Bearer {self.token}"}
        data = None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(payload).encode()
        request = urllib.request.Request(BASE_URL + path, data, headers)
        for attempt in range(3):
            try:
                with self.open_url(request, timeout=5) as response:
                    result = json.load(response)
                if not isinstance(result, dict):
                    raise CalendarError("invalid_calendar_response")
                return result
            except urllib.error.HTTPError as error:
                if error.code not in {429, 500, 502, 503, 504} or attempt == 2:
                    raise CalendarError(f"calendar_http_{error.code}", status=error.code) from None
            except OSError:
                if attempt == 2:
                    raise CalendarError("calendar_unreachable") from None
            except ValueError:
                raise CalendarError("invalid_calendar_response") from None
            self.sleep(0.1 * 2 ** attempt)

    def available(self, slots):
        if not slots:
            return []
        starts = [datetime.fromisoformat(slot) for slot in slots]
        result = self.request("/freeBusy", {
            "timeMin": min(starts).isoformat(),
            "timeMax": (max(starts) + DURATION).isoformat(),
            "items": [{"id": self.calendar_id}],
        })
        try:
            calendar = next(iter(result["calendars"].values()))
            if calendar.get("errors"):
                raise CalendarError("calendar_availability_unknown")
            busy = [(datetime.fromisoformat(item["start"]), datetime.fromisoformat(item["end"]))
                    for item in calendar["busy"]]
            return [slot for slot, start in zip(slots, starts, strict=True)
                    if all(start >= end or start + DURATION <= begin for begin, end in busy)]
        except (AttributeError, KeyError, TypeError, ValueError, StopIteration):
            raise CalendarError("invalid_calendar_response") from None

    def existing_event(self, event_id):
        try:
            return self.request(f"{self.events}/{event_id}")
        except CalendarError as error:
            if error.status == 404:
                return None
            raise

    def reserve(self, lead_id, slot):
        event_id = hashlib.sha256(f"leadflow:{lead_id}".encode()).hexdigest()
        start = datetime.fromisoformat(slot)
        end = start + DURATION
        try:
            return self.reserve_event(event_id, lead_id, slot, start, end)
        except CalendarError as error:
            raise CalendarError(str(error), error.status, event_id) from None

    def reserve_event(self, event_id, lead_id, slot, start, end):
        event = self.existing_event(event_id)
        if event is None:
            if not self.available([slot]):
                raise CalendarError("slot_unavailable")
            payload = {
                "id": event_id,
                "summary": "Technology services consultation",
                "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": end.isoformat()},
                "visibility": "private",
                "extendedProperties": {"private": {"leadflowLeadId": lead_id}},
                "conferenceData": {"createRequest": {
                    "requestId": event_id,
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }},
            }
            try:
                event = self.request(f"{self.events}?conferenceDataVersion=1&sendUpdates=none", payload)
            except CalendarError as error:
                if error.status != 409:
                    raise
                event = self.existing_event(event_id)
                if event is None:
                    raise CalendarError("calendar_event_conflict") from None
        for delay in (0.15, 0.4, 0.8):
            self.verify_event(event, event_id, lead_id, start, end)
            if link := self.meet_link(event):
                return {"calendar_event_id": event_id, "meet_url": link}
            self.sleep(delay)
            event = self.existing_event(event_id)
        self.verify_event(event, event_id, lead_id, start, end)
        if link := self.meet_link(event):
            return {"calendar_event_id": event_id, "meet_url": link}
        raise CalendarError("meet_link_unavailable")

    @staticmethod
    def verify_event(event, event_id, lead_id, start, end):
        try:
            if (event["id"] == event_id
                    and event["extendedProperties"]["private"]["leadflowLeadId"] == lead_id
                    and event["status"] == "confirmed"
                    and datetime.fromisoformat(event["start"]["dateTime"]) == start
                    and datetime.fromisoformat(event["end"]["dateTime"]) == end):
                return
        except (KeyError, TypeError, ValueError):
            pass
        raise CalendarError("calendar_event_mismatch")

    @staticmethod
    def meet_link(event):
        try:
            conference = event.get("conferenceData", {})
            status = conference.get("createRequest", {}).get("status", {}).get("statusCode")
            if status == "failure":
                raise CalendarError("meet_creation_failed")
            for entry in conference.get("entryPoints", []):
                uri = entry.get("uri")
                if entry.get("entryPointType") == "video" and isinstance(uri, str) and MEET_URL.fullmatch(uri):
                    return uri
        except (AttributeError, TypeError):
            raise CalendarError("invalid_calendar_response") from None
        return None
