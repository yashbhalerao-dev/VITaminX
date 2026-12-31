"""C1 danger alerts, C3-C5 case signals and C4 separating a wrongly grouped report."""
import pytest

from agents import chat
from grievances.models import AuditLog, IncidentGroup
from tests.conftest import ROUTINE, make_grievance

pytestmark = pytest.mark.django_db

DANGER = "A live electric wire has fallen near the school gate in Bhokar"


def test_a_danger_message_reaches_a_person_before_anything_is_filed(officer):
    s = chat.new_session("en")
    chat.handle_message(s, DANGER, "en")
    [alert] = officer.get("/api/safety/alerts/").json()["alerts"]
    assert alert["reference_no"] is None and alert["taluka"] == "Bhokar" and "wire" in alert["said"]
    assert officer.post("/api/safety/alerts/", {"session_id": alert["session_id"]}, format="json").status_code == 200
    assert officer.get("/api/safety/alerts/").json()["alerts"] == []
    chat.handle_message(s, DANGER, "en")  # said again after the acknowledgement: open again
    assert len(officer.get("/api/safety/alerts/").json()["alerts"]) == 1


def test_alerts_are_not_public_and_unknown_ones_are_refused(api, officer):
    assert officer.post("/api/safety/alerts/", {"session_id": "nope"}, format="json").status_code == 404
    api.credentials()
    assert api.get("/api/safety/alerts/").status_code in (401, 403)


def test_case_signals_show_the_forecast_and_the_unconfirmed_place(officer):
    make_grievance(ROUTINE, session_id="a")
    b = make_grievance(ROUTINE, session_id="b")
    b.likely_to_recur, b.recurrence_history_months = True, 3
    b.retrieved_cases = [{"case_id": "x", "similarity": 0.1}]
    b.save()
    s = officer.get(f"/api/grievances/{b.reference_no}/signals/").json()
    assert s["likely_to_recur"] and s["recurrence_history_months"] == 3
    assert s["weak_cases"] == ["x"] and s["no_strong_precedent"]
    assert s["incident"] and s["place_confirmed"] is False


def test_an_officer_can_separate_a_wrongly_grouped_report(officer):
    a, b = make_grievance(ROUTINE, session_id="a"), make_grievance(ROUTINE, session_id="b")
    url = f"/api/grievances/{b.reference_no}/unlink/"
    assert officer.post(url, {}, format="json").status_code == 400
    orders = b.work_orders.count()
    assert officer.post(url, {"reason": "A different road"}, format="json").status_code == 200
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.group_id is None and b.group_id is None and not IncidentGroup.objects.exists()
    assert b.work_orders.count() == orders + 1
    assert AuditLog.objects.filter(action="incident_unlink", actor="HUMAN_OFFICER", target=b.reference_no).exists()
    assert officer.post(url, {"reason": "again"}, format="json").status_code == 400
