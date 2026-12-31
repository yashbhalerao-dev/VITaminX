# Instructions for AI development agents

Run the commands below from `01_Source_Code/Backend/` (lint with `ruff check . ../Frontend --config ruff.toml`).

1. Read [PROJECT_MASTER_CONTEXT.md](PROJECT_MASTER_CONTEXT.md) for requirements. Its section 8 predates the code; check the source for implementation status.
2. Work on your own branch. Never push to `main` or force-push without authorization.
3. Keep your roadmap and log in `docs/agent-work/<your-area>/`. Never edit another agent's folder.
4. Before committing: `python -m pytest`, `ruff check .`, `python manage.py makemigrations --check --dry-run`.
5. Commit a migration together with its model change. Check other branches before numbering a new one.
6. No secrets, `.env` files or real personal data. The repository is public.
7. Report only what you ran. Never fake a response or mark an untested feature verified.
8. The AI never rejects or closes a grievance, and safety signals only tighten handling.

Core audit (C1-C6): [docs/agent-work/core-audit/](docs/agent-work/core-audit/CONTINUATION_LOG.md)
