from datetime import date

import pytest

from app.services import nlu
from app.services.kb import get_kb

TODAY = date(2026, 1, 1)  # a Thursday


@pytest.mark.parametrize(
    "text,intent",
    [
        ("hello", "greeting"),
        ("I want to apply for leave from 2026-02-02 to 2026-02-04", "leave_request"),
        ("how do I apply for leave?", "policy_question"),
        ("how many sick days do I get", "policy_question"),
        ("my laptop is broken", "it_ticket"),
        ("VPN not working, urgent", "it_ticket"),
        ("what's the status of TCK-0003", "ticket_status"),
        ("I forgot my password", "password_reset"),
        ("can I talk to a human", "human_handoff"),
        ("start onboarding for Priya Sharma", "onboarding"),
        ("what is my leave balance", "leave_status"),
        ("purple monkey dishwasher", "unknown"),
    ],
)
def test_intents(text, intent):
    assert nlu.classify(text, TODAY).intent == intent


def test_slots():
    r = nlu.classify("sick leave from 2026-02-02 to 2026-02-04", TODAY)
    assert r.slots["start_date"] == "2026-02-02"
    assert r.slots["end_date"] == "2026-02-04"
    assert r.slots["leave_type"] == "sick"
    assert nlu.classify("I need leave tomorrow", TODAY).slots["start_date"] == "2026-01-02"
    assert nlu.classify("next monday off", TODAY).slots["start_date"] == "2026-01-05"
    assert nlu.classify("VPN down urgent", TODAY).slots["priority"] == "high"
    assert nlu.classify("VPN down", TODAY).slots["category"] == "network"


@pytest.mark.parametrize(
    "query,source",
    [
        ("how many days of sick leave do I get", "leave-policy.md#Sick leave"),
        ("forgot password reset", "password-security.md#Resetting a forgotten password"),
        ("vpn won't connect", "it-support.md#VPN not connecting"),
        ("when do laptops get replaced", "it-support.md#Laptop refresh and replacement"),
        ("what happens on the first day for a new hire", "onboarding.md#Day one checklist"),
    ],
)
def test_retrieval_top_hit(query, source):
    assert get_kb().search(query, 1)[0].source == source


def test_retrieval_irrelevant_scores_low():
    hits = get_kb().search("purple monkey dishwasher", 1)
    assert not hits or hits[0].score < 0.15
