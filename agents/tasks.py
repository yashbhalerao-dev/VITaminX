"""Extension E3: Cross-department task dependencies and hand-off loop detection.

One grievance can require several teams. Each linked task has an owner, deadline, status,
required flag, and prerequisites. Parent grievance stays open until all required tasks complete.
If departments return an unchanged task A -> B -> A without a validated milestone, transfers
freeze automatically, a named senior officer takes responsibility, and history is preserved.
"""
from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from core.models import Department
from grievances.models import Grievance, GrievanceTask, TaskTransfer

from . import actions, sla


class TaskError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.message = message
        self.status = status


def _validate_dag(nodes: list[dict]) -> None:
    """Reject missing nodes, duplicate codes, self-dependencies, and dependency cycles."""
    codes = set()
    for n in nodes:
        code = (n.get("code") or "").strip().upper()
        if not code:
            raise TaskError("Every task requires a non-empty code.", status=422)
        if code in codes:
            raise TaskError(f"Duplicate task code {code!r}.", status=422)
        codes.add(code)

    graph: dict[str, list[str]] = {}
    for n in nodes:
        code = n["code"].strip().upper()
        deps = [d.strip().upper() for d in (n.get("depends_on") or []) if d]
        for d in deps:
            if d == code:
                raise TaskError(f"Task {code} cannot depend on itself.", status=422)
            if d not in codes:
                raise TaskError(f"Task {code} depends on unknown task {d}.", status=422)
        graph[code] = deps

    state: dict[str, int] = {}  # 0=unvisited, 1=visiting, 2=done

    def dfs(u: str):
        state[u] = 1
        for v in graph[u]:
            if state.get(v) == 1:
                raise TaskError(f"Dependency cycle detected involving {u} -> {v}.", status=422)
            if state.get(v, 0) == 0:
                dfs(v)
        state[u] = 2

    for c in codes:
        if state.get(c, 0) == 0:
            dfs(c)


def _cap_deadline(base_time, hours: int, parent_due):
    dt = base_time + timedelta(hours=max(1, int(hours)))
    if parent_due and dt > parent_due:
        return parent_due
    return dt


def create_task_plan(g: Grievance, specs: list[dict], *, actor: str = "SYSTEM", base_time=None) -> list[GrievanceTask]:
    """Atomically create linked tasks with prerequisite validation under one grievance."""
    if not specs:
        raise TaskError("Task plan cannot be empty.", status=422)
    existing_codes = set(g.tasks.values_list("code", flat=True))
    _validate_dag(specs)
    for s in specs:
        code = s["code"].strip().upper()
        if code in existing_codes:
            raise TaskError(f"Task {code} already exists on {g.reference_no}.", status=409)

    base = base_time or g.created_at or timezone.now()
    created: dict[str, GrievanceTask] = {}
    with transaction.atomic():
        for s in specs:
            code = s["code"].strip().upper()
            dept = Department.objects.filter(department_id=s["department_id"]).first()
            if not dept:
                raise TaskError(f"Unknown department {s['department_id']} for task {code}.", status=422)
            hours = int(s.get("hours") or 24)
            owner = (s.get("owner_label") or f"{dept.name} - Duty Officer").strip()[:160]
            deps = [d.strip().upper() for d in (s.get("depends_on") or []) if d]
            task = GrievanceTask.objects.create(
                grievance=g,
                code=code,
                title=(s.get("title") or code)[:160],
                department=dept,
                owner_label=owner,
                status="BLOCKED" if deps else "PENDING",
                required=bool(s.get("required", True)),
                deadline_at=_cap_deadline(base, hours, g.due_at),
            )
            created[code] = task
        for s in specs:
            code = s["code"].strip().upper()
            for d in [x.strip().upper() for x in (s.get("depends_on") or []) if x]:
                created[code].prerequisites.add(created[d])
    actions.audit(
        action="task_plan_created", target=g.reference_no, actor="HUMAN_OFFICER" if actor != "SYSTEM" else "SYSTEM",
        actor_name=actor, agent="CoordinatorAgent",
        reasoning=f"Created {len(created)} linked task(s): {', '.join(created.keys())}",
        payload={"tasks": [t.code for t in created.values()]},
    )
    actions.add_event(g, "SYSTEM", "tasks", f"Linked task plan created: {', '.join(created.keys())}")
    return list(created.values())


