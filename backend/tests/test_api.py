from datetime import date, timedelta


def _future(days: int) -> str:
    """ISO date `days` ahead, nudged forward to a weekday (leave needs working days)."""
    d = date.today() + timedelta(days=days)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def test_auth_required(client):
    assert client.get("/api/tickets", headers={"X-API-Key": "wrong"}).status_code == 401
    assert client.get("/health").json() == {"status": "ok"}


def test_ticket_lifecycle_and_metrics(client):
    r = client.post("/api/tickets", json={"requester": "asha", "title": "Laptop broken", "category": "hardware"})
    assert r.status_code == 201 and r.json()["ref"] == "TCK-0001"
    assert client.get("/api/tickets/1").json()["status"] == "open"
    assert client.get("/api/tickets/99").status_code == 404
    r = client.patch("/api/tickets/1/status", json={"status": "resolved"})
    assert r.json()["resolved_at"] is not None
    m = client.get("/api/metrics").json()
    assert m["tickets"]["total"] == 1 and m["tickets"]["resolved"] == 1
    assert m["tickets"]["avg_resolution_hours"] is not None


def test_validation(client):
    assert client.post("/api/tickets", json={"requester": "a", "title": "x"}).status_code == 422
    bad = {"employee": "a", "start_date": _future(5), "end_date": _future(2)}
    assert client.post("/api/leave", json=bad).status_code == 422


def test_leave_rules(client):
    # Find a Monday at least a week away so working-day maths is deterministic.
    start = date.today() + timedelta(days=7)
    start += timedelta(days=(7 - start.weekday()) % 7)
    body = {"employee": "asha", "leave_type": "sick", "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=4)).isoformat()}
    r = client.post("/api/leave", json=body)
    assert r.status_code == 201 and r.json()["days"] == 5
    assert client.post("/api/leave", json=body).status_code == 409  # overlap
    bal = client.get("/api/leave/balance", params={"employee": "asha", "year": start.year}).json()
    assert bal["balances"]["sick"]["used"] == 5 and bal["balances"]["sick"]["remaining"] == 5
    # Past dates rejected
    past = {"employee": "asha", "start_date": "2000-01-03", "end_date": "2000-01-04"}
    assert client.post("/api/leave", json=past).status_code == 422
    # Weekend-only range has no working days
    sat = start + timedelta(days=5)
    wk = {"employee": "bob", "start_date": sat.isoformat(), "end_date": (sat + timedelta(days=1)).isoformat()}
    assert client.post("/api/leave", json=wk).status_code == 422


def test_leave_insufficient_balance(client):
    start = date.today() + timedelta(days=14)
    body = {"employee": "asha", "leave_type": "casual", "start_date": start.isoformat(),
            "end_date": (start + timedelta(days=30)).isoformat()}
    assert client.post("/api/leave", json=body).status_code == 409


def test_onboarding_creates_linked_tickets(client):
    r = client.post("/api/onboarding", json={"new_hire": "Priya Sharma", "start_date": _future(10), "manager": "ravi"})
    assert r.status_code == 201
    body = r.json()
    assert len(body["tickets"]) == 4 and "Priya Sharma" in body["welcome_email_draft"]
    assert {t["source"] for t in body["tickets"]} == {"onboarding"}


def test_kb_search_endpoint(client):
    hits = client.get("/api/kb/search", params={"q": "vpn not connecting"}).json()
    assert hits and hits[0]["source"].startswith("it-support.md")


def chat(client, msg, sid=None, employee="asha"):
    r = client.post("/api/chat", json={"message": msg, "session_id": sid, "employee": employee})
    assert r.status_code == 200
    return r.json()


def test_chat_ticket_flow(client):
    out = chat(client, "my VPN is not working, urgent")
    assert out["intent"] == "it_ticket" and out["actions"][0]["type"] == "ticket_created"
    t = client.get("/api/tickets/1").json()
    assert t["category"] == "network" and t["priority"] == "high" and t["source"] == "chat"
    status = chat(client, "status of TCK-0001", out["session_id"])
    assert status["intent"] == "ticket_status" and "open" in status["reply"]


def test_chat_leave_slot_filling(client):
    first = chat(client, "I need to apply for leave")
    assert first["intent"] == "leave_request" and "Which date" in first["reply"]
    d = _future(21)
    second = chat(client, f"{d}", first["session_id"])
    assert second["actions"] and second["actions"][0]["type"] == "leave_created"
    assert len(client.get("/api/leave", params={"employee": "asha"}).json()) == 1


def test_chat_onboarding_slot_filling(client):
    a = chat(client, "start onboarding")
    assert "full name" in a["reply"]
    b = chat(client, "Priya Sharma", a["session_id"])
    assert "start date" in b["reply"]
    c = chat(client, _future(14), b["session_id"])
    assert c["actions"][0]["type"] == "onboarding_started"


def test_chat_policy_answer_and_feedback_metrics(client):
    out = chat(client, "how many days of sick leave do I get?")
    assert out["sources"] and "10 days" in out["reply"]
    assert client.post(f"/api/chat/{out['session_id']}/feedback", json={"resolved": True}).json()["status"] == "resolved_by_bot"
    esc = chat(client, "can I talk to a human")
    assert esc["handoff"] is True
    m = client.get("/api/metrics").json()["chat"]
    assert m["resolved_by_bot"] == 1 and m["handed_off"] == 1 and m["automation_rate_pct"] == 50.0


def test_chat_unknown_then_auto_handoff(client):
    a = chat(client, "purple monkey dishwasher")
    assert a["handoff"] is False
    b = chat(client, "blue elephant toaster", a["session_id"])
    assert b["handoff"] is True


def test_chat_cancel_clears_pending(client):
    a = chat(client, "I need leave")
    b = chat(client, "never mind", a["session_id"])
    assert "cancelled" in b["reply"]


def test_agent_assist(client):
    body = {"conversation": [{"role": "user", "text": "My VPN keeps disconnecting and I can't connect"}]}
    out = client.post("/api/agent-assist/suggest", json=body).json()
    assert out["drafted_by"] == "extractive"
    assert out["sources"][0]["source"].startswith("it-support.md")
    assert out["next_best_action"]["type"] == "create_ticket"
    assert "VPN" in out["suggested_reply"] or "vpn" in out["suggested_reply"].lower()
    empty = client.post("/api/agent-assist/suggest", json={"conversation": []})
    assert empty.status_code == 422
