# Roadmap

Requirements and integration order: [PROJECT_MASTER_CONTEXT.md](PROJECT_MASTER_CONTEXT.md#10-roadmap-and-verification).

## Core capabilities (status at 30 December 2026)

"Done" means implemented and covered by automated tests with the offline rules engine and local embedder. It does not
mean proven with live external services or approved for production.

| | Capability | Status | Open limitations |
|---|---|---|---|
| C1 | Conversational intake | Done | Voice and live model intake unverified. Danger detection and romanised Marathi use keyword lists. Alerts carry no contact details and appear only on the supervisor desk. The programmatic submit API has no retry protection. |
| C2 | Policy gate | Done | Confidence threshold (0.70) and keyword safety nets are not calibrated on real data. |
| C3 | Case retrieval | Done with local vectors | The default embedder matches word fragments, not meaning. Gemini embeddings are tested only against a stand-in. Weak-match cut-offs are untuned. |
| C4 | Grouping and recurrence | Done | A missing village or ward does not block linking (flagged to officers, who can separate). No accept step before linking. Separating does not lower other members' priority. |
| C5 | SLA risk and recurrence | Done | Vercel sweeps once a day, too coarse for short deadlines. Only Docker Compose runs it every 15 minutes. Forecasts are not validated against outcomes. |
| C6 | Routing, work orders, notices | Done with mock receiver | No real department integration. Email and WhatsApp are simulated without keys. Delivery stops after 5 attempts. |

## Extensions E1-E7

Not started in this work, and not audited. Do not start until the core work is merged and accepted.

The files in [docs/agent-work/core-audit/](docs/agent-work/core-audit/) are the earlier session's record and are superseded by this page.
