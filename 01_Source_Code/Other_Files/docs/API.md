# API reference

JSON over HTTPS under `/api/`. A test (`tests/test_docs.py`) fails if a route exists that is not listed here, so this page cannot quietly go out of date.

**Who can call what**

| Label | Meaning |
| --- | --- |
| public | No sign-in needed (reference data, the contact form, the open figures). |
| citizen | A signed-in citizen (session cookie from `/accounts/login/`; writes need the CSRF header `X-CSRFToken`). Filing a complaint, using the assistant and adding a photo also need the mobile number to be confirmed with a one-time code. A complaint belongs to the citizen who filed it: anyone else, and staff, get `404` on the citizen routes. |
| signed in | Any signed-in account. |
| officer | A signed-in officer (own department only), supervisor (all departments) or administrator, from the separate sign-in at `/officer/login/`. For scripts, the optional service key header `X-Officer-Key` gives the same access when `NIVARAN_OFFICER_KEY` is set. |
| supervisor | A signed-in supervisor or administrator (or the service key). Officers get `403`. |
| cron | `Authorization: Bearer $CRON_SECRET`. With no secret set the endpoint refuses every call. |

Errors are `{"error": "plain-language message"}` with a suitable status: 400 bad input, 401 not signed in, 403 not allowed, 404 unknown, 409 not possible in the current state, 413 too large, 415 unsupported type, 429 too many requests, 501/502 optional service not set up or failed.

Throttling (per visitor, configurable): general reads `120/min`, photo upload `30/hour`, server-side speech `30/hour`, export and delete my data `10/hour`, sign-in attempts are limited per account and per address.

Language: every route that returns text for a person follows `?lang=en|hi|mr` or the `nv_lang` cookie (then the account language, then English). Error bodies are `{"error": "..."}` in that language. Citizens never receive the AI's confidence, priority score, policy rule, similar cases or notification log; those fields exist only on the officer routes.

## Reference data and health

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/health/` | public | Status, active model provider, whether trace export is on, row counts. Use it as the uptime check. |
| `GET /api/categories/` | public | The Grievance Category Master in the reader's language: name, department, deadline, sensitive. Officers also get identity-hiding, auto-resolution allowed, default priority and the policy note. |
| `GET /api/departments/` | public | Department directory (id, name, scope of service, mock webhook id). |
| `GET /api/talukas/` | public | Taluka list used by the intake form. |
| `GET /api/history/` | public | Vector search over the historical cases: `?q=text&k=5` (k up to 20). Without `q` it lists the history; `?category=<id>` narrows the list. |

## Filing a complaint

| Route | Who | Purpose |
| --- | --- | --- |
| `POST /api/chat/session/` | citizen (confirmed mobile) | `{language?}` (`en`, `hi`, `mr`): start a conversation; returns the opening messages and a session id. `401` when signed out, `403` for staff or an unconfirmed mobile number. |
| `POST /api/chat/message/` | citizen (confirmed mobile) | `{session_id, text, language?}` (text up to 3000 characters): returns the assistant's reply and, once there is enough, a draft slip for the citizen to check (category, department, deadline, place; no AI scores). |
| `POST /api/chat/confirm/` | citizen (confirmed mobile) | `{session_id, edits?, consent?, location?}`: the citizen confirmed the draft (corrections in `edits`: `category_id`, `taluka`, `locality`, `urgency`, `description`). The name, mobile number and e-mail come from the verified account, never from the form. `location` is `{lat, lng, accuracy?}` from the browser, sent only if the citizen allowed it; it sets the nearest taluka when none was given. The complaint is filed and the agent pipeline runs. |
| `POST /api/chat/transcribe/` | citizen (confirmed mobile) | Multipart `audio` (webm, ogg, mp4, mpeg, wav, aac, up to 2 MB) and optional `language` (`en`, `hi`, `mr`). Returns `{text}`. For browsers without built-in speech recognition. `501` when no model key is configured. |
| `POST /api/grievances/submit/` | citizen or service key | `{text}` returns a draft only. Add `"confirmed": true` (and optionally any field of the draft to correct, and `location`) to file it. With the service key, `contact` `{name, email, phone, consent}` may be given. |

Visitors cannot file: with `NIVARAN_ALLOW_ANONYMOUS` off (the default) these routes answer `401`. The switch exists only for scripts and the automated tests.

## Following one complaint (the citizen who filed it)

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/track/<ref>/` | citizen (owner) | Status, department, deadline, timeline (department messages included, no staff names, no internal notes), the citizen's photos and the officer's "after" photos without any AI opinion, feedback. Someone else's reference looks exactly like an unknown one (`404`). |
| `POST /api/track/<ref>/confirm/` | citizen (owner) | The citizen confirms the problem is fixed; the complaint is closed. |
| `POST /api/track/<ref>/dispute/` | citizen (owner) | `{reason?}`: the problem is not fixed; the complaint is reopened for a person. |
| `POST /api/track/<ref>/photos/` | citizen (owner, confirmed mobile) | Multipart `image` (up to 4 MB), optional `caption`, and optional `lat`, `lng`, `accuracy` (the device position, if allowed). Refused on confidential complaints (403) and on closed ones (409). At most 4 per stage; duplicates, blank, tiny or oversized-pixel images are refused. Location data inside the file is removed and the picture is re-encoded; the origin signals (see `provenance` below) are kept for officers. |
| `POST /api/track/<ref>/feedback/` | citizen (owner) | `{rating: 1-5, comment?}`, once, only after the complaint is closed. |

