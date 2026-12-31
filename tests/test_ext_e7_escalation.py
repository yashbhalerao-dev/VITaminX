"""Tests for Extension E7: Reopening and escalating missed deadlines with a simulated clock."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from rest_framework.test import APIClient

from agents import chat, escalation, policy_updates
from core.models import Category
from grievances.models import Grievance, Status

IST = ZoneInfo("Asia/Kolkata")
OFFICER = {"HTTP_X_OFFICER_KEY": "demo-officer"}


@pytest.mark.django_db
def test_e7_v4_c001_dispute_then_missed_deadlines_to_human_intervention():
    policy_updates.bootstrap_v1()
    policy_updates.activate_bundle("V2", policy_updates.load_folder_files(policy_updates.safe_pack_folder("V2")), actor="admin")
    policy_updates.activate_bundle("V3", policy_updates.load_folder_files(policy_updates.safe_pack_folder("V3")), actor="admin")
    policy_updates.activate_bundle("V4", policy_updates.load_folder_files(policy_updates.safe_pack_folder("V4")), actor="admin")

    filed = datetime(2026, 12, 27, 9, 0, tzinfo=IST)
    c001 = Category.objects.get(category_id="C001")
    g = Grievance.objects.create(
        category=c001, department=c001.department, taluka="Nanded", locality="Station Road",
        original_text="Pothole near station", description="Pothole near station",
        created_at=filed, due_at=filed + timedelta(days=3),
        policy_version="V4", escalation_supervisor_hours=12, escalation_senior_hours=6,
        status=Status.RESOLVED_PENDING,
    )
    orig_ref = g.reference_no

    # Dispute at 09:00 IST on 29 Dec -> L0 Duty Officer -> L1 Supervisor (due 21:00 IST)
    t_dispute = datetime(2026, 12, 29, 9, 0, tzinfo=IST)
    chat.citizen_dispute_resolution(g, reason="Pothole not filled properly", occurred_at=t_dispute, trigger_id="disp-1")
    g.refresh_from_db()
    assert g.reference_no == orig_ref
    assert g.created_at == filed  # original age preserved
    assert g.status == Status.UNDER_HUMAN_REVIEW
    assert g.escalation_level == 1
    assert g.escalation_due_at == datetime(2026, 12, 29, 21, 0, tzinfo=IST)

    # Replaying exact same dispute trigger does NOT advance a second level
    ev_replay, created = escalation.escalate_on_dispute(g, reason="Replay", occurred_at=t_dispute, trigger_id="disp-1")
    assert created is False
    g.refresh_from_db()
    assert g.escalation_level == 1

    # Advance clock to 21:00 IST -> Supervisor missed deadline -> L2 Senior Officer (due 03:00 IST 30 Dec)
    t_sup_miss = datetime(2026, 12, 29, 21, 0, tzinfo=IST)
    r1 = escalation.check_missed_deadlines(now=t_sup_miss, reference_no=orig_ref)
    assert r1["escalated_count"] == 1
    g.refresh_from_db()
    assert g.escalation_level == 2
    assert g.escalation_due_at == datetime(2026, 12, 30, 3, 0, tzinfo=IST)

    # Replaying tick at 21:05 IST is a no-op (trigger already processed once)
    r1_replay = escalation.check_missed_deadlines(now=t_sup_miss + timedelta(minutes=5), reference_no=orig_ref)
    assert r1_replay["escalated_count"] == 0

    # Advance clock to 03:00 IST on 30 Dec -> Senior Officer missed deadline -> L3 Human Intervention
    t_sen_miss = datetime(2026, 12, 30, 3, 0, tzinfo=IST)
    r2 = escalation.check_missed_deadlines(now=t_sen_miss, reference_no=orig_ref)
    assert r2["escalated_count"] == 1
    assert r2["interventions"] == 1
    g.refresh_from_db()
    assert g.escalation_level == 3
    assert g.needs_human_intervention is True
    assert g.status != Status.CLOSED

    # Complete timeline under ONE ID via API
    client = APIClient()
    esc_res = client.get(f"/api/grievances/{orig_ref}/escalations/", **OFFICER)
    assert esc_res.status_code == 200
    assert esc_res.data["reference_no"] == orig_ref
    assert len(esc_res.data["escalations"]) == 3
    assert [e["to_level"] for e in esc_res.data["escalations"]] == [1, 2, 3]
