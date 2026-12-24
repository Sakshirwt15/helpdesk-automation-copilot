"""Rule-based intent + slot extraction.

This is the local stand-in for watsonx Assistant's intent classifier, so the whole project can
run and be tested offline. In the watsonx setup, Assistant does the NLU and calls the REST
endpoints directly; the same intents and slots are mirrored in docs/assistant-actions.md.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

# (regex, weight). The intent with the highest total weight wins; below MIN_SCORE -> "unknown".
PATTERNS: dict[str, list[tuple[str, int]]] = {
    "human_handoff": [
        (r"\b(human|real person|live agent|representative)\b", 3),
        (r"\b(talk|speak|connect me|transfer)\b.*\b(agent|someone|support|person)\b", 3),
    ],
    "cancel": [(r"\b(cancel|never ?mind|forget it|stop)\b", 3)],
    "greeting": [(r"^\s*(hi|hello|hey|good (morning|afternoon|evening))\b[\s!.,]*\w{0,12}[\s!.]*$", 3)],
    "leave_status": [
        (r"\b(leave|time off|vacation)\b.*\b(status|approved|pending|balance|left|remaining)\b", 3),
        (r"\b(status|balance)\b.*\b(leave|time off|vacation)\b", 3),
        (r"\bhow many (leave )?days.*\b(left|remaining|have i)\b", 3),
    ],
    "leave_request": [
        (r"\b(apply|request|take|need|want|book|applying)\b.*\b(leave|time off|vacation|day off|days off)\b", 2),
        (r"\b(sick|casual|annual)\s+leave\b", 1),
        (r"\b(leave|off)\b.*\d{4}-\d{2}-\d{2}", 2),
        (r"\b(i am|i'm|i will be|i'll be)\b.*\b(sick|unwell)\b", 2),
    ],
    "password_reset": [
        (r"\b(forgot|reset|expired|locked out|change)\b.*\bpassword\b", 3),
        (r"\bpassword\b.*\b(reset|forgot|expired|locked)\b", 3),
        (r"\blocked out\b", 3),
    ],
    "ticket_status": [
        (r"\b(status|update|progress)\b.*\b(ticket|request|tck)", 3),
        (r"\btck-?\d+\b", 3),
        (r"\b(my|open) tickets?\b", 2),
    ],
    "onboarding": [(r"\b(onboard|onboarding|new hire|new joiner|joinee)\b", 3)],
    "it_ticket": [
        (r"\b(laptop|computer|pc|monitor|keyboard|mouse|vpn|wifi|wi-fi|network|printer|outlook|email|software|install|screen|battery|headset)\b", 1),
        (r"\b(not working|broken|isn'?t working|won'?t|cannot|can'?t|issue|problem|error|crash(es|ing)?|down|slow|stopped)\b", 1),
        (r"\b(raise|create|open|log)\b.*\bticket\b", 3),
        (r"\bneed\b.*\b(new|replacement)\b", 1),
    ],
    "policy_question": [
        (r"^\s*(how|what|when|where|can i|am i|do i|is there|who)\b", 3),
        (r"\b(policy|policies|rules?|entitle\w*|eligible|allowed|allowance|notice period)\b", 2),
    ],
}
MIN_SCORE = 2
PRIORITY_ORDER = [
    "human_handoff", "cancel", "greeting", "ticket_status", "leave_status", "onboarding",
    "password_reset", "leave_request", "it_ticket", "policy_question",
]

_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_TICKET_ID = re.compile(r"(?:tck-?|#)(\d+)", re.I)
_NAME = re.compile(r"\b(?:for|named|hire|joiner|joinee)\s+([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)")
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass
class NLUResult:
    intent: str
    score: int = 0
    slots: dict = field(default_factory=dict)


def classify(text: str, today: date | None = None) -> NLUResult:
    today = today or date.today()
    low = text.lower().strip()
    scores = {
        intent: sum(w for pat, w in pats if re.search(pat, low))
        for intent, pats in PATTERNS.items()
    }
    best, best_score = "unknown", 0
    for intent in PRIORITY_ORDER:  # priority order breaks ties
        if scores.get(intent, 0) > best_score:
            best, best_score = intent, scores[intent]
    if best_score < MIN_SCORE:
        best, best_score = "unknown", 0
    return NLUResult(best, best_score, extract_slots(text, today))


def extract_slots(text: str, today: date) -> dict:
    low = text.lower()
    slots: dict = {}

    dates: list[date] = []
    for y, m, d in _ISO.findall(text):
        try:
            dates.append(date(int(y), int(m), int(d)))
        except ValueError:
            pass
    if re.search(r"\btoday\b", low):
        dates.append(today)
    if re.search(r"\btomorrow\b", low):
        dates.append(today + timedelta(days=1))
    m = re.search(r"\bnext (monday|tuesday|wednesday|thursday|friday)\b", low)
    if m:
        target = _WEEKDAYS.index(m.group(1))
        delta = (target - today.weekday()) % 7 or 7
        dates.append(today + timedelta(days=delta))
    if dates:
        dates.sort()
        slots["start_date"] = dates[0].isoformat()
        slots["end_date"] = dates[-1].isoformat()

    if re.search(r"\bsick|unwell|fever\b", low):
        slots["leave_type"] = "sick"
    elif re.search(r"\bcasual\b", low):
        slots["leave_type"] = "casual"
    elif re.search(r"\b(annual|vacation|holiday)\b", low):
        slots["leave_type"] = "annual"

    t = _TICKET_ID.search(text)
    if t:
        slots["ticket_id"] = int(t.group(1))

    slots["category"] = infer_category(low)
    slots["priority"] = "high" if re.search(r"\b(urgent|asap|critical|emergency)\b", low) else "medium"

    n = _NAME.search(text)
    if n:
        slots["new_hire"] = n.group(1)
    return slots


def infer_category(low: str) -> str:
    if re.search(r"\b(vpn|wifi|wi-fi|network|internet|connection)\b", low):
        return "network"
    if re.search(r"\b(laptop|monitor|keyboard|mouse|printer|screen|battery|headset|pc|computer)\b", low):
        return "hardware"
    if re.search(r"\b(access|permission|login|account|locked|mfa)\b", low):
        return "access"
    if re.search(r"\b(software|install|outlook|email|app|crash\w*|licen[sc]e)\b", low):
        return "software"
    return "other"
