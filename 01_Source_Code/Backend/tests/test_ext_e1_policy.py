"""Tests for Extension E1: Live policy and schema changes (V1 -> V2 -> V3 -> V4)."""
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents import policy_updates
from core.models import Category, PolicySnapshot
from grievances.models import Grievance, Status, WorkOrder

IST = ZoneInfo("Asia/Kolkata")
OFFICER = {"HTTP_X_OFFICER_KEY": "demo-officer"}


def _pack(ver: str):
    return policy_updates.load_folder_files(policy_updates.safe_pack_folder(ver))


@pytest.mark.django_db
def test_e1_c001_and_c004_progression_v1_to_v4():
    policy_updates.bootstrap_v1()
    filed = datetime(2026, 12, 27, 10, 0, tzinfo=IST)
    c001 = Category.objects.get(category_id="C001")
    c004 = Category.objects.get(category_id="C004")

    g1 = Grievance.objects.create(
        category=c001, department=c001.department, taluka="Nanded", locality="Station Road",
        original_text="Large pothole near Nanded station", description="Large pothole near Nanded station",
        created_at=filed, due_at=filed + timezone.timedelta(days=5), status=Status.UNDER_HUMAN_REVIEW,
        requires_human_review=False,
    )
    g4 = Grievance.objects.create(
        category=c004, department=c004.department, taluka="Nanded", locality="Vazirabad",
        original_text="Irregular water supply in Nanded", description="Irregular water supply in Nanded",
        created_at=filed, due_at=filed + timezone.timedelta(days=5), status=Status.UNDER_HUMAN_REVIEW,
        requires_human_review=False,
    )
    closed = Grievance.objects.create(
        category=c001, department=c001.department, taluka="Nanded", locality="Old Town",
        original_text="Old closed pothole", description="Old closed pothole",
        created_at=filed, due_at=filed + timezone.timedelta(days=5), status=Status.CLOSED,
    )
    orig_ref = g1.reference_no

    # Activate V2
    r2 = policy_updates.activate_bundle("V2", _pack("V2"), actor="admin")
    assert r2["version"] == "V2" and r2["replayed"] is False
    g1.refresh_from_db()
    g4.refresh_from_db()
    closed.refresh_from_db()
    assert g1.reference_no == orig_ref
    assert g1.created_at == filed
    assert g1.department_id == "D021"
    assert timezone.localtime(g1.due_at).date().isoformat() == "2026-12-31"
    assert g1.missing_details == ["landmark"]
    assert g4.department_id == "D022"
    assert timezone.localtime(g4.due_at).date().isoformat() == "2026-12-31"
    assert g4.requires_human_review is True  # local rule require_review=True
    assert closed.policy_version == "V1"  # completed history untouched

    # Replay V2 -> idempotent, no duplicate work orders
    wo_before = WorkOrder.objects.filter(grievance=g1, kind="POLICY_AMEND").count()
    r2_replay = policy_updates.activate_bundle("V2", _pack("V2"), actor="admin")
    assert r2_replay["replayed"] is True
    assert WorkOrder.objects.filter(grievance=g1, kind="POLICY_AMEND").count() == wo_before

    # Activate V3
    policy_updates.activate_bundle("V3", _pack("V3"), actor="admin")
    g1.refresh_from_db()
    g4.refresh_from_db()
    assert g1.department_id == "D021"
    assert timezone.localtime(g1.due_at).date().isoformat() == "2026-12-29"
    assert set(g1.missing_details) == {"landmark", "access_blocked"}
    assert g1.evidence_mode == "before_after"
    assert g4.department_id == "D002"
    assert timezone.localtime(g4.due_at).date().isoformat() == "2027-01-01"

    # Activate V4
    policy_updates.activate_bundle("V4", _pack("V4"), actor="admin")
    g1.refresh_from_db()
    g4.refresh_from_db()
    assert g1.department_id == "D021"
    assert timezone.localtime(g1.due_at).date().isoformat() == "2026-12-30"
    assert set(g1.missing_details) == {"landmark", "access_blocked", "days_seen"}
    assert (g1.escalation_supervisor_hours, g1.escalation_senior_hours) == (12, 6)
    assert g4.department_id == "D002"
    assert timezone.localtime(g4.due_at).date().isoformat() == "2026-12-29"
    assert g1.policy_decisions.count() == 3  # V2, V3, V4 appended

    # Read-only policy_cases.csv harness check (must NOT import into Grievance or HistoricalCase)
    g_count = Grievance.objects.count()
    ev = policy_updates.evaluate_policy_cases_csv("V4", limit=50)
    assert ev["evaluated"] == 50
    assert Grievance.objects.count() == g_count


