import re
import unicodedata
from dataclasses import asdict, dataclass


EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[a-z\d-]+(?:\.[a-z\d-]+)+", re.I | re.ASCII)
PHONE = re.compile(r"(?<![\w])\+\d(?:[ ().-]*\d){7,14}(?![\w])")
LOCAL_PHONE = re.compile(r"(?<![\w])(?:\(\d{3}\)|\d{3})[ .-]\d{3}[ .-]\d{4}\b")
IDENTIFIER = re.compile(r"[a-zA-Z0-9_.:-]{1,100}")
LINK = re.compile(r"\b(?:https?://|www\.)\S+", re.I)
HANDLE = re.compile(r"(?<![\w])@[\w.]+")


class IntakeError(ValueError):
    pass


def text(value, label, limit, required=False):
    if value is None and not required:
        return ""
    if not isinstance(value, str):
        raise IntakeError(f"{label} must be text")
    value = unicodedata.normalize("NFKC", value).strip()
    if len(value) > limit or (required and not value):
        raise IntakeError(f"{label} must have 1 to {limit} characters when supplied")
    return value


@dataclass(frozen=True)
class Event:
    source: str
    event_id: str
    message: str
    sender: str
    name: str
    email: str
    phone: str
    company: str
    location: str
    opted_out: bool

    def aliases(self):
        return {kind: value for kind, value in (
            ("instagram", self.sender), ("email", self.email), ("phone", self.phone),
        ) if value}

    def contact(self):
        return {key: value for key, value in asdict(self).items()
                if key in ("name", "email", "phone", "sender") and value}

    def model_text(self):
        return PHONE.sub("[phone]", EMAIL.sub("[email]", self.message))

    def audit_text(self, value, *extra_private_values):
        private = (self.name, self.sender, self.company, self.location, *extra_private_values)
        value = LINK.sub("[link]", EMAIL.sub("[email]", value))
        value = HANDLE.sub("[handle]", LOCAL_PHONE.sub("[phone]", PHONE.sub("[phone]", value)))
        for secret in sorted({item for item in private if item}, key=len, reverse=True):
            value = re.sub(r"(?<!\w)" + re.escape(secret) + r"(?!\w)", "[redacted]", value, flags=re.I)
        value = " ".join(value.split())
        return value if len(value) <= 240 else value[:237] + "..."


def normalize(source, payload):
    if not isinstance(payload, dict):
        raise IntakeError("payload must be an object")
    if source == "instagram":
        event_id = payload.get("message_id")
        sender = payload.get("sender")
        if not isinstance(sender, dict):
            raise IntakeError("sender must be an object")
        sender_id = text(sender.get("id"), "sender.id", 100, required=True)
        if not IDENTIFIER.fullmatch(sender_id):
            raise IntakeError("sender.id contains unsupported characters")
        contact = sender
        message = payload.get("text")
    elif source == "website":
        event_id = payload.get("submission_id")
        sender_id = ""
        contact = payload.get("contact", {})
        if not isinstance(contact, dict):
            raise IntakeError("contact must be an object")
        message = payload.get("message")
    else:
        raise IntakeError("source must be instagram or website")

    event_id = text(event_id, "event id", 100, required=True)
    if not IDENTIFIER.fullmatch(event_id):
        raise IntakeError("event id contains unsupported characters")
    message = text(message, "message", 1600, required=True)
    email = text(contact.get("email"), "email", 254).lower()
    phone = text(contact.get("phone"), "phone", 32)
    if email and not EMAIL.fullmatch(email):
        raise IntakeError("invalid email")
    if phone and not PHONE.fullmatch(phone):
        raise IntakeError("phone must include country code")
    found_email = EMAIL.search(message)
    found_phone = PHONE.search(message)
    email = email or (found_email.group().lower() if found_email else "")
    phone = phone or (found_phone.group() if found_phone else "")
    opted_out = payload.get("opted_out", False)
    if type(opted_out) is not bool:
        raise IntakeError("opted_out must be a boolean")
    return Event(
        source, event_id, message, sender_id,
        text(contact.get("name"), "name", 80), email,
        re.sub(r"[^+\d]", "", phone),
        text(payload.get("company"), "company", 65),
        text(payload.get("location"), "location", 65), opted_out,
    )
