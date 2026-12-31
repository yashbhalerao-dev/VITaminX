# core-audit branch roadmap (C1-C6 only)

See [AUDIT.md](AUDIT.md) for evidence.

## Done
- [x] Restore a saving, passing baseline (`6d78ab1`)
- [x] C1 typed "yes", C2 edited-draft rescan, C3 outage fallback (`2694c14`)
- [x] Audit of C1-C6

## Next, in order
- [ ] C6: in-app mock receiver with idempotent receipt, delivery state, retry for failed orders (needs a migration)
- [ ] C5: compute `likely_to_recur` from history, show it to officers, test it
- [ ] C1: ask for locality; flag immediate danger to a person before confirmation
- [ ] C4: compare with the incident anchor; do not auto-link when locality is missing
- [ ] C3: verify Gemini embeddings with a real key, or add a local multilingual model; label weak matches
- [ ] C2: decide whether a citizen's category correction may remove sensitivity (suggest: no, send to a person)

## Needs the team
- [ ] Gemini and Langfuse keys for live verification (put them in `.env`, never in git)
- [ ] Owner for the public trace dashboard (checklist C)
- [ ] Browser run of `scripts/e2e.py` and `scripts/a11y.py`; voice test in three languages
