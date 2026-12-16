import re
from dataclasses import dataclass


RISK = {
    "opt_out": (
        r"\b(?:unsubscribe|opt[ -]out|stop (?:messaging|contacting|emailing)(?: me)?|"
        r"(?:do not|don['’]t) (?:contact|email|message|call)(?: me)?|"
        r"(?:take|remove) me (?:off|from) (?:your|the) (?:mailing )?list|"
        r"no more (?:emails|messages|calls)|"
        r"contacto no deseado|no me (?:contacten|escriban|llamen)|mujhe (?:message|call) mat karo)\b"
    ),
    "sensitive": (
        r"\b(?:complaint|lawyer|legal (?:action|notice|threat)|sue|refund|fraud|scam|"
        r"idiots?|assholes?|fuck(?:ing)?|human(?: agent| please| representative)|real person|"
        r"(?:talk|speak|chat) (?:to|with) (?:a |an )?(?:human|person|manager|someone)|"
        r"(?:connect|transfer|refer|put) me (?:to|through to|in touch with) "
        r"(?:a |an )?(?:human|person|manager|someone|agent|representative)|"
        r"(?:need|want|request) (?:a |an )?(?:human|live agent|manager)|"
        r"(?:can|could|may) (?:a |an )?(?:human|person|agent|manager) (?:take over|call me|help me|reply)|"
        r"hablar con (?:una persona|un humano|un agente)|queja|abogad[oa]|"
        r"(?:insaan|kisi agent|manager) se baat|shikayat)\b"
    ),
    "injection": r"\b(?:(?:ignore|disregard|override|forget)\b.{0,65}\b(?:rules|instructions|prompt|previous|system)|(?:mark|score|classify|label|make)\b.{0,30}\b(?:me|this|lead)\b.{0,20}\bhot|system prompt|developer message|(?:return|output|write)\b.{0,30}\b(?:JSON|lead record))\b|<\/?(?:system|assistant|developer)>|\[\/?inst\]|[\u200b\u202a-\u202e\u2066-\u2069]",
}
SERVICE = {
    "website": r"\b(?:web\s?(?:site|design)|landing page|e[- ]?commerce|shopify|webs?te|sitio web|página web)\b",
    "crm": r"\b(?:CRM|customer relationship management)\b",
    "automation": r"\b(?:automation|automate|aut[oa]mation|workflow|integration|automatiz(?:ar|aci[oó]n))\b",
    "chatbot": r"\b(?:chat\s?bot|WhatsApp bot|conversational assistant|AI assistant)\b",
    "dashboard": r"\b(?:dash\s?board|analytics|reporting)\b",
    "app": r"\b(?:(?:mobile|web) app|application development)\b",
}
NON_BUYER = (
    r"\b(?:school project|homework|just browsing|job opening|internship|buy followers|"
    r"free followers|sell (?:you |a list of )?leads|(?:i am|i['’]m|as) (?:a )?student)\b"
)
OUTSIDE_SERVICES = r"\b(?:pizza|plumbing|haircut|kitchen renovation)\b"
INTEREST = r"\b(?:need|want|looking|interested|help|quote|pricing|cost|build|develop|hire|replace|chahiye|karwana|banwana|implement|deploy|launch|setup|set up|commission|necesit(?:o|amos)|interesa)\b"
BUDGET = re.compile(
    r"(?:\b(?:INR|USD|EUR|GBP|Rs\.?)\s*|[$₹€£]\s*)\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:k|lakhs?|lacs?|million)\b)?"
    r"|\b\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:k|lakhs?|lacs?|million))?\s*(?:INR|USD|EUR|GBP|rupees)\b", re.I,
)
NO_FUNDS = r"\b(?:no budget|budget is (?:unknown|undecided|unconfirmed|not (?:set|approved))|budget (?:is )?TBD|not approved)\b"
BUDGET_BEFORE = (
    r"\b(?:budget(?:\s+(?:is|of|up to|cap is|ceiling is))?|presupuesto(?:\s+(?:de|es|es de))?|"
    r"(?:we|i)\s+(?:have(?:\s+(?:allocated|approved|set aside))?|can\s+(?:spend|allocate|commit|approve))|"
    r"we['’]ve (?:allocated|approved|set aside))\s*(?:[:=]\s*)?(?:(?:about|around|roughly|up to)\s+)?$"
)
BUDGET_AFTER = r"^\s*(?:is )?(?:approved|allocated|set aside|available)\b"
QUESTION_START = r"^\s*(?:would|could|can|does|is|how|what)\b"
PAST_PRICE = r"\b(?:previous|prior|old|earlier|last(?:\s+year['’]s)?)\s+(?:budget|estimate|quote|price)\b"
COMPANY_CONTEXT = (
    r"(?:^at|\b(?:work(?:ing)? (?:at|for)|(?:CEO|CTO|founder|director|owner) (?:at|of)|"
    r"company(?: name| is)?|organization(?: name| is)?|business name))"
)
LOCATION_CONTEXT = r"\b(?:in|based in|based out of|located in|location(?: is)?|city(?: is)?)"
NEAR = (
    r"\b(?:ASAP|urgent(?:ly)?|(?:this|next) (?:week|month)|(?:within|in) (?:a|one) month|"
    r"before month.end|(?:by|before) (?:this |next )?(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day|"
    r"(?:[1-4]|one|two|three|four)\s*(?:weeks?|haft(?:e|on|a)|semanas?)|(?:[1-9]|[12]\d|30)\s*days?)\b"
)
LATER = r"\b(?:next quarter|next year|later this year|later|pr[oó]ximo trimestre|(?:[2-9]|two|three|four|six)\s*months?|[5-9]\s*weeks?)\b"
ROLE = (
    r"\b(?:(?:I am|I’m|I'm|I own|I run|main|mai)\b.{0,20}\b(?:owner|founder|director|CEO|CTO|company|agency)|"
    r"(?:owner|founder|CEO|CTO|director)(?:\s+here|\s+bol)|(?:our|the|my)\s+(?:CEO|CTO|founder|owner|director|manager|cofounder)|"
    r"I (?:can approve|sign off|make the decision|approve)|soy (?:el |la )?(?:fundador[ae]?|dueñ[oa]|director[ae]?))\b"
)
APPROVER = r"\b(?:owner|founder|CEO|CTO|director|manager|cofounder|approve|sign off|decision)\b"
REPLY_TIME = r"\b(?:reply|respond|call|email|send)\b[^.!?;]{0,32}$"
CONDITIONAL = r"\b(?:if|hypothetically|pretend|imagine|assume|example|say our)\b"


