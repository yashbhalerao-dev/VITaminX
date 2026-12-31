"""Tests for Extension E5: Silent citizens, saved drafts, and poor-connectivity idempotent retries."""
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from agents import continuity, policy_updates
from core.models import Category
from grievances.models import Grievance, Status


@pytest.mark.django_db
def test_e5_draft_save_resume_and_idempotent_retry(settings):
    settings.NIVARAN = {**settings.NIVARAN, "ALLOW_ANONYMOUS_COMPLAINTS": True}
    client = APIClient()

    # Save unfinished draft and resume it
    d_res = client.post("/api/drafts/", {"language": "en", "payload": {"text": "Broken water pipe near market"}}, format="json")
    assert d_res.status_code == 201
    draft_id = d_res.data["draft_id"]

    l_res = client.get("/api/drafts/")
    assert l_res.status_code == 200
    assert any(d["draft_id"] == draft_id for d in l_res.data["drafts"])

    # Submit with Idempotency-Key
    body = {"text": "Broken water pipe near Nanded market", "taluka": "Nanded", "confirmed": True}
    headers = {"HTTP_IDEMPOTENCY_KEY": "retry-key-001"}
    r1 = client.post("/api/grievances/submit/", body, format="json", **headers)
    assert r1.status_code == 201
    ref1 = r1.data["tracking"]["reference_no"]
    count1 = Grievance.objects.count()

    # Simulate policy change between disconnect and retry!
    policy_updates.bootstrap_v1()
    policy_updates.activate_bundle("V2", policy_updates.load_folder_files(policy_updates.safe_pack_folder("V2")), actor="admin")

    # Retry identical payload -> returns SAME reference number and creates NO second grievance!
    r2 = client.post("/api/grievances/submit/", body, format="json", **headers)
    assert r2.status_code == 200
    assert r2.data["replayed"] is True
    assert r2.data["tracking"]["reference_no"] == ref1
    assert Grievance.objects.count() == count1

    # Reusing key with a DIFFERENT payload -> 409 Conflict
    r_bad = client.post("/api/grievances/submit/", {**body, "text": "Completely different issue in Hadgaon"}, format="json", **headers)
    assert r_bad.status_code == 409

    # Delete draft
    del_res = client.delete(f"/api/drafts/{draft_id}/")
    assert del_res.status_code == 200


@pytest.mark.django_db
def test_e5_silent_citizen_reminder_and_urgent_flag_never_closes():
    cat = Category.objects.get(category_id="C003")
    t0 = timezone.now() - timedelta(hours=30)
    g = Grievance.objects.create(
        category=cat, department=cat.department, taluka="Nanded", locality="Market Road",
        original_text="Urgent water leak", description="Urgent water leak",
        priority="HIGH", urgency="HIGH", status=Status.RESOLVED_PENDING,
        resolved_at=t0, awaiting_citizen_since=t0,
    )

    res1 = continuity.check_silent_citizens(now=timezone.now(), reminder_after_hours=24)
    assert res1["reminders_sent"] == 1
    assert res1["urgent_flagged"] == 1

    g.refresh_from_db()
    assert g.reminder_count == 1
    assert g.silent_flagged is True
    assert g.status == Status.RESOLVED_PENDING  # silence NEVER closes the case!

    # Calling again immediately does NOT spam a second reminder
    res2 = continuity.check_silent_citizens(now=timezone.now(), reminder_after_hours=24)
    assert res2["reminders_sent"] == 0
    g.refresh_from_db()
    assert g.reminder_count == 1