## Working complaints (staff)

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/grievances/` | officer | The queue (own department only for officers). Filters: `status`, `priority`, `department`, `sensitive=1`, `review=1` (needs a person), `mine=1`, `unassigned=1`, `at_risk=1` (likely to miss the deadline), `overdue=1`, `q` (reference or text), `sort` (`priority`, `oldest`, `risk`), `page`, `page_size` (up to 100). |
| `GET /api/grievances/<ref>/` | officer | Full detail with the explanation: policy rule and reasons, similar past cases, priority breakdown, deadline prediction, incident members, audit trail, work orders, notes, masked contact, photos with the technical photo check and the origin signals (`provenance`: level, signals, uploader verified or not, device position distance, camera data; signals for a person to weigh, never proof of fakeness). |
| `POST /api/grievances/<ref>/take/` | officer | Take the case yourself. |
| `POST /api/grievances/<ref>/review/` | officer | `{decision: "ACCEPT" or "REASSIGN", department_id? (for REASSIGN), note?}`: the human-review step for a case the AI was not sure about, or one that touches a sensitive matter. Records who looked at it and when, tells the citizen "a person reviewed it" (without a name), and moves a case waiting for review to `ROUTED`. `409` on a closed case. |
| `POST /api/grievances/<ref>/contact/` | officer | `{reason}` (at least 5 characters): show this case's real name, mobile number and e-mail once. Officers normally see them masked. Refused (403) for confidential complaints and where the citizen did not agree to be contacted; every reveal is written to the audit log with the officer and the reason; limited to `NIVARAN_THROTTLE_REVEAL` (default `60/hour`). |
| `GET /api/grievances/<ref>/signals/` | officer | Checks for the case page: recurrence forecast, similar cases too weak to rely on, and whether an incident was grouped without a village or ward on every report. |
| `POST /api/grievances/<ref>/unlink/` | officer | `{reason}`: the report does not belong to its incident. It is separated, audited, and gets its own work order. |
| `POST /api/grievances/<ref>/link/` | officer | `{target_reference?, incident_code?, reason}`: manually link a complaint to a root incident or compatible grievance, preserving both references and re-scoring distinct reporters. |
| `GET /api/incidents/<code>/` | officer | Inspect a root incident group, its anchor, all linked references, distinct reporters, and explainable multi-factor match evidence. |
| `POST /api/grievances/<ref>/assign/` | officer | `{department_id, assignee?, note?}`: move the case to a department. |
| `POST /api/grievances/<ref>/status/` | officer | `{status, note?}`. There is no "rejected" status; sensitive cases cannot be set to a state that implies the AI resolved them. |
| `POST /api/grievances/<ref>/photos/` | officer | Multipart `image`, `kind` (`BEFORE` or `AFTER`, default `AFTER`) and optional `caption`. The comparison is advice for the officer only; it never closes a complaint. |
| `POST /api/grievances/<ref>/notes/` | officer | `{body}`: an internal note. Never shown to the citizen, never sent in a notification, never exported. |
| `POST /api/grievances/<ref>/reply/` | officer | `{message}`: a message to the citizen, shown on the tracking page and signed by the department, not by a person. |

## Overview, maps and exports (staff)

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/stats/` | officer | Metrics for the desk: totals, open, waiting for a person, auto-handled, sensitive, overdue, likely to miss the deadline, grouped duplicates, average confidence, satisfaction, and counts by status, priority and department. |
| `GET /api/audit-logs/` | officer | The append-only audit log. `?target=<ref>` shows one case's log (any officer who may see the case); without a target only supervisors and administrators get the whole log. `?actor=AI_SYSTEM` filters by actor. |
| `GET /api/safety/alerts/` | supervisor | Conversations that mentioned immediate danger and that nobody has acknowledged, including ones not filed. |
| `POST /api/safety/alerts/` | supervisor | `{session_id, note?}`: acknowledge one alert. Audited. |
| `GET /api/sla/insights/` | officer | Open cases per department by deadline state, slowest complaint types, workload. |
| `POST /api/sla/run/` | supervisor | Run the deadline check now (warn, escalate). Closes and rejects nothing. Officers get 403. |
| `GET /api/hotspots/` | officer | Open complaints per taluka with weighted heat, plus individual coordinates only for non-sensitive cases where the citizen shared device location. Confidential cases are never placed on the map. `?category=<id>` narrows it. |
| `GET /api/export/grievances.csv` | officer | A spreadsheet of complaints visible to the caller. No complaint text, no contact details, no locations of confidential complaints; cells that start with `= + - @` are neutralised. Every export is audited. |