@pytest.mark.django_db
@pytest.mark.parametrize("bad_file,expected_text", [
    ("duplicate_id.csv", "C001"),
    ("unknown_department.csv", "D999"),
    ("unknown_field.csv", "floor_number"),
    ("unsafe_closure.csv", "C017"),
])
def test_e1_invalid_v3_rejected_and_v2_stays_active(bad_file, expected_text):
    policy_updates.bootstrap_v1()
    policy_updates.activate_bundle("V2", _pack("V2"), actor="admin")

    bad_bundle = _pack("V3")
    bad_bundle["grievance_category_master.csv"] = (policy_updates.POLICY_PACK_DIR / "invalid_V3" / bad_file).read_bytes()

    with pytest.raises(policy_updates.PolicyUpdateError) as exc:
        policy_updates.activate_bundle("V3", bad_bundle, actor="admin")

    assert expected_text in exc.value.message or any(expected_text in e["cause"] for e in exc.value.errors)
    assert PolicySnapshot.objects.get(is_active=True).version == "V2"


@pytest.mark.django_db
def test_e1_cannot_skip_versions():
    policy_updates.bootstrap_v1()
    with pytest.raises(policy_updates.PolicyUpdateError) as exc:
        policy_updates.activate_bundle("V3", _pack("V3"), actor="admin")
    assert exc.value.status == 409
    assert PolicySnapshot.objects.get(is_active=True).version == "V1"


@pytest.mark.django_db
def test_e1_field_validation_boundaries_and_citizen_answers_api(settings):
    settings.NIVARAN = {**settings.NIVARAN, "ALLOW_ANONYMOUS_COMPLAINTS": True}
    policy_updates.bootstrap_v1()
    policy_updates.activate_bundle("V2", _pack("V2"), actor="admin")
    v2 = policy_updates.active_snapshot()

    # affected_sites 150 valid in V2 (1..500), invalid in V4 (1..100)
    f_v2 = v2.fields.get(field_id="affected_sites")
    assert policy_updates.validate_answer_value(f_v2, 150)[0] is True
    assert policy_updates.validate_answer_value(f_v2, True)[0] is False  # bool rejected as int
    assert policy_updates.validate_answer_value(f_v2, 150.5)[0] is False  # float rejected
    f_rec = v2.fields.get(field_id="recurring")
    assert policy_updates.validate_answer_value(f_rec, False)[0] is True
    assert policy_updates.validate_answer_value(f_rec, "false")[0] is False  # string rejected as bool

    policy_updates.activate_bundle("V3", _pack("V3"), actor="admin")
    policy_updates.activate_bundle("V4", _pack("V4"), actor="admin")
    v4 = policy_updates.active_snapshot()
    f_v4 = v4.fields.get(field_id="affected_sites")
    assert policy_updates.validate_answer_value(f_v4, 150)[0] is False
    assert policy_updates.validate_answer_value(f_v4, 100)[0] is True
    assert policy_updates.validate_answer_value(v4.fields.get(field_id="days_seen"), 365)[0] is True
    assert policy_updates.validate_answer_value(v4.fields.get(field_id="days_seen"), 0)[0] is False

    # Citizen answers API preserves valid answers and asks only for gaps/invalid
    c001 = Category.objects.get(category_id="C001")
    g = Grievance.objects.create(
        category=c001, department=c001.department, taluka="Nanded", locality="Market Road",
        original_text="Pothole", description="Pothole", policy_version="V4",
        missing_details=["landmark", "access_blocked", "days_seen"],
    )
    client = APIClient()
    res = client.post(f"/api/track/{g.reference_no}/answers/", {"answers": {"landmark": "Bus Stand", "days_seen": 999}}, format="json")
    assert res.status_code == 422
    g.refresh_from_db()
    assert g.answers == {"landmark": "Bus Stand"}  # valid kept
    assert "days_seen" in g.invalid_fields

    res2 = client.post(f"/api/track/{g.reference_no}/answers/", {"answers": {"access_blocked": False, "days_seen": 5}}, format="json")
    assert res2.status_code == 200
    g.refresh_from_db()
    assert g.missing_details == []
    assert g.invalid_fields == {}
    assert g.answers == {"landmark": "Bus Stand", "access_blocked": False, "days_seen": 5}
