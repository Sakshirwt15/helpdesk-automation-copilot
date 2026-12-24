# Architecture

```mermaid
flowchart LR
  E[Employee] -->|chat| A[watsonx Assistant<br/>intents + actions]
  E -->|"onboard Priya..."| O[watsonx Orchestrate<br/>agent + tools]
  E -.->|demo UI| U[Built-in chat engine]
  A -->|custom extension<br/>X-API-Key| API
  O -->|python tools<br/>X-API-Key| API
  U --> API
  subgraph API[FastAPI backend]
    R[routes.py] --> S1[tickets / leave / onboarding]
    R --> S2[chat: NLU + slot filling]
    R --> S3[kb: retrieval]
    R --> S4[agent assist]
    R --> S5[metrics]
  end
  S1 & S2 & S5 --> DB[(PostgreSQL / SQLite)]
  S3 --> P[policy markdown files]
  H[Human agent] -->|suggest reply| S4
  S4 -.->|optional| L[LLM]
```

## Layers
- `routes.py`: thin HTTP layer, API-key auth, input validation via Pydantic.
- `services/`: all business rules (leave balance, overlap, onboarding fan-out). No HTTP in here, so it is unit-testable.
- `models.py`: SQLAlchemy 2.0 models; SQLite by default, PostgreSQL via `DATABASE_URL`.
- `static/index.html`: dependency-free demo UI.

## Design decisions
- **One source of truth for business logic** behind REST, so watsonx Assistant, Orchestrate and the web UI behave identically.
- **Grounded answers**: the bot answers from retrieved policy text above a score threshold, otherwise it asks again and hands off after 2 misses.
- **Graceful LLM fallback**: Agent Assist works without any external LLM.
- **Auditable**: every chat turn is stored with its detected intent.
- **Security**: shared API key checked with a constant-time compare; LLM prompt treats the employee message as untrusted data; container runs as non-root.

## Known limitations
- Rule-based NLU only covers the listed intents.
- No user authentication or roles. The `employee` field is trusted, which is fine for a demo but not for production (use SSO and map identity server-side).
- Leave counts Mon–Fri only and ignores public holidays.
- TF-IDF retrieval does not understand synonyms.