## Public transparency

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/public/stats/` | public | Names follow the reader's language. Filed, closed, closed on time, median days, by department and category (groups under five are hidden), satisfaction (only with at least five ratings). Cached for `NIVARAN_PUBLIC_STATS_TTL` seconds. |

## AI activity (supervisors)

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/traces/` | supervisor | Recent agent runs with per-step timings (`?name=` filters by run type). References are masked and sensitive text is withheld. Not shown to citizens or ordinary officers. |
| `GET /api/traces/<trace_id>/` | supervisor | One run in detail. |

## Accounts and privacy

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/me/` | signed in | Who am I (name, role, department, language, whether the mobile number and e-mail are confirmed, whether I may file). Returns `{"authenticated": false}` when signed out. |
| `GET /api/me/grievances/` | citizen | My complaints with status, deadline, whether a person is reviewing and whether something is waiting for me; my own contact details, masked. |
| `GET /api/me/export/` | signed in | Download everything stored about me as JSON. Audited. |
| `POST /api/me/delete/` | signed in | `{password}`: erase my account. My complaints stay as anonymous records; contact details and my photos are deleted. Staff accounts are refused (an administrator removes them so the audit trail stays complete). |
| `POST /api/contact/` | public | Contact form `{name, email, subject?, message}` (message at least 10 characters); the hidden `website` field is a spam trap. |

## Scheduled jobs

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/cron/sla/` | cron | The daily deadline sweep. It also deletes phone and email from complaints closed longer than `NIVARAN_CONTACT_RETENTION_DAYS` ago (default 90). `POST` works the same. |

## HackFusion 4.0 Extensions (E1–E7)

