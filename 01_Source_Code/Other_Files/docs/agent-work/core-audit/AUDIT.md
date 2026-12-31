# Core capability audit (C1-C6)

Requirements: [PROJECT_MASTER_CONTEXT.md](../../../PROJECT_MASTER_CONTEXT.md) sections 2 and 4. Audited from `main` @ `9447beb`; fixes on `agent/core-audit` @ `2694c14`.

The official screenshots were **not attached** to this session. This audit relies on the master context's record of them.

## Evidence

| Check | Result |
|---|---|
| `pytest` on untouched `main` | 155 passed, 108 failed, 19 errors (all 127: `NOT NULL constraint failed: grievances_grievance.likely_to_recur`) |
| `pytest` on `2694c14` (SQLite, Python 3.12.3) | 287 passed |
| `ruff check .`, `manage.py check`, `makemigrations --check` | clean |
| `scripts/eval_intake.py` | leave-one-out 800/800. History text is templated, so this is not real-world accuracy |
| `scripts/eval_rules.py` | at threshold 0.7: kept 50/55, 90% precision among kept |
| Not run | PostgreSQL, browser e2e and axe scripts, Gemini, Langfuse, voice, Docker |

## Status

| Capability | Status | Implemented in | Missing / open |
|---|---|---|---|
| C1 Conversational intake | PARTIALLY IMPLEMENTED; voice NEEDS VERIFICATION | `agents/chat.py`, `agents/intake.py`, `agents/speech.py`, `web/static/web/js/chat.js` | Asks for taluka, never for locality. Immediate danger reaches no human until the citizen confirms. Voice depends on browser support or a Gemini key. Romanised Marathi ("Nanded madhe station javal pipe futla") is detected as `en`. Concurrent double confirm is not locked (by reading). |
| C2 Safety and policy gate | FULLY IMPLEMENTED for tested paths | `agents/policy.py`, `agents/lexicon.py`, `Grievance.save` | Open decision: if a citizen changes a sensitive category to a routine one and the text has no lexicon signal, sensitivity is dropped (by reading, not reproduced). |
| C3 Case memory (RAG) | PARTIALLY IMPLEMENTED; Gemini path NEEDS VERIFICATION | `agents/retrieval.py`, `agents/embeddings.py` | Default embedder is hashed n-grams, not a dense semantic model. No dedicated vector store (JSON column + NumPy). |
| C4 Duplicate grouping | IMPLEMENTED (tests + probe) | `agents/grouping.py` | A missing locality matches any locality. Compares with any member, not the incident anchor. Grouping is automatic, with no officer confirmation. |
| C5 Prediction | PARTIALLY IMPLEMENTED | `agents/sla.py`, `agents/grouping.py` | `likely_to_recur` and `recurrence_history_months` are never computed. The deadline sweep needs cron or a manual call. |
| C6 Real-world action | PARTIALLY IMPLEMENTED | `agents/actions.py`, `agents/orchestrator.py` | Without `NIVARAN_WEBHOOK_URL` a work order is only marked `MOCK_DISPATCHED`: no receiver, receipt, retry or idempotency key. Failed dispatches are never retried. |

## Fixed in this branch

1. Every new grievance failed to save (migration 0005 without model fields).
2. Typing or saying "yes" filed a complaint with no owner and no contact.
3. Harassment or a death threat added while editing a draft was auto-resolved as non-sensitive.
4. A Gemini embedding outage raised an error instead of falling back to local retrieval (tested with a simulated outage).

## Checklist items that need attention

- **C (observability), outside core scope:** the app's own trace page is supervisor-only since v4. The official checklist asks for a public live trace dashboard. Public Langfuse traces are unverified. Someone must own this before submission.
- **E:** depends on the C6 mock receiver gap above.
