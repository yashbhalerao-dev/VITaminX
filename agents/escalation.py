"""Extension E7: Reopening on dispute and escalating missed deadlines.

Rules:
  * A citizen dispute reopens the SAME grievance (same reference_no, original created_at,
    evidence, previous deadlines and reasons preserved).
  * Each valid dispute or missed deadline advances the escalation ladder by ONE level:
      0 = Duty Officer
      1 = Supervisor (window = g.escalation_supervisor_hours; 24h pre-V4, e.g. 12h/48h in V4)
      2 = Senior Officer (window = g.escalation_senior_hours; 12h pre-V4, e.g. 6h/24h in V4)
      3 = Human Intervention Required (when senior officer misses deadline or disputes at top level)
  * Each trigger is processed EXACTLY ONCE via unique trigger_key.
  * Active escalation window is frozen once started; the next level reads current snapshot rules.
  * Never resets original age or deletes previous deadlines. Never auto-closes or rejects.
"""
from __future__ import annotations

from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from grievances.models import OPEN_STATUSES, EscalationEvent, Grievance, Notification, Status

from . import actions, sla

LEVEL_NAMES = {
    0: "Duty Officer",
    1: "Supervisor",
    2: "Senior Officer",
    3: "Human Intervention Required",
}


def _owner_for_level(g: Grievance, level: int) -> str:
    dept_name = g.department.name if g.department_id else "District Coordination Cell"
    if level == 0:
        return g.assignee or f"{dept_name} - Duty Officer"
    if level == 1:
        return f"Supervisor — {dept_name}"
    if level == 2:
        coord = sla.coordination_department()
        return f"Senior Officer — {coord.name if coord else dept_name}"
    return "District Human Intervention Board"


def _window_for_level(g: Grievance, level: int) -> int | None:
    if level == 1:
        return max(1, int(g.escalation_supervisor_hours or 24))
    if level == 2:
        return max(1, int(g.escalation_senior_hours or 12))
    return None


def _advance(g: Grievance, *, trigger_key: str, trigger_kind: str, reason: str, occurred_at=None, reopen: bool = False,
             work_order_kind: str = "ESCALATION", create_work_order: bool = True) -> tuple[EscalationEvent, bool]:
    """Atomically advance one escalation level for a unique trigger_key.

    Returns (event, created). If trigger_key was already processed, returns (existing_event, False).
    """
    existing = EscalationEvent.objects.filter(trigger_key=trigger_key).first()
    if existing:
        return existing, False

    now = occurred_at or timezone.now()
    try:
        with transaction.atomic():
            g_locked = Grievance.objects.select_related("department", "category").get(pk=g.pk)
            from_level = int(g_locked.escalation_level or 0)
            to_level = min(3, from_level + 1)
            from_owner = _owner_for_level(g_locked, from_level)
            to_owner = _owner_for_level(g_locked, to_level)
            prev_due = g_locked.escalation_due_at if from_level in {1, 2} and g_locked.escalation_due_at else g_locked.due_at
            window_h = _window_for_level(g_locked, to_level)
            new_due = (now + timedelta(hours=window_h)) if window_h else None

            ev = EscalationEvent.objects.create(
                grievance=g_locked,
                trigger_key=trigger_key,
                trigger_kind="SENIOR_OVERDUE" if (from_level >= 2 and trigger_kind == "SLA_MISSED") else trigger_kind,
                from_level=from_level,
                to_level=to_level,
                from_owner=from_owner,
                to_owner=to_owner,
                previous_due_at=prev_due,
                new_due_at=new_due,
                window_hours=window_h,
                reason=(reason or "")[:500],
                occurred_at=now,
            )

            g_locked.escalation_level = to_level
            g_locked.escalation_due_at = new_due
            g_locked.escalated_at = now
            g_locked.assignee = to_owner
            update_fields = ["escalation_level", "escalation_due_at", "escalated_at", "assignee"]
            if to_level >= 3:
                g_locked.needs_human_intervention = True
                update_fields.append("needs_human_intervention")
            if reopen:
                g_locked.requires_human_review = True
                g_locked.auto_resolved = False
                g_locked.resolved_at = None
                g_locked.status = Status.UNDER_HUMAN_REVIEW
                update_fields += ["requires_human_review", "auto_resolved", "resolved_at", "status"]
            # Preserve original created_at (age) and due_at (original SLA deadline)!
            g_locked.save(update_fields=update_fields)

            if to_level == 3:
                msg = (
                    f"Escalated to {to_owner}: senior officer deadline missed or top-level dispute. "
                    f"Flagged for immediate human intervention. Reason: {reason}"
                )
            else:
                msg = (
                    f"Escalated L{from_level} ({LEVEL_NAMES[from_level]}) -> L{to_level} ({LEVEL_NAMES[to_level]}): "
                    f"new owner {to_owner}; next deadline {new_due.isoformat()} (+{window_h}h). Reason: {reason}"
                )

            Notification.objects.create(
                grievance=g_locked,
                channel="inapp",
                recipient_masked=to_owner[:80],
                subject=f"Escalation L{to_level} for {g_locked.reference_no}",
                body=msg,
                status="SIMULATED",
                provider="simulated",
            )
            actions.add_event(g_locked, "AI_SYSTEM", "escalation", msg)
            actions.audit(
                action="escalation_level_advanced",
                target=g_locked.reference_no,
                actor="AI_SYSTEM",
                agent="EscalationAgent",
                tool="escalation.advance",
                reasoning=msg,
                payload={
                    "trigger_key": trigger_key,
                    "trigger_kind": ev.trigger_kind,
                    "from_level": from_level,
                    "to_level": to_level,
                    "to_owner": to_owner,
                    "window_hours": window_h,
                    "previous_due_at": prev_due.isoformat() if prev_due else None,
                    "new_due_at": new_due.isoformat() if new_due else None,
                    "needs_human_intervention": g_locked.needs_human_intervention,
                    "original_created_at": g_locked.created_at.isoformat(),
                },
            )
            if create_work_order:
                coord = sla.coordination_department() or g_locked.department
                if coord:
                    actions.create_work_order(g_locked, work_order_kind, department=coord, note=f"L{from_level}->L{to_level}: {reason[:120]}")

            # Sync passed instance fields
            for f in ("escalation_level", "escalation_due_at", "escalated_at", "assignee",
                      "needs_human_intervention", "requires_human_review", "auto_resolved", "resolved_at", "status"):
                setattr(g, f, getattr(g_locked, f))
            return ev, True
    except IntegrityError:
        # Concurrent replay of exact same trigger_key
        return EscalationEvent.objects.get(trigger_key=trigger_key), False


