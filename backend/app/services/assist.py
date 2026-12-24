"""Agent Assist: while a human agent handles a chat, suggest a reply, sources and next action."""
from __future__ import annotations

import re

from ..config import settings
from ..schemas import AssistIn, AssistOut, AssistSource, NextAction
from . import llm, nlu
from .kb import get_kb


def clean(text: str) -> str:
    text = re.sub(r"^\s*[-*]\s+", "", text, flags=re.M)
    text = text.replace("**", "").replace("`", "")
    return re.sub(r"\s+", " ", text).strip()


def first_sentences(text: str, max_chars: int = 420) -> str:
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", clean(text)):
        if out and len(out) + len(s) > max_chars:
            break
        out += (" " if out else "") + s
    return out


def next_action(result: nlu.NLUResult, top_source: str | None) -> NextAction | None:
    s = result.slots
    if result.intent == "it_ticket":
        return NextAction(
            type="create_ticket",
            label=f"Create {s['category']} ticket ({s['priority']} priority)",
            payload={"category": s["category"], "priority": s["priority"]},
        )
    if result.intent == "leave_request":
        return NextAction(
            type="create_leave",
            label="Open leave request",
            payload={k: s[k] for k in ("start_date", "end_date", "leave_type") if k in s},
        )
    if result.intent == "onboarding":
        return NextAction(type="run_onboarding", label="Start onboarding workflow", payload={})
    if result.intent in ("password_reset", "policy_question") and top_source:
        return NextAction(type="send_article", label=f"Send article: {top_source}", payload={"source": top_source})
    return None


def suggest(payload: AssistIn) -> AssistOut:
    user_turns = [t.text for t in payload.conversation if t.role == "user"]
    last = user_turns[-1] if user_turns else payload.conversation[-1].text
    query = " ".join(user_turns[-2:]) or last  # last two employee messages give a bit of context

    result = nlu.classify(last)
    hits = get_kb().search(query, payload.top_k)
    good = [h for h in hits if h.score >= settings.kb_min_score]

    drafted = llm.draft_reply(last, [h.text for h in good])
    if drafted:
        by = "llm"
        reply = drafted
    else:
        by = "extractive"
        if good:
            reply = f"Hi, thanks for reaching out. {first_sentences(good[0].text)} Let me know if that helps!"
        else:
            reply = (
                "Thanks for reaching out. I couldn't find a matching policy, "
                "could you share a few more details so I can help?"
            )

    return AssistOut(
        intent=result.intent,
        suggested_reply=reply,
        drafted_by=by,
        sources=[AssistSource(source=h.source, snippet=first_sentences(h.text, 200), score=h.score) for h in good],
        next_best_action=next_action(result, good[0].source if good else None),
    )
