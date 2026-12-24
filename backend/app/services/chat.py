"""Chat orchestration: intent -> (slot filling) -> action or knowledge-base answer -> reply.

Local equivalent of what watsonx Assistant actions do. Session state lives in the database,
so the conversation survives restarts and every turn is auditable.
"""
from __future__ import annotations

from datetime import date
from uuid import uuid4

from sqlalchemy.orm import Session

from ..config import settings
from ..models import ChatMessage, ChatSession, Ticket, utcnow
from ..schemas import ChatIn, ChatOut, LeaveCreate, TicketCreate
from . import leave as leave_svc
from . import nlu
from . import onboarding as onboarding_svc
from . import tickets as ticket_svc
from .assist import first_sentences
from .kb import get_kb

CAPABILITIES = (
    "I can answer HR/IT policy questions, raise IT tickets, request leave, check ticket or leave "
    "status, and start onboarding for a new hire. What do you need?"
)
SLOT_KEYS = ("start_date", "end_date", "leave_type", "ticket_id", "new_hire")


class Reply:
    def __init__(self, text: str, **extra) -> None:
        self.text = text
        self.sources: list[str] = extra.get("sources", [])
        self.actions: list[dict] = extra.get("actions", [])
        self.handoff: bool = extra.get("handoff", False)


def _kb_answer(query: str, prefix: str = "") -> Reply | None:
    hits = [h for h in get_kb().search(query, 2) if h.score >= settings.kb_min_score]
    if not hits:
        return None
    return Reply(prefix + first_sentences(hits[0].text, 600), sources=[h.source for h in hits])


def _leave(db: Session, s: ChatSession, ctx: dict, slots: dict, today: date) -> Reply:
    if "start_date" not in slots:
        ctx["pending"] = {"intent": "leave_request", "slots": slots}
        return Reply("Sure. Which date or dates do you need off? (e.g. 2026-01-05 to 2026-01-07, or 'tomorrow')")
    ctx.pop("pending", None)
    try:
        lv = leave_svc.create_leave(
            db,
            LeaveCreate(
                employee=s.employee,
                leave_type=slots.get("leave_type", "annual"),
                start_date=slots["start_date"],
                end_date=slots.get("end_date", slots["start_date"]),
            ),
            today,
        )
    except leave_svc.LeaveError as e:
        return Reply(f"I couldn't submit that: {e}")
    left = leave_svc.balances(db, s.employee, lv.start_date.year)[lv.leave_type]["remaining"]
    return Reply(
        f"Done. I submitted {lv.ref}: {lv.leave_type} leave {lv.start_date} to {lv.end_date} "
        f"({lv.days} working day(s)), pending manager approval. You have {left} {lv.leave_type} day(s) left this year.",
        actions=[{"type": "leave_created", "ref": lv.ref}],
    )


def _ticket(db: Session, s: ChatSession, text: str, slots: dict) -> Reply:
    t = ticket_svc.create_ticket(
        db,
        TicketCreate(
            requester=s.employee,
            title=text.strip()[:80] if len(text.strip()) >= 3 else "IT issue",
            description=text.strip(),
            category=slots["category"],
            priority=slots["priority"],
            source="chat",
        ),
    )
    tip = _kb_answer(text)
    msg = f"I've raised {t.ref} ({t.category}, {t.priority} priority) and the IT team will pick it up."
    if tip:
        msg += f" While you wait, this may help: {tip.text}"
    return Reply(msg, sources=tip.sources if tip else [], actions=[{"type": "ticket_created", "ref": t.ref}])


def _ticket_status(db: Session, s: ChatSession, slots: dict) -> Reply:
    if "ticket_id" in slots:
        t = db.get(Ticket, slots["ticket_id"])
        if not t or (s.employee != "anonymous" and t.requester != s.employee):
            return Reply("I couldn't find that ticket under your name.")
        return Reply(f"{t.ref} ({t.title}) is currently {t.status.replace('_', ' ')}.")
    mine = ticket_svc.list_tickets(db, requester=s.employee, limit=3)
    if not mine:
        return Reply("You don't have any tickets yet.")
    return Reply("Your latest tickets: " + "; ".join(f"{t.ref} {t.status.replace('_', ' ')}" for t in mine) + ".")


def _leave_status(db: Session, s: ChatSession, today: date) -> Reply:
    b = leave_svc.balances(db, s.employee, today.year)
    parts = ", ".join(f"{k}: {v['remaining']} of {v['entitled']} left" for k, v in b.items())
    latest = leave_svc.list_leave(db, employee=s.employee)
    extra = f" Your latest request {latest[0].ref} is {latest[0].status}." if latest else ""
    return Reply(f"Leave balance this year: {parts}.{extra}")


