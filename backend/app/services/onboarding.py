"""Multi-step process automation: one request fans out into several linked tickets."""
from sqlalchemy.orm import Session

from ..models import Ticket
from ..schemas import OnboardingCreate, TicketCreate
from .tickets import create_ticket


def onboard(db: Session, data: OnboardingCreate) -> tuple[list[Ticket], str]:
    start = data.start_date.isoformat()
    steps = [
        ("hardware", f"Provision laptop for {data.new_hire}", f"Role: {data.role}. Needed by {start}.", "high"),
        ("access", f"Create accounts and MFA for {data.new_hire}", f"Email, SSO, VPN, role-based access for {data.role}.", "high"),
        ("software", f"Install standard software for {data.new_hire}", "Office suite, chat, security agent.", "medium"),
        ("other", f"Assign desk and badge for {data.new_hire}", f"Manager: {data.manager}.", "low"),
    ]
    tickets = [
        create_ticket(
            db,
            TicketCreate(
                requester=data.manager if data.manager != "unassigned" else "hr-onboarding",
                title=title,
                description=desc,
                category=cat,
                priority=prio,
                source="onboarding",
            ),
        )
        for cat, title, desc, prio in steps
    ]
    email = (
        f"Subject: Welcome to the team, {data.new_hire}!\n\n"
        f"Hi {data.new_hire},\n\nWe're excited to have you start on {start} as {data.role}. "
        "Your laptop, accounts and desk are being prepared. On day one, please bring a government ID "
        "for badge pickup and check your inbox for your temporary credentials.\n\n"
        f"Your manager: {data.manager}\n\nSee you soon,\nPeople & IT Team"
    )
    return tickets, email