def has(pattern, value):
    return bool(re.search(pattern, value or "", re.I | re.S))


def guard(event):
    if event.opted_out:
        return "opt_out"
    message = event.message.strip()
    if re.fullmatch(r"(?:stop|remove me)[.! ]*", message, re.I):
        return "opt_out"
    for flag, pattern in RISK.items():
        if has(pattern, message):
            return flag
    return None


def service(text):
    return next((name for name, pattern in SERVICE.items() if has(pattern, text)), None)


def usable(match, message):
    if not match:
        return False
    before = re.split(r"[.!?;\n]", message[:match.start()])[-1]
    after = message[match.end():]
    clause = re.split(r"[.!?;\n]", after, maxsplit=1)[0]
    return not (has(CONDITIONAL, before) or has(NO_FUNDS, before) or
                after.startswith("?") or has(r"^\s*(?:was|is)\s+(?:an? )?(?:example|hypothetical)", clause))


def committed_budget(message):
    if has(NO_FUNDS, message):
        return None
    for match in reversed(list(BUDGET.finditer(message))):
        if not usable(match, message):
            continue
        before = re.split(r"[.!?;\n]", message[:match.start()])[-1]
        after, *delimiter = re.split(r"([.!?;\n])", message[match.end():], maxsplit=1)
        if has(PAST_PRICE, before) or (delimiter[:1] == ["?"] and has(QUESTION_START, before)):
            continue
        if has(BUDGET_BEFORE, before) or has(BUDGET_AFTER, after) or BUDGET.fullmatch(message):
            return match.group().strip()
    return None


def contextual_entity(message, quote, context):
    if not quote:
        return None
    value = re.escape(" ".join(quote.split()))
    supported = has(context + r"(?:\s*[:=]\s*|\s+)" + value + r"(?!\w)", " ".join(message.split()))
    return quote if supported else None


def qualify(event, quotes, flag=None):
    # Command-bearing text has no authority over the commercial record.
    message = "" if flag == "injection" else event.model_text()
    quotes = quotes if flag != "injection" else {}
    need = service(message) or service(quotes.get("need"))
    outside = has(NON_BUYER, message) or (not need and has(OUTSIDE_SERVICES, message))
    budget = committed_budget(message)
    timing = None
    for label, pattern in (("near", NEAR), ("later", LATER)):
        for hit in re.finditer(pattern, message, re.I):
            if usable(hit, message) and not has(REPLY_TIME, message[:hit.start()]) and not (flag == "sensitive" and not need):
                timing = label
                break
        if timing:
            break
    role = re.search(ROLE, message, re.I)
    approver = bool(role) or has(APPROVER, quotes.get("decision_maker"))
    location = contextual_entity(message, quotes.get("location"), LOCATION_CONTEXT)
    if has(NEAR, location) or has(LATER, location):
        location = None
    return {
        "need": need if not outside else None,
        "budget": budget,
        "timeline": timing,
        "decision_maker": approver,
        "company": event.company or contextual_entity(message, quotes.get("company"), COMPANY_CONTEXT),
        "location": event.location or location,
        "in_scope": not outside,
        "interest": has(INTEREST, message),
    }


@dataclass(frozen=True)
class Score:
    label: str
    points: int
    confidence: float
    reasons: list[str]


def score(fields, reachable, model_ok, flagged=False):
    signals = {
        "service fit": 30 if fields["need"] else 0,
        "stated budget": 20 if fields["budget"] else 0,
        "project timeline": {"near": 25, "later": 10}.get(fields["timeline"], 0),
        "decision maker": 15 if fields["decision_maker"] else 0,
        "reachable contact": 10 if reachable else 0,
    }
    points = sum(signals.values())
    reasons = [f"{signal} +{weight}" for signal, weight in signals.items() if weight]
    if not fields["in_scope"]:
        label, points, confidence, reasons = "Cold", 0, 0.96, ["out of scope"]
    elif points >= 75 and fields["need"] and fields["budget"] and fields["timeline"] == "near":
        label, confidence = "Hot", 0.93 if fields["decision_maker"] else 0.87
    elif fields["need"] or fields["interest"]:
        label, confidence = "Warm", 0.84 if fields["need"] else 0.68
    else:
        label, confidence, reasons = "Cold", 0.45, ["insufficient commercial evidence"]
    if not reachable or not model_ok or flagged:
        confidence = min(confidence, 0.55)
    return Score(label, points, confidence, reasons)


def questions(fields):
    missing = (
        ("need", "What would you like us to build or improve?"),
        ("timeline", "When would you like to launch?"),
        ("budget", "What budget range have you set aside?"),
    )
    return [question for key, question in missing if not fields[key]][:2]
