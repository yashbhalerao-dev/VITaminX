"""C1 locality and emergency notice, C2 category correction, C4 matching rules."""
import pytest

from agents import chat
from core.models import Category
from grievances.models import Grievance
from tests.conftest import ROUTINE

pytestmark = pytest.mark.django_db

NO_LOCALITY = "The street light is not working for a week in Bhokar taluka"


def test_immediate_danger_shows_emergency_numbers_before_confirmation():
    s = chat.new_session("en")
    r = chat.handle_message(s, "A live electric wire has fallen near the school gate in Bhokar", "en")
    assert any("112" in m for m in r["messages"])
    assert Grievance.objects.count() == 0


def test_routine_complaint_shows_no_emergency_notice():
    r = chat.handle_message(chat.new_session("en"), ROUTINE, "en")
    assert not any("112" in m for m in r["messages"])


def test_missing_locality_is_asked_for_and_the_short_reply_fills_it():
    s = chat.new_session("en")
    chat.handle_message(s, NO_LOCALITY, "en")
    s.draft = {**s.draft, "locality": None, "asked_locality": True}
    r = chat.handle_message(s, "Gandhi chowk", "en")
    assert r["draft"]["locality"] == "Gandhi chowk"


def test_correcting_a_sensitive_category_does_not_lift_protection():
    s = chat.new_session("en")
    chat.handle_message(s, ROUTINE, "en")
    sensitive = Category.objects.filter(sensitive=True).first()
    routine = Category.objects.filter(sensitive=False).first()
    s.draft = {**s.draft, "category_id": sensitive.category_id, "sensitive_indicators": []}
    r = chat.confirm(s, {"category_id": routine.category_id}, {})
    g = Grievance.objects.get(reference_no=r["tracking"]["reference_no"])
    assert g.sensitive and g.requires_human_review and not g.auto_resolved


def test_matching_compares_with_the_first_report_of_an_incident():
    refs = []
    for _ in range(2):
        s = chat.new_session("en")
        chat.handle_message(s, ROUTINE, "en")
        refs.append(chat.confirm(s, {}, {})["tracking"]["reference_no"])
    first, second = (Grievance.objects.get(reference_no=r) for r in refs)
    assert second.group_id and second.group_id == first.group_id
    first.embedding = [-x for x in first.embedding]  # the anchor no longer resembles a new report
    first.save(update_fields=["embedding"])
    s = chat.new_session("en")
    chat.handle_message(s, ROUTINE, "en")
    third = chat.confirm(s, {}, {})["tracking"]["reference_no"]
    assert Grievance.objects.get(reference_no=third).group_id is None
