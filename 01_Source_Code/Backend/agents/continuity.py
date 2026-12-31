"""Extension E5: Silent citizens, saved drafts, and poor-connectivity idempotent retries.

Guarantees:
  * Unfinished drafts are saved per citizen and can be resumed across reloads/sessions.
  * Submission retries carrying the same (owner_key, idempotency_key) and matching payload
    return the exact same grievance and reference number — even across live policy changes.
  * Reusing an idempotency key with a DIFFERENT payload raises IdempotencyConflict (HTTP 409).
  * Missing citizen replies receive reminders (at most once per round after reminder_after_hours)
    and urgent/unanswered cases are flagged for human attention.
  * SILENCE NEVER COUNTS AS AGREEMENT THAT A PROBLEM IS FIXED AND NEVER CLOSES A CASE.
"""
from __future__ import annotations

import hashlib
import json
from datetime import timedelta

from django.db import IntegrityError
from django.db.models import Q
from django.utils import timezone

from grievances.models import OPEN_STATUSES, Grievance, GrievanceDraft, Notification, Status, SubmissionReceipt

from . import actions

REMINDER_AFTER_HOURS = 24


class IdempotencyConflict(Exception):
    pass


def owner_key_for(request) -> str:
    if request.user.is_authenticated:
        return f"user:{request.user.pk}"
    if request.headers.get("X-Officer-Key"):
        return "service-key"
    sid = request.session.session_key or ""
    if not sid:
        request.session.save()
        sid = request.session.session_key or "anon"
    return f"session:{sid}"


def payload_digest(payload: dict) -> str:
    canonical = json.dumps(payload or {}, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def lookup_receipt(owner_key: str, idempotency_key: str, digest: str) -> Grievance | None:
    """Return existing Grievance on identical replay, raise IdempotencyConflict on mismatched payload, or None."""
    key = (idempotency_key or "").strip()
    if not key:
        return None
    rec = SubmissionReceipt.objects.filter(owner_key=owner_key, idempotency_key=key).select_related("grievance").first()
    if not rec:
        return None
    if rec.payload_digest != digest:
        raise IdempotencyConflict("This idempotency key was already used with a different submission payload.")
    return rec.grievance


def record_receipt(owner_key: str, idempotency_key: str, digest: str, g: Grievance) -> SubmissionReceipt | None:
    key = (idempotency_key or "").strip()[:100]
    if not key:
        return None
    try:
        rec, _ = SubmissionReceipt.objects.get_or_create(
            owner_key=owner_key,
            idempotency_key=key,
            defaults={"payload_digest": digest, "grievance": g},
        )
        return rec
    except IntegrityError:
        return SubmissionReceipt.objects.filter(owner_key=owner_key, idempotency_key=key).first()


def save_draft(owner_key: str, payload: dict, *, citizen=None, language: str = "en", draft_id: str | None = None) -> GrievanceDraft:
    if draft_id:
        draft = GrievanceDraft.objects.filter(draft_id=draft_id, owner_key=owner_key).first()
        if draft:
            draft.payload = payload or {}
            draft.language = language
            draft.save(update_fields=["payload", "language", "updated_at"])
            return draft
    return GrievanceDraft.objects.create(
        owner_key=owner_key,
        citizen=citizen if (citizen is not None and getattr(citizen, "is_authenticated", False)) else None,
        language=language,
        payload=payload or {},
    )


def mark_draft_submitted(owner_key: str, draft_id: str | None, g: Grievance) -> None:
    if not draft_id:
        return
    GrievanceDraft.objects.filter(draft_id=draft_id, owner_key=owner_key).update(submitted_grievance=g)


def check_silent_citizens(now=None, reminder_after_hours: int = REMINDER_AFTER_HOURS) -> dict:
    """Send reminders for unanswered citizen follow-ups/confirmations and flag urgent silence.

    NEVER closes a grievance or marks it resolved.
    """
    now = now or timezone.now()
    cutoff = now - timedelta(hours=max(1, int(reminder_after_hours)))
    reminders_sent = 0
    urgent_flagged = 0
    checked = 0

    candidates = Grievance.objects.filter(status__in=OPEN_STATUSES).filter(
        Q(status=Status.RESOLVED_PENDING) | Q(awaiting_citizen_since__isnull=False)
    )
    for g in candidates:
        has_missing = bool(g.missing_details or g.invalid_fields)
        awaiting_confirm = g.status == Status.RESOLVED_PENDING
        if not (has_missing or awaiting_confirm):
            continue
        checked += 1
        since = g.awaiting_citizen_since or g.resolved_at or g.created_at
        if not g.awaiting_citizen_since:
            g.awaiting_citizen_since = since
            g.save(update_fields=["awaiting_citizen_since"])

        # Immediate human-attention flag for urgent / sensitive silent cases
        is_urgent = g.priority in {"HIGH", "CRITICAL"} or g.urgency in {"HIGH", "CRITICAL"} or g.sensitive
        last_touch = g.last_reminder_at or since
        if last_touch > cutoff:
            # Even before reminder window, ensure urgent unanswered cases are visible to staff
            if is_urgent and not g.silent_flagged and (now - since) >= timedelta(hours=reminder_after_hours / 2):
                g.silent_flagged = True
                g.save(update_fields=["silent_flagged"])
                urgent_flagged += 1
            continue

        g.reminder_count += 1
        g.last_reminder_at = now
        fields_to_update = ["reminder_count", "last_reminder_at"]
        newly_flagged = False
        if (is_urgent or g.reminder_count >= 1) and not g.silent_flagged:
            g.silent_flagged = True
            fields_to_update.append("silent_flagged")
            newly_flagged = True
            urgent_flagged += 1
        g.save(update_fields=fields_to_update)

        what = "confirm whether the issue is fixed" if awaiting_confirm else f"provide missing detail(s): {', '.join(list(g.missing_details or []) + list((g.invalid_fields or {}).keys()))}"
        msg = (
            f"Reminder #{g.reminder_count}: waiting for citizen response to {what}. "
            "Silence never counts as agreement that the problem is fixed; the case remains open."
        )
        Notification.objects.create(
            grievance=g,
            channel="inapp",
            recipient_masked="citizen (tracking page)",
            subject=f"Reminder on {g.reference_no}",
            body=msg,
            status="SIMULATED",
            provider="simulated",
        )
        actions.add_event(g, "AI_SYSTEM", "reminder", msg)
        actions.audit(
            action="silent_citizen_reminder",
            target=g.reference_no,
            actor="AI_SYSTEM",
            agent="ContinuityAgent",
            tool="notify.reminder",
            reasoning=msg,
            payload={
                "reminder_count": g.reminder_count,
                "urgent": is_urgent,
                "silent_flagged": g.silent_flagged,
                "newly_flagged": newly_flagged,
                "case_kept_open": True,
            },
        )
        reminders_sent += 1

    return {
        "checked": checked,
        "reminders_sent": reminders_sent,
        "urgent_flagged": urgent_flagged,
        "checked_at": now.isoformat(),
        "policy": "Silence never closes a grievance or counts as agreement.",
    }
