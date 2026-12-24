"""Fill the database with SYNTHETIC demo data so the dashboard has something to show.

Run from the backend/ folder:  python -m scripts.seed_demo
The numbers it produces are random sample data, not real results. Do not quote them as outcomes.
"""
import random
from datetime import timedelta

from app import models
from app.db import Base, SessionLocal, engine
from app.models import ChatMessage, ChatSession, Ticket, utcnow

random.seed(7)
CATS = ["hardware", "network", "software", "access", "other"]
INTENTS = ["policy_question", "it_ticket", "leave_request", "password_reset", "ticket_status", "leave_status"]


def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    now = utcnow()
    for i in range(40):
        created = now - timedelta(days=random.randint(1, 30), hours=random.randint(0, 20))
        resolved = random.random() < 0.7
        db.add(
            Ticket(
                category=random.choice(CATS),
                title=f"Sample ticket {i + 1}",
                description="synthetic demo data",
                requester=f"user{random.randint(1, 12)}",
                priority=random.choice(["low", "medium", "high"]),
                status="resolved" if resolved else random.choice(["open", "in_progress"]),
                source=random.choice(["chat", "api", "orchestrate"]),
                created_at=created,
                resolved_at=created + timedelta(hours=random.randint(1, 48)) if resolved else None,
            )
        )
    for i in range(60):
        status = random.choices(["resolved_by_bot", "handed_off", "active"], weights=[62, 28, 10])[0]
        s = ChatSession(id=f"demo{i:04d}", employee=f"user{random.randint(1, 12)}", status=status, context={})
        db.add(s)
        db.flush()
        db.add(ChatMessage(session_id=s.id, role="user", text="synthetic", intent=random.choice(INTENTS)))
    db.commit()
    print("Seeded 40 tickets and 60 chat sessions (synthetic).")


if __name__ == "__main__":
    main()
