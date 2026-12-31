"""Tests for Extension E3: Department dependencies and hand-off loop detection."""
import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents import actions, tasks
from core.models import Category, Department
from grievances.models import Grievance, PolicyViolation, Status

OFFICER = {"HTTP_X_OFFICER_KEY": "demo-officer"}


def _make_grievance():
    cat = Category.objects.get(category_id="C003")
    return Grievance.objects.create(
        category=cat, department=cat.department, taluka="Nanded", locality="Market Road",
        original_text="Burst pipe damaged road and streetlight",
        description="Burst pipe damaged road and streetlight",
        due_at=timezone.now() + timezone.timedelta(days=3),
        status=Status.ROUTED,
    )


@pytest.mark.django_db
def test_e3_burst_pipe_dependencies_unlock_once_and_block_early_close():
    g = _make_grievance()
    created = tasks.create_burst_pipe_plan(g, actor="supervisor")
    by_code = {t.code: t for t in created}

    assert by_code["WATER"].status == "PENDING"
    assert by_code["LIGHT"].status == "PENDING"
    assert by_code["ROAD"].status == "BLOCKED"

    # Road cannot start or complete while Water is incomplete
    with pytest.raises(tasks.TaskError):
        tasks.start_task(by_code["ROAD"], actor="road_officer")
    with pytest.raises(tasks.TaskError):
        tasks.complete_task(by_code["ROAD"], actor="road_officer")

    # Electricity finishes in parallel -> Road stays BLOCKED
    tasks.complete_task(by_code["LIGHT"], actor="elec_officer", note="Light safe")
    by_code["ROAD"].refresh_from_db()
    assert by_code["ROAD"].status == "BLOCKED"

    # Parent cannot close while required tasks remain open
    with pytest.raises(PolicyViolation):
        actions.set_status(g, Status.CLOSED, actor="HUMAN_OFFICER", message="Premature close")

    # Water finishes -> Road unlocks ONCE (replay produces no second unlock)
    _, unlocked1 = tasks.complete_task(by_code["WATER"], actor="water_officer", note="Pipe repaired")
    assert unlocked1 == ["ROAD"]
    _, unlocked2 = tasks.complete_task(by_code["WATER"], actor="water_officer", note="Replay")
    assert unlocked2 == []
    by_code["ROAD"].refresh_from_db()
    assert by_code["ROAD"].status == "PENDING"

    # Road finishes -> parent can now close cleanly
    tasks.complete_task(by_code["ROAD"], actor="road_officer", note="Road resurfaced")
    assert tasks.can_close_grievance(g)[0] is True
    actions.set_status(g, Status.CLOSED, actor="HUMAN_OFFICER", message="All required tasks complete")
    assert g.status == Status.CLOSED


@pytest.mark.django_db
def test_e3_rejects_cycles_and_self_dependency():
    g = _make_grievance()
    with pytest.raises(tasks.TaskError, match="itself"):
        tasks.create_task_plan(g, [{"code": "A", "title": "A", "department_id": "D001", "depends_on": ["A"]}])
    with pytest.raises(tasks.TaskError, match="cycle"):
        tasks.create_task_plan(g, [
            {"code": "A", "title": "A", "department_id": "D001", "depends_on": ["B"]},
            {"code": "B", "title": "B", "department_id": "D002", "depends_on": ["A"]},
        ])


@pytest.mark.django_db
def test_e3_handoff_loop_a_b_a_freezes_and_assigns_senior_owner():
    g = _make_grievance()
    client = APIClient()
    res = client.post(f"/api/grievances/{g.reference_no}/tasks/", {"preset": "burst_pipe"}, format="json", **OFFICER)
    assert res.status_code == 201
    road_id = next(t["id"] for t in res.data["tasks"] if t["code"] == "ROAD")

    dept_b = Department.objects.get(department_id="D002")
    dept_a = Department.objects.get(department_id="D001")

    # A -> B (allowed)
    r1 = client.post(f"/api/tasks/{road_id}/transfer/", {"department_id": dept_b.department_id, "reason": "Wrong dept?"}, format="json", **OFFICER)
    assert r1.status_code == 200 and r1.data["loop_detected"] is False

    # B -> A unchanged (loop detected -> FREEZE + senior owner!)
    r2 = client.post(f"/api/tasks/{road_id}/transfer/", {"department_id": dept_a.department_id, "reason": "Send back"}, format="json", **OFFICER)
    assert r2.status_code == 409
    assert r2.data["loop_detected"] is True
    assert r2.data["frozen"] is True
    assert "Senior Officer" in r2.data["senior_owner"]

    # Transfer history kept
    t_list = client.get(f"/api/grievances/{g.reference_no}/tasks/", **OFFICER)
    road = next(t for t in t_list.data["tasks"] if t["code"] == "ROAD")
    assert len(road["transfers"]) == 2
    assert road["transfers"][1]["loop_detected"] is True

    # Resume requires mandatory reason
    r_bad = client.post(f"/api/tasks/{road_id}/resume/", {"reason": "ok"}, format="json", **OFFICER)
    assert r_bad.status_code == 422
    r_ok = client.post(f"/api/tasks/{road_id}/resume/", {"reason": "Senior officer assigned joint team inspection"}, format="json", **OFFICER)
    assert r_ok.status_code == 200
    assert r_ok.data["loop_frozen"] is False
