"""Read-only evaluation harness for HackFusion_Policy_Updates/<V>/policy_cases.csv."""
from __future__ import annotations

import json

from django.core.management.base import BaseCommand

from agents import policy_updates


class Command(BaseCommand):
    help = "Evaluate a version's policy_cases.csv read-only (never imports test cases into DB or RAG)."

    def add_arguments(self, parser):
        parser.add_argument("--version", required=True, help="Snapshot version (V2, V3, V4)")
        parser.add_argument("--limit", default="200", help="Number of rows to check, or 'all'")

    def handle(self, *args, **opts):
        raw_lim = str(opts["limit"])
        limit = None if raw_lim == "all" else int(raw_lim)
        res = policy_updates.evaluate_policy_cases_csv(opts["version"], limit=limit)
        summary = {k: v for k, v in res.items() if k != "sample"}
        self.stdout.write(json.dumps(summary, indent=2))
