import pytest
from django.core.management.base import CommandError
from django.core.management import call_command
from django.test import Client

from accounts.showcase import CITIZENS, OFFICERS, ROSTER
from accounts.management.commands.seed_showcase import seed
from accounts.models import Role
from grievances.models import Grievance, Status

pytestmark = pytest.mark.django_db


def test_portal(settings, client):
    settings.DEMO_PORTAL = True
    html = client.get("/").content.decode()
    assert 'class="topbar' in html and "Sign in to report" in html
    assert html.index('class="hero"') < html.index('class="steps"') < html.index('id="officers"') < html.index('id="citizens"')
    assert 'class="dp-hero"' not in html
    assert html.count('action="/demo/enter/') == len(ROSTER) == 26
    assert all(p.name in html for p in ROSTER.values())
    assert len(CITIZENS) == 5 and len(OFFICERS) == 21
    assert Role.ADMIN not in {p.role for p in ROSTER.values()}
    assert client.post("/demo/officer/D001/").status_code == 404
    assert b"Sign in to report" in client.get("/?standard=1").content


def test_production_seed_refused():
    with pytest.raises(CommandError):
        call_command("seed_showcase")


def test_idempotent_seed_and_ownership(api):
    seed()
    seed()
    assert Grievance.objects.count() == 25
    assert Grievance.objects.values("assigned_to").distinct().order_by().count() == 20
    for citizen in CITIZENS:
        cases = Grievance.objects.filter(citizen__username=citizen.email)
        assert set(cases.values_list("status", flat=True)) == set(Status.values)
        for case in cases:
            assert case.department_id == case.assigned_to.profile.department_id
            assert case.events.count() >= 2
            assert not case.assigned_to.has_usable_password()
            assert not case.citizen.has_usable_password()
    sample = Grievance.objects.first()
    api.force_login(sample.citizen)
    assert api.get("/api/grievances/").status_code == 403
    api.force_login(sample.assigned_to)
    assert api.get("/api/grievances/?mine=1").json()["count"] >= 1
    assert api.get("/officer/ai-activity/").status_code == 403


def test_no_fallback_to_main_db(settings, monkeypatch):
    settings.DEMO_PORTAL = True
    def refuse(_):
        raise ValueError
    monkeypatch.setattr("accounts.showcase_session.isolated_connection", refuse)
    assert Client().post("/demo/enter/d001/").status_code == 503
