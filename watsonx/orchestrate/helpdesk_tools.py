"""watsonx Orchestrate tools that call the Helpdesk backend.

Import with the Orchestrate ADK (check the current ADK docs if a flag or import path differs):
    orchestrate tools import -k python -f helpdesk_tools.py -r requirements.txt

Configure BACKEND_URL and HELPDESK_API_KEY as connection / environment values for the tools.
"""
import os

import httpx
from ibm_watsonx_orchestrate.agent_builder.tools import tool

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
HEADERS = {"X-API-Key": os.getenv("HELPDESK_API_KEY", "dev-key")}


def _call(method: str, path: str, **kwargs) -> dict | list:
    r = httpx.request(method, f"{BACKEND_URL}{path}", headers=HEADERS, timeout=20, **kwargs)
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except Exception:  # noqa: BLE001
            detail = r.text
        raise RuntimeError(f"Helpdesk API error {r.status_code}: {detail}")
    return r.json()


@tool(name="create_it_ticket", description="Create an IT support ticket for an employee.")
def create_it_ticket(requester: str, title: str, description: str = "", category: str = "other", priority: str = "medium") -> str:
    """Create an IT ticket.

    Args:
        requester: Employee ID or name raising the ticket.
        title: Short summary of the problem.
        description: Details of the problem.
        category: One of hardware, network, software, access, other.
        priority: One of low, medium, high.

    Returns:
        A confirmation with the ticket reference.
    """
    t = _call("POST", "/api/tickets", json={
        "requester": requester, "title": title, "description": description,
        "category": category, "priority": priority, "source": "orchestrate",
    })
    return f"Created {t['ref']} ({t['category']}, {t['priority']} priority), status {t['status']}."


@tool(name="request_leave", description="Submit a leave request after validating dates and balance.")
def request_leave(employee: str, start_date: str, end_date: str, leave_type: str = "annual", reason: str = "") -> str:
    """Submit a leave request.

    Args:
        employee: Employee ID or name.
        start_date: First day of leave, YYYY-MM-DD.
        end_date: Last day of leave, YYYY-MM-DD.
        leave_type: One of annual, sick, casual.
        reason: Optional reason.

    Returns:
        A confirmation, or the reason the request was refused.
    """
    try:
        lv = _call("POST", "/api/leave", json={
            "employee": employee, "start_date": start_date, "end_date": end_date,
            "leave_type": leave_type, "reason": reason,
        })
    except RuntimeError as e:
        return f"Leave request not submitted. {e}"
    return f"Submitted {lv['ref']}: {lv['leave_type']} leave, {lv['days']} working day(s), status {lv['status']}."


@tool(name="onboard_new_hire", description="Start the onboarding workflow for a new hire: laptop, accounts, software, desk and a welcome email draft.")
def onboard_new_hire(new_hire: str, start_date: str, manager: str = "unassigned", role: str = "employee") -> str:
    """Run the onboarding workflow.

    Args:
        new_hire: Full name of the new hire.
        start_date: First working day, YYYY-MM-DD.
        manager: Hiring manager.
        role: Job role or title.

    Returns:
        The created tickets and the welcome email draft.
    """
    o = _call("POST", "/api/onboarding", json={
        "new_hire": new_hire, "start_date": start_date, "manager": manager, "role": role,
    })
    refs = ", ".join(t["ref"] for t in o["tickets"])
    return f"Onboarding started for {new_hire}. Tickets: {refs}.\n\nWelcome email draft:\n{o['welcome_email_draft']}"


@tool(name="search_policies", description="Search HR and IT policies and return the most relevant excerpts with their sources.")
def search_policies(question: str) -> str:
    """Search the policy knowledge base.

    Args:
        question: The employee's question in plain language.

    Returns:
        Matching policy excerpts with source names, or a note that nothing matched.
    """
    hits = _call("GET", "/api/kb/search", params={"q": question})
    if not hits:
        return "No matching policy found."
    return "\n\n".join(f"[{h['source']}] {h['snippet']}" for h in hits)
