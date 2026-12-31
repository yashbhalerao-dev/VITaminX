"""Tests for the Administrator Sign-in and E1–E7 Demo Check Dashboard."""
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from accounts.models import Profile, Role

User = get_user_model()


def _admin_client():
    admin = User.objects.create_user(username="admin_test", email="admin_test@nivaran.demo", password="strong-test-password-99", is_staff=True, is_superuser=True)
    Profile.objects.update_or_create(user=admin, defaults={"role": Role.ADMIN, "language": "en"})
    client = APIClient()
    client.force_authenticate(user=admin)
    return client, admin


@pytest.mark.django_db
def test_admin_login_page_and_dashboard_access_control():
    # Login page shows "Sign in as Administrator" option
    anon = APIClient()
    r_login = anon.get("/accounts/login/")
    assert r_login.status_code == 200
    assert b"Sign in as Administrator" in r_login.content
    assert b"/accounts/admin-login/" in r_login.content

    # Dedicated admin login page renders with text username field (not email-only)
    r_adm_page = anon.get("/accounts/admin-login/")
    assert r_adm_page.status_code == 200
    assert b'type="text"' in r_adm_page.content

    # Citizen cannot open admin dashboard or call admin-demo endpoints
    cit = User.objects.create_user(username="cit_adm_test", email="cit@nivaran.demo", password="strong-test-password-99")
    Profile.objects.update_or_create(user=cit, defaults={"role": Role.CITIZEN})
    cit_c = APIClient()
    cit_c.force_login(cit)
    assert cit_c.get("/officer/admin-dashboard/").status_code == 403
    assert cit_c.post("/api/admin-demo/e1/", {}, format="json").status_code == 403

    supervisor = User.objects.create_user(username="supervisor_demo", email="supervisor@nivaran.demo", password="strong-test-password-99", is_staff=True)
    Profile.objects.update_or_create(user=supervisor, defaults={"role": Role.SUPERVISOR})
    supervisor_client = APIClient()
    supervisor_client.force_login(supervisor)
    assert supervisor_client.get("/officer/admin-dashboard/").status_code == 403
    assert supervisor_client.post("/api/admin-demo/e1/", {}, format="json").status_code == 403

    # Admin signing in through /accounts/admin-login/ lands on /officer/admin-dashboard/
    admin = User.objects.create_user(username="admin_door", email="door@nivaran.demo", password="strong-test-password-99", is_staff=True, is_superuser=True)
    Profile.objects.update_or_create(user=admin, defaults={"role": Role.ADMIN})
    r_post = anon.post("/accounts/admin-login/", {"email": "admin_door", "password": "strong-test-password-99"})
    assert r_post.status_code == 302
    assert "/officer/admin-dashboard/" in r_post["Location"]
    assert anon.get("/officer/admin-dashboard/").status_code == 200


@pytest.mark.django_db
def test_all_seven_admin_demo_checks_pass():
    client, _ = _admin_client()

    r1 = client.post("/api/admin-demo/e1/", {"reset": True}, format="json")
    assert r1.status_code == 200 and r1.data["passed"] is True
    assert r1.data["after"]["department_id"] == "D021"
    assert r1.data["after"]["due_on"] == "2026-12-31"
    assert "landmark" in r1.data["after"]["missing_fields"]

    r2 = client.post("/api/admin-demo/e2/", {}, format="json")
    assert r2.status_code == 200 and r2.data["passed"] is True
    assert r2.data["permissions_unchanged"] is True

    r3 = client.post("/api/admin-demo/e3/", {}, format="json")
    assert r3.status_code == 200 and r3.data["passed"] is True
    assert r3.data["transfer_2"]["loop_detected"] is True
    assert "Senior Officer" in r3.data["senior_owner"]

    r4 = client.post("/api/admin-demo/e4/", {}, format="json")
    assert r4.status_code == 200 and r4.data["passed"] is True
    assert r4.data["suspicious"]["needs_human_review"] is True
    assert r4.data["self_approval_blocked"] is True
    assert r4.data["images"]["before"].startswith("data:image/jpeg;base64,")

    r5 = client.post("/api/admin-demo/e5/", {}, format="json")
    assert r5.status_code == 200 and r5.data["passed"] is True
    assert r5.data["retry_demo"]["same_reference_on_retry"] is True
    assert r5.data["silence_demo"]["closed_by_silence"] is False

    r6 = client.post("/api/admin-demo/e6/", {}, format="json")
    assert r6.status_code == 200 and r6.data["passed"] is True
    assert r6.data["burst_only"]["is_recurring"] is False
    assert r6.data["with_prior_repair"]["is_recurring"] is True

    r7 = client.post("/api/admin-demo/e7/", {}, format="json")
    assert r7.status_code == 200 and r7.data["passed"] is True
    assert r7.data["final_level"] == 3
    assert len(r7.data["timeline"]) == 3