def create_burst_pipe_plan(g: Grievance, *, actor: str = "SYSTEM") -> list[GrievanceTask]:
    """Standard E3 demo workflow: burst pipe damages road & streetlight.

    * WATER (D002/D022): repair pipe (8 h) — ready immediately
    * LIGHT (D005): inspect streetlight (4 h) — ready in parallel
    * ROAD (D001/D021): repair road (24 h) — blocked until WATER is completed
    """
    water_dept = "D022" if Department.objects.filter(department_id="D022").exists() else "D002"
    road_dept = "D021" if Department.objects.filter(department_id="D021").exists() else "D001"
    specs = [
        {"code": "WATER", "title": "Repair burst water pipe", "department_id": water_dept, "hours": 8, "required": True, "depends_on": []},
        {"code": "LIGHT", "title": "Inspect damaged streetlight", "department_id": "D005", "hours": 4, "required": True, "depends_on": []},
        {"code": "ROAD", "title": "Repair damaged road surface", "department_id": road_dept, "hours": 24, "required": True, "depends_on": ["WATER"]},
    ]
    return create_task_plan(g, specs, actor=actor)


def blocking_prerequisites(task: GrievanceTask) -> list[str]:
    return list(task.prerequisites.exclude(status="COMPLETED").values_list("code", flat=True))


def refresh_readiness(g: Grievance) -> list[str]:
    """Unlock BLOCKED tasks ONCE when all their prerequisites complete (idempotent on replay)."""
    unlocked: list[str] = []
    for t in g.tasks.filter(status="BLOCKED", loop_frozen=False).prefetch_related("prerequisites"):
        if not blocking_prerequisites(t):
            t.status = "PENDING"
            t.save(update_fields=["status"])
            unlocked.append(t.code)
            actions.audit(
                action="task_unlocked", target=g.reference_no, actor="SYSTEM", agent="CoordinatorAgent",
                reasoning=f"Task {t.code} unlocked because all prerequisites are completed.",
                payload={"task_id": t.pk, "code": t.code},
            )
            actions.add_event(g, "SYSTEM", "tasks", f"Task {t.code} ({t.title}) is now ready to start.")
    return unlocked


def start_task(task: GrievanceTask, *, actor: str = "officer") -> GrievanceTask:
    if task.loop_frozen or task.status == "FROZEN":
        raise TaskError(f"Task {task.code} is frozen due to a hand-off loop; senior officer must resume it.", status=409)
    if task.status == "COMPLETED":
        return task
    blockers = blocking_prerequisites(task)
    if blockers:
        raise TaskError(f"Task {task.code} is blocked until prerequisite(s) complete: {', '.join(blockers)}.", status=409)
    task.status = "IN_PROGRESS"
    task.save(update_fields=["status"])
    actions.audit(
        action="task_started", target=task.grievance.reference_no, actor="HUMAN_OFFICER", actor_name=actor,
        reasoning=f"Started task {task.code} ({task.title}).", payload={"task_id": task.pk, "code": task.code},
    )
    return task