def _onboarding(db: Session, s: ChatSession, ctx: dict, slots: dict) -> Reply:
    missing = "new_hire" if "new_hire" not in slots else "start_date" if "start_date" not in slots else None
    if missing:
        ctx["pending"] = {"intent": "onboarding", "slots": slots, "awaiting": missing}
        q = "What's the new hire's full name?" if missing == "new_hire" else f"What's {slots['new_hire']}'s start date?"
        return Reply(q)
    ctx.pop("pending", None)
    from ..schemas import OnboardingCreate

    tickets, _ = onboarding_svc.onboard(
        db, OnboardingCreate(new_hire=slots["new_hire"], start_date=slots["start_date"], manager=s.employee)
    )
    return Reply(
        f"Onboarding started for {slots['new_hire']}: I created {len(tickets)} tickets "
        f"({', '.join(t.ref for t in tickets)}) and drafted a welcome email.",
        actions=[{"type": "onboarding_started", "refs": [t.ref for t in tickets]}],
    )


def handle(db: Session, payload: ChatIn, today: date | None = None) -> ChatOut:
    today = today or date.today()
    session = db.get(ChatSession, payload.session_id) if payload.session_id else None
    if session is None:
        session = ChatSession(id=uuid4().hex[:16], employee=payload.employee, context={})
        db.add(session)
        db.flush()
    ctx = dict(session.context or {})
    text = payload.message.strip()

    result = nlu.classify(text, today)
    intent = result.intent
    pending = ctx.get("pending")
    new_slots = {k: v for k, v in result.slots.items() if k in SLOT_KEYS}

    # Continue an in-progress flow when the user just supplies the missing detail.
    if pending and intent in ("unknown", pending["intent"]):
        intent = pending["intent"]
        if pending.get("awaiting") == "new_hire" and "new_hire" not in new_slots and len(text.split()) <= 4:
            new_slots["new_hire"] = text.strip(" .!")
        slots = {**pending["slots"], **new_slots}
    else:
        slots = {**result.slots}
        if intent != pending and pending:
            ctx.pop("pending", None)

    db.add(ChatMessage(session_id=session.id, role="user", text=text, intent=intent))

    if intent == "human_handoff":
        session.status, session.closed_at = "handed_off", utcnow()
        r = Reply("Of course. I'm connecting you with a human agent now.", handoff=True)
    elif intent == "cancel":
        ctx.pop("pending", None)
        r = Reply("No problem, cancelled. Anything else?")
    elif intent == "greeting":
        r = Reply("Hi! " + CAPABILITIES)
    elif intent == "leave_request":
        r = _leave(db, session, ctx, slots, today)
    elif intent == "leave_status":
        r = _leave_status(db, session, today)
    elif intent == "it_ticket":
        r = _ticket(db, session, text, slots)
    elif intent == "ticket_status":
        r = _ticket_status(db, session, slots)
    elif intent == "onboarding":
        r = _onboarding(db, session, ctx, slots)
    else:  # password_reset, policy_question, unknown -> knowledge base
        suffix = " If that doesn't work, say 'raise a ticket' and I'll open one." if intent == "password_reset" else ""
        r = _kb_answer(text)
        if r:
            r.text += suffix
            ctx["misses"] = 0
        else:
            ctx["misses"] = ctx.get("misses", 0) + 1
            if ctx["misses"] >= 2:
                session.status, session.closed_at = "handed_off", utcnow()
                r = Reply("I'm not able to answer that, so I'm handing you over to a human agent.", handoff=True)
            else:
                r = Reply("I couldn't find that in our policies. Could you rephrase, or say 'talk to a human'?")
                intent = "unknown"

    db.add(ChatMessage(session_id=session.id, role="bot", text=r.text, intent=intent))
    session.context = ctx  # reassign so SQLAlchemy sees the JSON change
    db.commit()
    return ChatOut(
        session_id=session.id, reply=r.text, intent=intent, handoff=r.handoff, sources=r.sources, actions=r.actions
    )


def feedback(db: Session, session_id: str, resolved: bool) -> ChatSession | None:
    s = db.get(ChatSession, session_id)
    if s is None:
        return None
    if s.status == "active":  # an explicit handoff is never overwritten
        s.status = "resolved_by_bot" if resolved else "handed_off"
        s.closed_at = utcnow()
        db.commit()
    return s
