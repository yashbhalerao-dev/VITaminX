# Extensions E1–E7 Roadmap

Branch: `agent/extensions-e1-e7` (branched from `main` at `70c7e3a`).
Requirements: [PROJECT_MASTER_CONTEXT.md](../../../PROJECT_MASTER_CONTEXT.md#5-seven-mandatory-extensions).

| Ext | Title | Status | Key Modules |
|---|---|---|---|
| E1 | Live policy and schema changes (V2–V4, invalid_V3, replay, schema validation) | Implemented & tested | `core/models.py`, `agents/policy_updates.py`, `core/management/commands/evaluate_policy_cases.py`, `web/templates/web/officer_policies.html`, `web/static/web/js/policies.js`, `web/static/web/js/ext_track.js`, `tests/test_ext_e1_policy.py` |
| E2 | Adversarial inputs and prompt injection | Implemented & tested | `agents/security.py`, `agents/tracing.py`, `agents/intake.py`, `agents/orchestrator.py`, `tests/test_ext_e2_security.py` |
| E3 | Department dependencies and hand-off loops | Implemented & tested | `grievances/models.py`, `agents/tasks.py`, `agents/actions.py`, `web/static/web/js/ext_case.js`, `tests/test_ext_e3_tasks.py` |
| E4 | Field verification and anti-spoofing | Implemented & tested | `agents/images.py`, `agents/provenance.py`, `agents/vision.py`, `agents/photos.py`, `core/i18n/strings/officer.py`, `tests/test_ext_e4_evidence.py` |
| E5 | Silent citizens and poor connectivity | Implemented & tested | `agents/continuity.py`, `web/static/web/js/chat.js`, `tests/test_ext_e5_continuity.py` |
| E6 | Recurring hotspots and possible root causes | Implemented & tested | `agents/hotspots.py`, `web/static/web/js/ext_hotspots.js`, `tests/test_ext_e6_hotspots.py` |
| E7 | Reopening and escalating missed deadlines | Implemented & tested | `agents/escalation.py`, `agents/chat.py`, `agents/sla.py`, `tests/test_ext_e7_escalation.py` |

Open note: `tests/test_scripts.py::test_the_demonstration_data_shows_every_behaviour` opens `/dev/null` which is a pre-existing Unix-path issue on Windows (not introduced by E1–E7). Also remember to run `python manage.py migrate` on the local DB before starting the dev server so the two new migrations apply.