def complete_task(task: GrievanceTask, *, actor: str = "officer", note: str = "") -> tuple[GrievanceTask, list[str]]:
    """Complete a task once its prerequisites are done, then unlock ready dependents once."""
    if task.loop_frozen or task.status == "FROZEN":
        raise TaskError(f"Task {task.code} is frozen due to a hand-off loop; senior officer must resume it.", status=409)
    blockers = blocking_prerequisites(task)
    if blockers:
        raise TaskError(f"Task {task.code} cannot complete while blocked by: {', '.join(blockers)}.", status=409)
    if task.status == "COMPLETED":
        return task, refresh_readiness(task.grievance)  # idempotent replay

    now = timezone.now()
    task.status = "COMPLETED"
    task.completed_at = now
    task.last_milestone_at = now
    task.transfer_count_since_milestone = 0
    task.completion_note = (note or "").strip()[:500]
    task.save(update_fields=["status", "completed_at", "last_milestone_at", "transfer_count_since_milestone", "completion_note"])
    actions.audit(
        action="task_completed", target=task.grievance.reference_no, actor="HUMAN_OFFICER", actor_name=actor,
        reasoning=f"Completed task {task.code}: {task.completion_note or 'done'}",
        payload={"task_id": task.pk, "code": task.code},
    )
    actions.add_event(task.grievance, "HUMAN_OFFICER", "tasks", f"Task {task.code} ({task.title}) completed.")
    unlocked = refresh_readiness(task.grievance)
    return task, unlocked


def transfer_task(task: GrievanceTask, to_department: Department, *, actor: str = "officer",
                  reason: str = "", milestone_progress: bool = False) -> dict:
    """Transfer a task between departments and detect A -> B -> A unchanged hand-off loops."""
    if task.loop_frozen or task.status == "FROZEN":
        raise TaskError(
            f"Transfers are frozen for task {task.code} due to a hand-off loop. Responsible senior officer: {task.senior_owner}.",
            status=409,
        )
    if task.status == "COMPLETED":
        raise TaskError(f"Completed task {task.code} cannot be transferred.", status=409)
    from_dept = task.department
    if from_dept.pk == to_department.pk:
        raise TaskError("Choose a different department to transfer this task.", status=422)

    with transaction.atomic():
        if milestone_progress:
            task.last_milestone_at = timezone.now()
            task.transfer_count_since_milestone = 0
            recent_depts: set[str] = set()
        else:
            # Check transfers since the last validated milestone
            qs = task.transfers.filter(blocked=False)
            if task.last_milestone_at:
                qs = qs.filter(created_at__gt=task.last_milestone_at)
            recent_depts = set()
            for tr in qs:
                recent_depts.add(tr.from_department_id)
                recent_depts.add(tr.to_department_id)

        loop_detected = (not milestone_progress) and (to_department.department_id in recent_depts)
        if loop_detected:
            coord = sla.coordination_department() or to_department
            senior = f"Senior Officer — {coord.name}"
            TaskTransfer.objects.create(
                task=task, from_department=from_dept, to_department=to_department,
                actor_name=actor, reason=(reason or "Returned without milestone progress")[:500],
                progressed=False, loop_detected=True, blocked=True,
            )
            task.loop_frozen = True
            task.status = "FROZEN"
            task.senior_owner = senior
            first_alert = task.loop_alerted_at is None
            if first_alert:
                task.loop_alerted_at = timezone.now()
            task.save(update_fields=["loop_frozen", "status", "senior_owner", "loop_alerted_at"])

            msg = (
                f"Hand-off loop detected on task {task.code} ({from_dept.department_id} -> {to_department.department_id} "
                f"without progress). Transfers frozen; {senior} assigned responsibility."
            )
            actions.audit(
                action="task_loop_frozen", target=task.grievance.reference_no, actor="AI_SYSTEM",
                agent="CoordinatorAgent", tool="tasks.transfer", reasoning=msg,
                payload={"task_id": task.pk, "code": task.code, "from": from_dept.department_id, "to": to_department.department_id, "senior_owner": senior},
            )
            actions.add_event(task.grievance, "AI_SYSTEM", "tasks", msg)
            if first_alert:
                actions.create_work_order(task.grievance, "ESCALATION", department=coord, note=f"Hand-off loop on task {task.code}")
            return {
                "loop_detected": True,
                "frozen": True,
                "senior_owner": senior,
                "task_status": task.status,
                "message": msg,
            }

        TaskTransfer.objects.create(
            task=task, from_department=from_dept, to_department=to_department,
            actor_name=actor, reason=(reason or "")[:500], progressed=bool(milestone_progress),
            loop_detected=False, blocked=False,
        )
        task.department = to_department
        task.owner_label = f"{to_department.name} - Duty Officer"
        task.transfer_count_since_milestone = 0 if milestone_progress else task.transfer_count_since_milestone + 1
        task.save(update_fields=["department", "owner_label", "last_milestone_at", "transfer_count_since_milestone"])
        actions.audit(
            action="task_transferred", target=task.grievance.reference_no, actor="HUMAN_OFFICER", actor_name=actor,
            reasoning=f"Transferred task {task.code}: {from_dept.department_id} -> {to_department.department_id}. {reason}".strip(),
            payload={"task_id": task.pk, "code": task.code, "from": from_dept.department_id, "to": to_department.department_id, "progressed": milestone_progress},
        )
        return {
            "loop_detected": False,
            "frozen": False,
            "department_id": to_department.department_id,
            "owner_label": task.owner_label,
            "task_status": task.status,
            "message": f"Task {task.code} transferred to {to_department.name}.",
        }