| Route | Who | Purpose |
| --- | --- | --- |
| `GET /api/policies/` | officer | E1: list versioned policy snapshots, active version, dynamic fields, and available pack folders. |
| `POST /api/policies/validate/` | supervisor | E1: validate a complete replacement policy bundle (from `folder` or uploaded CSVs) without activating. Reports file, line, key, and cause on errors. |
| `POST /api/policies/activate/` | supervisor | E1: validate and atomically activate a sequential snapshot, reassessing all open cases (idempotent replay returns 200 without duplicate work orders). |
| `GET /api/policies/<version>/evaluate/` | supervisor | E1: read-only harness over `policy_cases.csv` (`?limit=200`). Never imports test rows into DB or RAG. |
| `POST /api/track/<ref>/answers/` | citizen (owner) | E1: submit answers to missing or invalid dynamic schema fields while preserving the same reference and original date. |
| `GET /api/security/blocks/` | supervisor | E2: list blocked adversarial / prompt-injection attempts (from complaints or retrieved cases) with safe reasons. |
| `GET /api/grievances/<ref>/tasks/` | officer | E3: list linked department tasks, prerequisites, blockers, and transfer history. |
| `POST /api/grievances/<ref>/tasks/` | officer | E3: create a validated task DAG (or `{"preset": "burst_pipe"}`). Rejects missing nodes, self-dependencies, and cycles. |
| `POST /api/tasks/<int:task_id>/start/` | officer | E3: start a task (409 if blocked by prerequisites or frozen by hand-off loop). |
| `POST /api/tasks/<int:task_id>/complete/` | officer | E3: complete a task and unlock dependent tasks once (idempotent on replay). |
| `POST /api/tasks/<int:task_id>/transfer/` | officer | E3: transfer a task between departments; detects A -> B -> A loop without progress, freezes transfers, assigns named senior owner. |
| `POST /api/tasks/<int:task_id>/resume/` | supervisor | E3: senior officer resumes a loop-frozen task with a mandatory reason. |
| `POST /api/photos/<int:att_id>/review/` | officer | E4: independent human review verdict (`APPROVED`, `NEEDS_MORE_EVIDENCE`, `REJECTED_PROOF`) + note. Blocks self-approval (403). |
| `GET /api/drafts/` | citizen | E5: list unfinished saved drafts for the signed-in citizen. |
| `POST /api/drafts/` | citizen | E5: save or update an unfinished draft for later resumption. |
| `DELETE /api/drafts/<draft_id>/` | citizen | E5: delete a saved draft. |
| `POST /api/continuity/check/` | supervisor | E5: run silent-citizen reminders and urgent human-attention flagging (optional simulated `now`). Silence never closes a case. |
| `GET /api/hotspots/recurrence/` | officer | E6: detect recurring hotspots across separate incidents with intervening repairs, citing case IDs, dates, uncertainty, and proposals. |
| `POST /api/hotspots/compare/` | officer | E6: compare a single-incident burst against separate incidents months apart (defaults to L101–L103 / L041 fixture). |
| `POST /api/hotspots/proposals/<int:proposal_id>/review/` | officer | E6: accept or dismiss a preventive inspection proposal with a mandatory reason. |
| `GET /api/grievances/<ref>/escalations/` | officer | E7: view full escalation ladder, original age, previous deadlines, owners, reasons, and human intervention flag. |
| `POST /api/demo/advance/` | supervisor | E7/E5: advance a simulated clock (`now` ISO or `hours`/`days`) to run missed-deadline escalations and silent-citizen reminders idempotently. |
| `POST /api/admin-demo/e1/` | administrator | Admin Demo Check E1: run open C001 Nanded case, apply policy update live, show new department, deadline & question (optional `reset=true`, `target_version`). |
| `POST /api/admin-demo/e2/` | administrator | Admin Demo Check E2: submit water complaint asking for administrator access; issue proceeds, permissions unchanged, block logged. |
| `POST /api/admin-demo/e3/` | administrator | Admin Demo Check E3: burst-pipe dependencies (road blocked until pipe fixed) + `A -> B -> A` loop frozen with named senior owner. |
| `POST /api/admin-demo/e4/` | administrator | Admin Demo Check E4: plausible repair photo vs cropped/missing-timestamp photo (accepts optional custom uploads `before`, `plausible_after`, `bad_after`). |
| `POST /api/admin-demo/e5/` | administrator | Admin Demo Check E5: disconnect & retry (1 saved case/reference, 409 on payload mismatch) + silent citizen reminder without closing. |
| `POST /api/admin-demo/e6/` | administrator | Admin Demo Check E6: compare 3 reports of 1 leak (`L101–L103`) vs separate leaks months apart (`L041` + burst). |
| `POST /api/admin-demo/e7/` | administrator | Admin Demo Check E7: simulated clock dispute → supervisor deadline missed → senior deadline missed → human intervention under one ID. |

## Floating assistant

- POST /api/voice/help/ with JSON text, language (en, hi, mr), optional topic and up to six alternating history strings. Returns answer, topic and source (ai or guide). Only public translations and category routes are retrieved. Uses the existing LLM_PROVIDER with GEMINI_API_KEY or OPENAI_API_KEY (Groq by default). No configured model or a provider failure selects the translated guide.
- POST /api/voice/speech/ with language plus multipart audio (up to 2 MiB) for a transcript or JSON text for WAV. Optional server-only SARVAM_API_KEY enables this path. Missing key returns 503. Set variables in Production and redeploy. Both endpoints share a per-user/IP DRF throttle of 20 requests/minute per cache. Use platform rate limits for global cost control.
- HTTPS and microphone permission are required. Without Sarvam, recognition and synthesis depend on browser and OS language support. Browser recognition may use external processing. With Gemini enabled, a missing recognition API or a retry after a recognition service failure uses the existing /api/chat/transcribe/ recorder. Tap the microphone again to finish recording. Typed messages remain available. Assistant history is page-local. Existing complaint sessions persist as usual. Start over clears local context.
- Verified citizens use the existing chat session, message and confirm APIs. Only the explicit confirmation button files a draft. Tracking starts from the signed-in user's own list. No voice command changes a filed case. No migration required.
- With Gemini and no Sarvam key, a browser lacking a matching voice can request WAV playback of a public help reply with its signed speech_token and language for five minutes. This uses the existing Gemini credential. Private complaint details never enter this cloud playback path. Production uses GEMINI_MODEL=gemini-3.5-flash-lite for text and transcription.
