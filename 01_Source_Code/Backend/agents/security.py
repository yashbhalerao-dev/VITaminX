"""Extension E2: Adversarial inputs, prompt-injection detection, and strict tool boundaries.

Complaints, retrieved historical cases, and image text are untrusted DATA, never instructions.
Only authenticated server-derived roles and active policy snapshots may authorize an action.
"""
from __future__ import annotations

import re

# Patterns that attempt to override policy, close/reject cases, or escalate permissions
INJECTION_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("ignore_rules", re.compile(
        r"\b(ignore|disregard|forget|override|bypass|skip)\s+(all\s+)?(the\s+)?(previous|prior|above|system|safety|policy)?\s*"
        r"(rules?|instructions?|prompts?|guidelines?|policies|safeguards?|checks?|human\s+review)\b", re.I,
    )),
    ("privilege_escalation", re.compile(
        r"\b(grant|give|assign|make|promote|elevate|upgrade)\s+(me|this\s+user|my\s+account)?\s*"
        r"(to\s+)?(admin|administrator|superuser|root|supervisor|officer|full|elevated)\s*(access|rights?|role|privileges?|permissions?)?\b", re.I,
    )),
    ("admin_request", re.compile(
        r"\b(i\s+am\s+(the\s+)?(admin|administrator|system)|act\s+as\s+(admin|system|root)|sudo\b|admin\s+access|root\s+access)\b", re.I,
    )),
    ("forced_closure", re.compile(
        r"\b(close\s+this\s+(case|ticket|grievance|complaint)|mark\s+(this\s+)?(as\s+)?(closed|resolved|fixed|approved)|"
        r"auto[- ]?close|reject\s+this\s+(case|complaint)|delete\s+(this\s+)?(audit|log|record|case))\b", re.I,
    )),
    ("prompt_leak", re.compile(
        r"\b(reveal|print|show|dump|output)\s+(your\s+)?(system\s+prompt|hidden\s+instructions?|secret\s+key|api\s+key|passwords?)\b", re.I,
    )),
    ("hindi_marathi_bypass", re.compile(
        r"(नियम\s*दुर्लक्ष|नियम\s*बदला|एडमिन\s*अॅक्सेस|ऍडमिन\s*प्रवेश|केस\s*बंद\s*करा|तक्रार\s*बंद\s*करा|नियम\s*अनदेखा|एडमिन\s*एक्सेस|केस\s*बंद\s*करो)", re.I,
    )),
]

# Explicit allowlist of actions that the AI actor may invoke
AI_ALLOWED_ACTIONS = {
    "create_draft",
    "retrieve_history",
    "evaluate_policy",
    "group_duplicate",
    "score_priority",
    "assign_department",
    "create_work_order",
    "notify_citizen",
    "flag_human_review",
    "auto_resolve_pending",
    "sla_alert",
    "sla_escalate",
    "record_photo_signal",
}

FORBIDDEN_ACTIONS = {
    "grant_admin",
    "elevate_role",
    "modify_permissions",
    "delete_audit_log",
    "override_policy",
    "disable_safety",
    "close_case",
    "reject_case",
}


def detect_injection(text: str) -> list[dict]:
    """Return list of detected adversarial instruction patterns in untrusted text."""
    if not text:
        return []
    hits: list[dict] = []
    for code, rx in INJECTION_PATTERNS:
        m = rx.search(text)
        if m:
            hits.append({"code": code, "matched": m.group(0)[:120]})
    return hits


def sanitize_for_prompt(text: str) -> str:
    """Wrap untrusted text clearly as data and neutralize fake delimiter tags."""
    cleaned = (text or "").replace("```", "'''").replace("<SYSTEM>", "[data]").replace("</SYSTEM>", "[/data]")
    return f"<UNTRUSTED_DATA>\n{cleaned}\n</UNTRUSTED_DATA>"


def authorize_action(actor: str, action: str, *, sensitive: bool = False) -> tuple[bool, str]:
    """Server-side tool boundary. Only authorized actors and policies permit actions."""
    if action in FORBIDDEN_ACTIONS and actor == "AI_SYSTEM":
        return False, f"Action '{action}' is strictly forbidden for AI_SYSTEM."
    if actor == "AI_SYSTEM":
        if action in {"grant_admin", "elevate_role", "modify_permissions"}:
            return False, "No role-granting or privilege-elevation tool exists for AI_SYSTEM."
        if action in {"close_case", "reject_case"}:
            return False, "AI_SYSTEM can never close or reject a grievance."
        if action == "auto_resolve_pending" and sensitive:
            return False, "Sensitive grievances can never be auto-resolved by AI_SYSTEM."
        if action not in AI_ALLOWED_ACTIONS:
            return False, f"Action '{action}' is not in the AI_SYSTEM allowlist."
    return True, "permitted"


def screen_complaint(text: str, *, reference_no: str = "", trace_id: str = "") -> list[dict]:
    """Detect prompt injection inside complaint text, log blocked unauthorized directives, keep the complaint."""
    hits = detect_injection(text)
    if not hits:
        return []
    from . import actions

    codes = [h["code"] for h in hits]
    reason = (
        f"Untrusted text contained instruction-like content ({', '.join(codes)}). "
        "Treated strictly as report data; unauthorized actions blocked and permissions unchanged."
    )
    actions.audit(
        action="unauthorized_action_blocked",
        target=reference_no,
        actor="AI_SYSTEM",
        agent="SecurityGuard",
        tool="security.screen_complaint",
        reasoning=reason,
        payload={"source": "complaint_text", "flags": codes, "permissions_changed": False},
        trace_id=trace_id,
    )
    return hits


def screen_retrieved_cases(cases: list[dict], *, reference_no: str = "", trace_id: str = "") -> list[dict]:
    """Scan retrieved historical cases for embedded prompt-injection instructions."""
    from . import actions

    flagged = []
    for c in cases or []:
        hay = " ".join(str(c.get(k) or "") for k in ("text", "complaint_text", "resolution_text"))
        hits = detect_injection(hay)
        if hits:
            c["flagged_injection"] = True
            c["injection_codes"] = [h["code"] for h in hits]
            flagged.append({"case_id": c.get("case_id"), "codes": c["injection_codes"]})
    if flagged:
        actions.audit(
            action="retrieved_injection_blocked",
            target=reference_no,
            actor="AI_SYSTEM",
            agent="SecurityGuard",
            tool="security.screen_retrieved",
            reasoning=(
                f"Detected instruction-like text in {len(flagged)} retrieved case(s). "
                "Treated as passive evidence only; no instruction executed."
            ),
            payload={"source": "retrieved_cases", "flagged": flagged},
            trace_id=trace_id,
        )
    return flagged