def resume_task(task: GrievanceTask, *, actor: str, reason: str) -> GrievanceTask:
    """Senior officer resumes a loop-frozen task with a mandatory reason."""
    reason = (reason or "").strip()
    if len(reason) < 5:
        raise TaskError("Provide a reason (at least 5 characters) to resume a frozen task.", status=422)
    task.loop_frozen = False
    task.last_milestone_at = timezone.now()  # senior intervention establishes a new baseline
    task.transfer_count_since_milestone = 0
    blockers = blocking_prerequisites(task)
    task.status = "BLOCKED" if blockers else "PENDING"
    task.save(update_fields=["loop_frozen", "last_milestone_at", "transfer_count_since_milestone", "status"])
    actions.audit(
        action="task_loop_resumed", target=task.grievance.reference_no, actor="HUMAN_OFFICER", actor_name=actor,
        reasoning=f"Senior officer resumed task {task.code}: {reason}",
        payload={"task_id": task.pk, "code": task.code},
    )
    actions.add_event(task.grievance, "HUMAN_OFFICER", "tasks", f"Senior officer resumed task {task.code}: {reason}")
    return task


def can_close_grievance(g: Grievance) -> tuple[bool, list[str]]:
    """Parent grievance MUST stay open until ALL required linked tasks are completed."""
    incomplete = list(g.tasks.filter(required=True).exclude(status="COMPLETED").values_list("code", flat=True))
    return len(incomplete) == 0, incomplete


def serialize_task(t: GrievanceTask) -> dict:
    blockers = blocking_prerequisites(t)
    return {
        "id": t.pk,
        "code": t.code,
        "title": t.title,
        "department_id": t.department_id,
        "department": t.department.name if t.department_id else "",
        "owner_label": t.owner_label,
        "status": t.status,
        "required": t.required,
        "deadline_at": t.deadline_at.isoformat() if t.deadline_at else None,
        "prerequisites": list(t.prerequisites.values_list("code", flat=True)),
        "blocked_by": blockers,
        "ready": (t.status in {"PENDING", "IN_PROGRESS"} and not blockers and not t.loop_frozen),
        "loop_frozen": t.loop_frozen,
        "senior_owner": t.senior_owner,
        "transfer_count_since_milestone": t.transfer_count_since_milestone,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
        "completion_note": t.completion_note,
        "transfers": [
            {
                "id": tr.pk,
                "from_department": tr.from_department_id,
                "to_department": tr.to_department_id,
                "actor": tr.actor_name,
                "reason": tr.reason,
                "progressed": tr.progressed,
                "loop_detected": tr.loop_detected,
                "blocked": tr.blocked,
                "created_at": tr.created_at.isoformat(),
            }
            for tr in t.transfers.all()
        ],
    }
