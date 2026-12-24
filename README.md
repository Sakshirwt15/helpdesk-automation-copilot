# HR/IT Helpdesk Automation Copilot

A cognitive process automation project: employees chat to get policy answers, raise IT tickets, request leave and
start new-hire onboarding. Human agents get an **Agent Assist** panel. Built to plug into **IBM watsonx Assistant**
and **watsonx Orchestrate**, and it also runs fully standalone.

> All company policies in `backend/data/policies/` are **fictional sample content**.

## What it demonstrates
| Capability | Where |
|---|---|
| Process definition → automated solution | `docs/process-definition.md` |
| Conversational flows with slot filling | `backend/app/services/chat.py`, `docs/assistant-actions.md` |
| watsonx Assistant custom extension | `watsonx/assistant/helpdesk-openapi.yaml` |
| watsonx Orchestrate tools + agent | `watsonx/orchestrate/` |
| Agent Assist (suggested reply, sources, next action) | `backend/app/services/assist.py` |
| Grounded answers (retrieval over policies) | `backend/app/services/kb.py` |
| Business rules behind the API | `backend/app/services/leave.py` (balance, overlap, working days) |
| Metrics (automation rate, handoff rate, resolution time) | `backend/app/services/metrics.py` |
| Tests, Docker, CI | `backend/tests/`, `docker-compose.yml`, `.github/workflows/ci.yml` |

## Quick start (no Docker)
```bash
cd backend
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -q                                              # 33 tests
uvicorn app.main:app --reload
```
Open http://localhost:8000 (UI) or http://localhost:8000/docs (Swagger). Default API key: `dev-key`.

Optional demo data for the dashboard (synthetic): `python -m scripts.seed_demo`

## With Docker + PostgreSQL
```bash
cp .env.example .env     # set API_KEY
docker compose up --build
```
#live Demo:--https://helpdesk-copilot-um3o.onrender.com

## Try it
- "How many sick days do I get?" → answer with its source
- "My VPN is not working, urgent" → network ticket, high priority, plus a KB tip
- "I need leave tomorrow" → bot works out dates, validates balance, submits
- "Start onboarding" → asks name and date → 4 tickets + welcome email
- Agent Assist tab → paste an employee message, get a reply and next action

## API overview (all under `/api`, header `X-API-Key`)
`POST /tickets` · `GET /tickets/{id}` · `POST /leave` · `GET /leave/balance` · `POST /onboarding` ·
`GET /kb/search` · `POST /chat` · `POST /agent-assist/suggest` · `GET /metrics`

## Connect watsonx
See `docs/watsonx-setup.md`. The backend must be reachable over HTTPS from IBM Cloud.

## Optional LLM drafting
Set `ANTHROPIC_API_KEY` (and optionally `LLM_MODEL`) to let Agent Assist draft replies from retrieved excerpts.
Without it, replies are extractive and everything still works.

## Limitations
See the end of `docs/architecture.md`. Notably: rule-based NLU, no real authentication of employees, TF-IDF retrieval.

## Ideas to extend
Embeddings via ChromaDB or watsonx.ai · manager approval UI · Slack/Teams channel · evaluation set for intent accuracy and retrieval hit-rate.
