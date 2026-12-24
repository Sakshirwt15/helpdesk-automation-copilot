from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ChatMessage, ChatSession, LeaveRequest, Ticket


def _pct(part: int, whole: int) -> float | None:
    return round(100 * part / whole, 1) if whole else None


def compute(db: Session) -> dict:
    t_rows = db.scalars(select(Ticket)).all()
    resolved = [t for t in t_rows if t.resolved_at]
    avg_hours = (
        round(sum((t.resolved_at - t.created_at).total_seconds() for t in resolved) / len(resolved) / 3600, 2)
        if resolved
        else None
    )
    by_category: dict[str, int] = {}
    for t in t_rows:
        by_category[t.category] = by_category.get(t.category, 0) + 1

    status_counts = dict(db.execute(select(ChatSession.status, func.count()).group_by(ChatSession.status)).all())
    bot = status_counts.get("resolved_by_bot", 0)
    handed = status_counts.get("handed_off", 0)
    closed = bot + handed

    intents = db.execute(
        select(ChatMessage.intent, func.count())
        .where(ChatMessage.role == "user", ChatMessage.intent.is_not(None))
        .group_by(ChatMessage.intent)
        .order_by(func.count().desc())
        .limit(6)
    ).all()

    leave_counts = dict(db.execute(select(LeaveRequest.status, func.count()).group_by(LeaveRequest.status)).all())
    return {
        "tickets": {
            "total": len(t_rows),
            "open": sum(1 for t in t_rows if t.status != "resolved"),
            "resolved": len(resolved),
            "by_category": by_category,
            "avg_resolution_hours": avg_hours,
        },
        "leave": {s: leave_counts.get(s, 0) for s in ("pending", "approved", "rejected")},
        "chat": {
            "sessions": sum(status_counts.values()),
            "active": status_counts.get("active", 0),
            "resolved_by_bot": bot,
            "handed_off": handed,
            # Share of *closed* conversations the bot resolved without a human.
            "automation_rate_pct": _pct(bot, closed),
            "handoff_rate_pct": _pct(handed, closed),
            "top_intents": [{"intent": i, "count": c} for i, c in intents],
        },
    }
