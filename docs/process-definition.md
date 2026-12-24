# Process definition → automated solution

The JD says the job is to *convert process definitions into optimized cognitive solutions*.
This document shows that skill on the three processes this project automates.

## Process 1: Employee requests leave
| | Manual process (before) | Automated (this project) |
|---|---|---|
| Trigger | Employee emails manager / fills HR form | Employee says "I need leave from X to Y" |
| Steps | Check balance in a sheet → check overlap → fill form → manager approves → HR updates sheet | Bot extracts dates → API validates (past dates, working days, overlap, balance) → request created, pending approval |
| Decision points | Is there enough balance? Overlap? | Enforced by `services/leave.py`, with clear error messages |
| Human step kept | Manager approval | Manager approval (`PATCH /api/leave/{id}/decision`) |
| Exceptions | Unclear dates, no balance | Bot asks for missing dates; refusal explained in plain words |

## Process 2: IT issue reporting
| | Manual | Automated |
|---|---|---|
| Steps | Email IT → IT asks details → triage → fix | Bot classifies category/priority → searches KB for a quick fix → creates ticket |
| Deflection | None | KB tip shown immediately; the employee can confirm "resolved" |
| Exceptions | Vague message | Falls back to asking, then to a human after 2 misses |

## Process 3: New-hire onboarding
| | Manual | Automated |
|---|---|---|
| Steps | Manager emails IT, facilities and HR separately | One command creates laptop, accounts/MFA, software and desk/badge tickets plus a welcome email draft |
| Why Orchestrate fits | | One natural-language request triggers a multi-step workflow across systems |

## Cognitive pieces
- **Intent + slot filling** (Assistant): what does the employee want, and what is still missing?
- **Grounded answers** (retrieval over policy docs): answer only from sources, show the source, escalate when unsure.
- **Agent Assist**: human agents get a suggested reply, sources and next best action.
- **Human-in-the-loop**: approvals and handoffs are first-class, not afterthoughts.

## How to measure success (what the dashboard tracks)
- Automation rate: closed conversations resolved without a human
- Handoff rate
- Average ticket resolution time
- Top intents (where to improve content next)

Report real numbers only after real usage. The seed script's data is synthetic and must be labelled so.
