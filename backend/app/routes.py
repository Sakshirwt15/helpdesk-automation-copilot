import secrets
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from . import schemas
from .config import settings
from .db import get_db
from .models import LeaveRequest, Ticket
from .services import assist, chat, leave as leave_svc, metrics, onboarding as onboarding_svc, tickets as ticket_svc
from .services.kb import get_kb


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """watsonx Assistant / Orchestrate send the shared secret in X-API-Key."""
    if not x_api_key or not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


router = APIRouter(prefix="/api", dependencies=[Depends(require_api_key)])


# ---- Tickets -------------------------------------------------------------------------------
@router.post("/tickets", response_model=schemas.TicketOut, status_code=201, tags=["tickets"], operation_id="createTicket")
def create_ticket(body: schemas.TicketCreate, db: Session = Depends(get_db)):
    return ticket_svc.create_ticket(db, body)


@router.get("/tickets", response_model=list[schemas.TicketOut], tags=["tickets"], operation_id="listTickets")
def list_tickets(
    requester: str | None = None,
    status: str | None = Query(default=None, pattern="^(open|in_progress|resolved)$"),
    db: Session = Depends(get_db),
):
    return ticket_svc.list_tickets(db, requester, status)


@router.get("/tickets/{ticket_id}", response_model=schemas.TicketOut, tags=["tickets"], operation_id="getTicket")
def get_ticket(ticket_id: int, db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    return t


@router.patch("/tickets/{ticket_id}/status", response_model=schemas.TicketOut, tags=["tickets"])
def update_ticket_status(ticket_id: int, body: schemas.TicketStatusUpdate, db: Session = Depends(get_db)):
    t = db.get(Ticket, ticket_id)
    if not t:
        raise HTTPException(404, "Ticket not found")
    return ticket_svc.update_status(db, t, body.status)


# ---- Leave ---------------------------------------------------------------------------------
@router.post("/leave", response_model=schemas.LeaveOut, status_code=201, tags=["leave"], operation_id="createLeaveRequest")
def create_leave(body: schemas.LeaveCreate, db: Session = Depends(get_db)):
    try:
        return leave_svc.create_leave(db, body)
    except leave_svc.LeaveError as e:
        raise HTTPException(e.status_code, str(e)) from e


@router.get("/leave", response_model=list[schemas.LeaveOut], tags=["leave"])
def list_leave(employee: str | None = None, status: str | None = None, db: Session = Depends(get_db)):
    return leave_svc.list_leave(db, employee, status)


@router.get("/leave/balance", response_model=schemas.LeaveBalance, tags=["leave"], operation_id="getLeaveBalance")
def leave_balance(employee: str, year: int | None = None, db: Session = Depends(get_db)):
    y = year or date.today().year
    return schemas.LeaveBalance(employee=employee, year=y, balances=leave_svc.balances(db, employee, y))


@router.patch("/leave/{leave_id}/decision", response_model=schemas.LeaveOut, tags=["leave"])
def decide_leave(leave_id: int, body: schemas.LeaveDecision, db: Session = Depends(get_db)):
    lv = db.get(LeaveRequest, leave_id)
    if not lv:
        raise HTTPException(404, "Leave request not found")
    lv.status = body.status
    db.commit()
    db.refresh(lv)
    return lv


# ---- Onboarding workflow -------------------------------------------------------------------
@router.post("/onboarding", response_model=schemas.OnboardingOut, status_code=201, tags=["workflows"], operation_id="startOnboarding")
def start_onboarding(body: schemas.OnboardingCreate, db: Session = Depends(get_db)):
    tickets, email = onboarding_svc.onboard(db, body)
    return schemas.OnboardingOut(
        new_hire=body.new_hire, start_date=body.start_date, tickets=tickets, welcome_email_draft=email
    )


# ---- Knowledge base ------------------------------------------------------------------------
@router.get("/kb/search", tags=["knowledge"], operation_id="searchPolicies")
def kb_search(q: str = Query(min_length=2, max_length=200), top_k: int = Query(default=3, ge=1, le=5)):
    return [
        {"source": h.source, "snippet": assist.first_sentences(h.text, 400), "score": h.score}
        for h in get_kb().search(q, top_k)
        if h.score >= settings.kb_min_score
    ]


# ---- Chat (local stand-in for watsonx Assistant) -------------------------------------------
@router.post("/chat", response_model=schemas.ChatOut, tags=["chat"])
def chat_message(body: schemas.ChatIn, db: Session = Depends(get_db)):
    return chat.handle(db, body)


@router.post("/chat/{session_id}/feedback", tags=["chat"])
def chat_feedback(session_id: str, body: schemas.FeedbackIn, db: Session = Depends(get_db)):
    s = chat.feedback(db, session_id, body.resolved)
    if s is None:
        raise HTTPException(404, "Session not found")
    return {"session_id": s.id, "status": s.status}


# ---- Agent Assist --------------------------------------------------------------------------
@router.post("/agent-assist/suggest", response_model=schemas.AssistOut, tags=["agent-assist"])
def agent_assist(body: schemas.AssistIn):
    return assist.suggest(body)


# ---- Metrics -------------------------------------------------------------------------------
@router.get("/metrics", tags=["metrics"])
def get_metrics(db: Session = Depends(get_db)):
    return metrics.compute(db)
