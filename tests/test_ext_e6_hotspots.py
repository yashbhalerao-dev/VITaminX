"""Tests for Extension E6: Recurring hotspots and possible root causes."""
import pytest
from rest_framework.test import APIClient

from agents import hotspots
from core.models import Category
from grievances.models import InspectionProposal

OFFICER = {"HTTP_X_OFFICER_KEY": "demo-officer"}


def test_e6_burst_vs_recurring_with_and_without_repair():
    comp = hotspots.demo_compare()

    # L101-L103: 3 reports of ONE leak -> 1 incident, NOT recurring
    burst = comp["burst_only"]
    assert burst["report_count"] == 3
    assert burst["distinct_incidents"] == 1
    assert burst["is_recurring"] is False
    assert burst["confidence"] == "NONE"

    # Adding L041 (filed Sep 7, repaired Sep 9) -> 2 separate incidents >30 days apart -> HIGH confidence
    rec = comp["with_prior_repair"]
    assert rec["distinct_incidents"] == 2
    assert rec["is_recurring"] is True
    assert rec["has_intervening_repair"] is True
    assert rec["confidence"] == "HIGH"
    cited_ids = {c["case_id"] for c in rec["case_ids"]}
    assert {"L041", "L101", "L102", "L103"} <= cited_ids
    assert len(rec["alternative_causes"]) >= 2
    assert "estimate" in rec["hypothesis"].lower() or "estimate" in rec["uncertainty_note"].lower()

    # Removing the repair record diminishes confidence!
    no_rep = comp["without_repair_record"]
    assert no_rep["is_recurring"] is True
    assert no_rep["has_intervening_repair"] is False
    assert no_rep["confidence"] == "LOW"


@pytest.mark.django_db
def test_e6_proposal_review_api():
    cat = Category.objects.get(category_id="C003")
    prop = InspectionProposal.objects.create(
        cluster_key="C003:Nanded:market road",
        category=cat,
        taluka="Nanded",
        locality="Market Road",
        incident_count=2,
        confidence="HIGH",
        hypothesis="Estimate only: repeated valve leaks.",
    )
    client = APIClient()
    c_res = client.post("/api/hotspots/compare/", {}, format="json", **OFFICER)
    assert c_res.status_code == 200
    assert c_res.data["with_prior_repair"]["is_recurring"] is True

    bad = client.post(f"/api/hotspots/proposals/{prop.pk}/review/", {"decision": "ACCEPTED", "reason": "ok"}, format="json", **OFFICER)
    assert bad.status_code == 422

    ok = client.post(
        f"/api/hotspots/proposals/{prop.pk}/review/",
        {"decision": "ACCEPTED", "reason": "Scheduled pressure test and valve inspection"},
        format="json", **OFFICER,
    )
    assert ok.status_code == 200
    assert ok.data["status"] == "ACCEPTED"
