from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal["hardware", "network", "software", "access", "other"]
Priority = Literal["low", "medium", "high"]
LeaveType = Literal["annual", "sick", "casual"]


class TicketCreate(BaseModel):
    requester: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=3, max_length=200)
    description: str = ""
    category: Category = "other"
    priority: Priority = "medium"
    source: Literal["api", "chat", "orchestrate", "onboarding"] = "api"


class TicketStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved"]


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ref: str
    category: str
    title: str
    description: str
    requester: str
    priority: str
    status: str
    source: str
    created_at: datetime
    resolved_at: datetime | None


class LeaveCreate(BaseModel):
    employee: str = Field(min_length=1, max_length=100)
    leave_type: LeaveType = "annual"
    start_date: date
    end_date: date
    reason: str = ""

    @model_validator(mode="after")
    def _check_order(self) -> "LeaveCreate":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class LeaveDecision(BaseModel):
    status: Literal["approved", "rejected"]


class LeaveOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ref: str
    employee: str
    leave_type: str
    start_date: date
    end_date: date
    days: int
    reason: str
    status: str
    created_at: datetime


class LeaveBalance(BaseModel):
    employee: str
    year: int
    balances: dict[str, dict[str, int]]  # {"annual": {"entitled": 24, "used": 3, "remaining": 21}}


class OnboardingCreate(BaseModel):
    new_hire: str = Field(min_length=2, max_length=100)
    start_date: date
    manager: str = "unassigned"
    role: str = "employee"


class OnboardingOut(BaseModel):
    new_hire: str
    start_date: date
    tickets: list[TicketOut]
    welcome_email_draft: str


class ChatIn(BaseModel):
    session_id: str | None = Field(default=None, max_length=40)
    employee: str = Field(default="anonymous", max_length=100)
    message: str = Field(min_length=1, max_length=2000)


class ChatOut(BaseModel):
    session_id: str
    reply: str
    intent: str
    handoff: bool = False
    sources: list[str] = []
    actions: list[dict] = []


class FeedbackIn(BaseModel):
    resolved: bool


class AssistTurn(BaseModel):
    role: Literal["user", "agent"]
    text: str = Field(min_length=1, max_length=2000)


class AssistIn(BaseModel):
    conversation: list[AssistTurn] = Field(min_length=1)
    top_k: int = Field(default=3, ge=1, le=5)


class AssistSource(BaseModel):
    source: str
    snippet: str
    score: float


class NextAction(BaseModel):
    type: str
    label: str
    payload: dict = {}


class AssistOut(BaseModel):
    intent: str
    suggested_reply: str
    drafted_by: Literal["llm", "extractive"]
    sources: list[AssistSource]
    next_best_action: NextAction | None
