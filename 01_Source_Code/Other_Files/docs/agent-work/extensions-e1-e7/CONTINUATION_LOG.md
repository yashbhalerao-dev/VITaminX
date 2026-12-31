# Continuation Log — Extensions E1–E7

## 2026-12-30 · Branch `agent/extensions-e1-e7`

- Base: `main` at `70c7e3a`.
- Policy pack present locally at `HackFusion_Policy_Updates/` (V2, V3, V4, `invalid_V3`, `README.txt`).
- Implemented all 7 mandatory extensions (E1–E7) following `PROJECT_MASTER_CONTEXT.md` and `HackFusion_Policy_Updates/README.txt`:
  - Migrations created: `core/migrations/0002_policysnapshot_policyfielddef_policydepartment_and_more.py` and `grievances/migrations/0006_attachment_review_note_attachment_review_verdict_and_more.py`.
  - API routes documented in `docs/API.md` (verified by `tests/test_docs.py`).
  - Translations added for new provenance signals and `nav.policies` across English, Hindi, and Marathi (verified by `tests/test_i18n.py`).
  - UI wired via `officer_policies.html`, `policies.js`, `ext_case.js`, `ext_hotspots.js`, `ext_track.js`, and offline retry in `chat.js`.
- Verification:
  - `python manage.py makemigrations --check --dry-run` → No changes detected.
  - `python -m ruff check .` → All checks passed!
  - `python manage.py check` → System check identified no issues (0 silenced).
  - Full `python -m pytest -q` run found 4 failures:
    - 3 real regressions fixed immediately:
      1. `test_guards.py::test_dispute_reopens_for_a_human_and_dispatches_a_reopen_work_order` — fixed by emitting `work_order_kind="REOPEN"` in `agents/escalation.py::escalate_on_dispute`.
      2. `test_sla.py::test_sweep_escalates_after_a_breach_exactly_once_and_never_closes` — fixed by recording L0 → L1 in `agents/sla.py` via `escalation._advance(..., create_work_order=False)` so only one `ESCALATION` work order is created.
      3. `test_v4_access.py::test_the_citizens_own_data_carries_no_ai_scoring` — fixed by renaming `policy_version` → `rules_version` in citizen `tracking_view` (`agents/chat.py`, `web/static/web/js/ext_track.js`).
    - 1 pre-existing Windows issue untouched: `tests/test_scripts.py::test_the_demonstration_data_shows_every_behaviour` opens `/dev/null`.
  - Re-run after fixes (`test_guards.py`, `test_sla.py`, `test_v4_access.py`, `test_ext_e1`..`e7`) → 87 passed, 0 failed.
  - Docs and i18n (`test_docs.py`, `test_i18n.py`) → passed in earlier run (34 passed with E1–E7).
- Added **Administrator Sign-in & All-7-Extensions Demo Dashboard**:
  - Dedicated sign-in route `/accounts/admin-login/` (`admin_login.html`) linked from both `/accounts/login/` and `/officer/login/` as **Sign in as Administrator**.
  - Username field on both `admin_login.html` and `staff_login.html` uses `type="text"` so usernames like `admin` work in the browser.
  - Password is not stored in source code (per `AGENTS.md` rule 6); `db.sqlite3` was migrated and the local `admin` account (`Role.ADMIN`) was created and verified via `authenticate()`.
  - Admin dashboard at `/officer/admin-dashboard/` with cards & live backend endpoints (`/api/admin-demo/e1/` through `/api/admin-demo/e7/`) plus **Run All 7 Demo Checks** and custom photo upload support for E4.
  - Verified: `test_admin_dashboard.py`, `test_docs.py`, `test_i18n.py` → 16 passed; `ruff check .` → clean; `makemigrations --check --dry-run` → No changes detected; `manage.py check` → 0 issues.
  - Note: Real-browser UI walkthrough was not run in this session.

## 2026-12-30 · Administrator access hardening

- Restricted `/officer/admin-dashboard/` and all seven `/api/admin-demo/eN/` routes to `Role.ADMIN`; supervisors and citizens receive 403. Added an administrator-only dashboard navigation link and aligned README/API documentation.
- Made the README documentation test read UTF-8 explicitly so it runs on Windows code pages.
- Verification: `python -m pytest tests/test_admin_dashboard.py tests/test_docs.py tests/test_i18n.py -q` → 16 passed; `python -m ruff check .` → all checks passed; `python manage.py makemigrations --check --dry-run` → no changes detected; `python manage.py check` → no issues.
- Local `admin` account exists, is active, has `Role.ADMIN`, and accepts the requested password. No credential was added to source.

## 2026-12-30 · Map location and OSM tile access

- Added consented, non-sensitive case GPS pins to `/api/hotspots/`, retaining aggregate taluka heat markers and omitting confidential/sensitive case coordinates. Updated the map popup, status region, translations, and API docs.
- Diagnosed the screenshot's OpenStreetMap tile `403`: Django's `SECURE_REFERRER_POLICY = "same-origin"` suppressed the cross-origin referrer required by OSM. Changed it to `strict-origin-when-cross-origin`, which sends only the site origin.
- Verification: 65 focused web, hotspot API, i18n, and docs tests passed; Ruff passed; Django check passed; migration check reported no changes; JavaScript syntax check passed. Live `/officer/map/` response carried the new referrer policy, and one OSM tile request with origin-only referrer returned HTTP 200.
