# Connecting this backend to watsonx Assistant and Orchestrate

The backend works on its own (the web UI uses the built-in chat engine). Follow this guide to put
watsonx in front of it. IBM's consoles and CLI change often, so if a menu or flag is named differently,
follow IBM's current docs. The structure stays the same.

## 0. Expose the backend over HTTPS
watsonx cannot reach `localhost`. Deploy the Docker image (Render, IBM Code Engine, Fly.io) or, for testing,
run an HTTPS tunnel such as ngrok against port 8000. Set `API_KEY` to a long random value.

## 1. watsonx Assistant (conversation layer)
1. Create an IBM Cloud account and a **watsonx Assistant** instance (a free/lite plan may be available, check current limits).
2. **Integrations → Build custom extension**, upload `watsonx/assistant/helpdesk-openapi.yaml`.
   Edit the server URL first. Authentication: API key, header `X-API-Key`.
3. Add the extension to your assistant and **test each operation** from the extension page.
4. Build the actions described in `docs/assistant-actions.md`.
5. Use the **Preview** to test, then publish to a draft environment and embed the web chat snippet if you like.

## 2. watsonx Orchestrate (agent layer)
Uses the Orchestrate Agent Development Kit (ADK).
```bash
pip install ibm-watsonx-orchestrate
orchestrate env add -n helpdesk -u <your-service-instance-url> --type ibm_iam   # see ADK docs for your account type
orchestrate env activate helpdesk
export BACKEND_URL=https://your-backend      # used by the tools
export HELPDESK_API_KEY=<your API_KEY>
orchestrate tools import -k python -f watsonx/orchestrate/helpdesk_tools.py -r watsonx/orchestrate/requirements.txt
orchestrate agents import -f watsonx/orchestrate/helpdesk_agent.yaml
orchestrate chat start          # talk to the agent locally
```
Try: *"Onboard Priya Sharma starting 2026-03-02"* (one sentence → 4 tickets + email draft).

## 3. Agent Assist
`POST /api/agent-assist/suggest` takes the conversation so far and returns a suggested reply, the policy sources,
and a next best action. In a real deployment the human agent's console calls it on every customer message.
Here the **Agent Assist tab** of the web UI demonstrates it. Set `ANTHROPIC_API_KEY` for LLM-written drafts
(grounded in retrieved excerpts), or leave it empty for extractive drafts.

## What to say honestly in an interview
- The NLU in `nlu.py` is rule-based so the project runs offline. In production watsonx Assistant does intent detection.
- The same business logic (balances, overlaps, validation) sits behind the REST API, so it is identical whichever front end calls it.
- Retrieval is TF-IDF for zero-dependency demos; embeddings or Watson Discovery are the upgrade path.
