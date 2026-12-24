# watsonx Assistant: action design

These are the actions to build in watsonx Assistant. Each one maps to a REST operation in
`watsonx/assistant/helpdesk-openapi.yaml`. The local chat engine (`backend/app/services/chat.py`)
implements the same flows, so you can test the logic before touching watsonx.

## 1. Request leave
- **Example utterances:** "I need leave next week", "apply for sick leave tomorrow", "book 3 days off from 2026-02-02"
- **Steps / variables:**
  1. `leave_type` (options: annual, sick, casual), default annual
  2. `start_date` (date)
  3. `end_date` (date), skip if one day
  4. Confirm: "Submit {leave_type} leave from {start_date} to {end_date}?"
  5. Call extension `createLeaveRequest`
  6. On 201 → show `ref`, `days`, status. On 409/422 → show the `detail` message.

## 2. Raise an IT ticket
- **Example utterances:** "my laptop is broken", "VPN not connecting", "raise a ticket"
- **Steps:** `category` (options) → `priority` (options) → `description` (free text) → call `createTicket` → show `ref`.
- **Tip:** before creating the ticket, call `searchPolicies` with the description and show the top snippet. That deflects simple issues.

## 3. Ticket status
- **Example utterances:** "status of ticket 12", "where is TCK-0012"
- **Steps:** `ticket_id` (number) → call `getTicket` → show status. On 404 → "I can't find that ticket".

## 4. Leave balance
- **Example utterances:** "how many leave days do I have left", "my leave balance"
- **Steps:** call `getLeaveBalance` → show remaining per type.

## 5. Policy question (fallback / search)
- **Example utterances:** "how many sick days do I get", "what is the VPN policy"
- Use the **fallback action** to call `searchPolicies` with the user's text. If it returns results, show the
  top snippet and its source. If it returns an empty list, offer the human handoff.
- Alternatively connect the policy PDFs to Assistant's search integration (watsonx Discovery / Elasticsearch)
  and keep `/api/kb/search` as the offline fallback.

## 6. Start onboarding
- **Example utterances:** "onboard Priya Sharma", "new hire starting Monday"
- **Steps:** `new_hire` (free text) → `start_date` (date) → call `startOnboarding` → show ticket refs.

## 7. Talk to a human
- **Example utterances:** "talk to an agent", "human please"
- Use Assistant's built-in **"Connect to agent"** step. This is where Agent Assist takes over.

## Extension auth
Custom extension → Authentication type **API key**, header name `X-API-Key`, value = your `API_KEY`.
