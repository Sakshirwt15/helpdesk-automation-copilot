from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import LeaveRequest
from ..schemas import LeaveCreate

# Annual entitlement in working days (fictional company policy, see data/policies/leave-policy.md)
ENTITLEMENT = {"annual": 24, "sick": 10, "casual": 8}


class LeaveError(Exception):
    """Business-rule violation (mapped to HTTP 409 / 422 by the API layer)."""

    def __init__(self, message: str, status_code: int = 409) -> None:
        super().__init__(message)
        self.status_code = status_code


def working_days(start: date, end: date) -> int:
    days, d = 0, start
    while d <= end:
        if d.weekday() < 5:
            days += 1
        d += timedelta(days=1)
    return days


def balances(db: Session, employee: str, year: int) -> dict[str, dict[str, int]]:
    rows = db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee == employee,
            LeaveRequest.status != "rejected",
        )
    )
    used = {k: 0 for k in ENTITLEMENT}
    for r in rows:
        if r.start_date.year == year:
            used[r.leave_type] += r.days
    return {
        k: {"entitled": v, "used": used[k], "remaining": v - used[k]} for k, v in ENTITLEMENT.items()
    }


def create_leave(db: Session, data: LeaveCreate, today: date | None = None) -> LeaveRequest:
    today = today or date.today()
    if data.start_date < today:
        raise LeaveError("Leave cannot start in the past.", 422)
    days = working_days(data.start_date, data.end_date)
    if days == 0:
        raise LeaveError("The selected dates contain no working days.", 422)

    overlapping = db.scalars(
        select(LeaveRequest).where(
            LeaveRequest.employee == data.employee,
            LeaveRequest.status != "rejected",
            LeaveRequest.start_date <= data.end_date,
            LeaveRequest.end_date >= data.start_date,
        )
    ).first()
    if overlapping:
        raise LeaveError(f"These dates overlap with {overlapping.ref} ({overlapping.status}).")

    remaining = balances(db, data.employee, data.start_date.year)[data.leave_type]["remaining"]
    if days > remaining:
        raise LeaveError(
            f"Not enough {data.leave_type} leave: you requested {days} working day(s) but have {remaining} left."
        )

    leave = LeaveRequest(days=days, **data.model_dump())
    db.add(leave)
    db.commit()
    db.refresh(leave)
    return leave


def list_leave(db: Session, employee: str | None = None, status: str | None = None) -> list[LeaveRequest]:
    stmt = select(LeaveRequest).order_by(LeaveRequest.id.desc()).limit(100)
    if employee:
        stmt = stmt.where(LeaveRequest.employee == employee)
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    return list(db.scalars(stmt))
