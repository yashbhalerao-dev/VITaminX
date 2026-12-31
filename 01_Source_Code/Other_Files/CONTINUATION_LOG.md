# Continuation log

## 30 December 2026: core stabilisation (branch `agent/core-stabilize`, PR #2)

Start: `main` at `b64067d`. The `agents/grouping.py` mismatch was already repaired there (`_merge` matched the merge commit).

| Commit | Change |
|---|---|
| `5deb84d` | C4: skip an incident anchor embedded by another model |
| `0f39b8f` | C1: confirm once; non-answers never become the locality |
| `67da016` | C2: critical risk goes to a person |
| `7feaa75` | C1: romanised Marathi; C3: Gemini embedder test |
| `b312dd0` | C6: send work orders recorded but never dispatched |
| `1828c6c` | Officer danger alerts, case checks, separate from incident |
| `5c43750` | C5: `run_sla_checks` command and Compose sweeper |

Verification at `5c43750`: 322 tests passed, 0 failed, on SQLite and on PostgreSQL 16; ruff clean; no pending migrations.
CI runs 25 and 26 passed, including the browser job.

CI browser failures, recorded and not investigated: runs 17 (`67da016`) and 22 (`b312dd0`), job `browser`,
`Process completed with exit code 1`. The twin run of each commit passed, so this looks intermittent.

The officer panel (`web/static/web/js/core_review.js`) was smoke-tested in jsdom with stubbed responses, not in a real browser.
On the remote, one Hindi letter in that file uses the precomposed form of the local copy's letter plus dot; they render the same.

Pushing through the GitHub connector re-types files. Compare `git hash-object` with the remote blob after every push.
