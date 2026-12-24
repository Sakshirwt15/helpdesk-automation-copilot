from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Ticket, utcnow
from ..schemas import TicketCreate


def create_ticket(db: Session, data: TicketCreate) -> Ticket:
    ticket = Ticket(**data.model_dump())
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket


def list_tickets(
    db: Session, requester: str | None = None, status: str | None = None, limit: int = 50
) -> list[Ticket]:
    stmt = select(Ticket).order_by(Ticket.id.desc()).limit(limit)
    if requester:
        stmt = stmt.where(Ticket.requester == requester)
    if status:
        stmt = stmt.where(Ticket.status == status)
    return list(db.scalars(stmt))


def update_status(db: Session, ticket: Ticket, status: str) -> Ticket:
    ticket.status = status
    ticket.resolved_at = utcnow() if status == "resolved" else None
    db.commit()
    db.refresh(ticket)
    return ticket