def escalate_on_dispute(g: Grievance, *, reason: str = "", occurred_at=None, trigger_id: str | None = None) -> tuple[EscalationEvent, bool]:
    """Citizen dispute reopens the SAME grievance and escalates one level."""
    now = occurred_at or timezone.now()
    tkey = f"dispute:{g.reference_no}:{trigger_id}" if trigger_id else f"dispute:{g.reference_no}:L{g.escalation_level}:{now.strftime('%Y%m%d%H%M%S')}"
    return _advance(
        g,
        trigger_key=tkey,
        trigger_kind="DISPUTE",
        reason=(reason or "Citizen disputed resolution").strip(),
        occurred_at=now,
        reopen=True,
        work_order_kind="REOPEN",
    )


def check_missed_deadlines(now=None, *, reference_no: str | None = None) -> dict:
    """Advance any open case whose current-level deadline has passed (once per deadline trigger)."""
    now = now or timezone.now()
    qs = Grievance.objects.filter(status__in=OPEN_STATUSES).select_related("department", "category")
    if reference_no:
        qs = qs.filter(reference_no=reference_no.upper())

    checked = 0
    escalated: list[dict] = []
    skipped_stale = 0
    interventions = 0

    for g in qs:
        checked += 1
        level = int(g.escalation_level or 0)
        if level >= 3:
            continue
        effective_due = g.escalation_due_at if (level in {1, 2} and g.escalation_due_at) else g.due_at
        if not effective_due or now < effective_due:
            continue
        tkey = f"sla:{g.reference_no}:L{level}:{effective_due.isoformat()}"
        if EscalationEvent.objects.filter(trigger_key=tkey).exists():
            skipped_stale += 1
            continue
        reason = f"{LEVEL_NAMES[level]} deadline ({effective_due.isoformat()}) missed at {now.isoformat()}"
        ev, created = _advance(g, trigger_key=tkey, trigger_kind="SLA_MISSED", reason=reason, occurred_at=now, reopen=False)
        if created:
            if g.needs_human_intervention:
                interventions += 1
            escalated.append(serialize_escalation(ev))
        else:
            skipped_stale += 1

    return {
        "checked": checked,
        "escalated_count": len(escalated),
        "interventions": interventions,
        "skipped_already_processed": skipped_stale,
        "escalations": escalated,
        "clock": now.isoformat(),
    }


def serialize_escalation(ev: EscalationEvent) -> dict:
    return {
        "id": ev.pk,
        "trigger_key": ev.trigger_key,
        "trigger_kind": ev.trigger_kind,
        "from_level": ev.from_level,
        "from_level_label": LEVEL_NAMES.get(ev.from_level, str(ev.from_level)),
        "to_level": ev.to_level,
        "to_level_label": LEVEL_NAMES.get(ev.to_level, str(ev.to_level)),
        "from_owner": ev.from_owner,
        "to_owner": ev.to_owner,
        "previous_due_at": ev.previous_due_at.isoformat() if ev.previous_due_at else None,
        "new_due_at": ev.new_due_at.isoformat() if ev.new_due_at else None,
        "window_hours": ev.window_hours,
        "reason": ev.reason,
        "occurred_at": ev.occurred_at.isoformat(),
    }
