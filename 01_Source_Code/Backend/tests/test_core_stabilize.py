"""C1: one draft files one grievance, and only a place name fills the locality."""
import pytest

from agents import chat, orchestrator
from grievances.models import ChatSession, Grievance
from tests.conftest import ROUTINE

pytestmark = pytest.mark.django_db

NO_LOCALITY = "The street light is not working for a week in Bhokar taluka"


def drafted(text=ROUTINE):
    s = chat.new_session("en")
    chat.handle_message(s, text, "en")
    return s


def filed():
    ref = chat.confirm(drafted(), {}, {})["tracking"]["reference_no"]
    return Grievance.objects.get(reference_no=ref)


def test_two_confirms_of_one_draft_file_one_grievance():
    s = drafted()
    a, b = ChatSession.objects.get(pk=s.pk), ChatSession.objects.get(pk=s.pk)
    first = chat.confirm(a, {}, {})
    second = chat.confirm(b, {}, {})
    assert Grievance.objects.count() == 1
    assert second["tracking"]["reference_no"] == first["tracking"]["reference_no"]


def test_a_confirm_that_arrives_while_filing_is_refused():
    s = drafted()
    ChatSession.objects.filter(pk=s.pk).update(state="filing")
    with pytest.raises(ValueError, match="already being filed"):
        chat.confirm(s, {}, {})
    assert Grievance.objects.count() == 0


def test_a_failed_filing_can_be_tried_again(monkeypatch):
    s = drafted()
    real = orchestrator.create_grievance

    def boom(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(orchestrator, "create_grievance", boom)
    with pytest.raises(RuntimeError):
        chat.confirm(s, {}, {})
    monkeypatch.setattr(orchestrator, "create_grievance", real)
    assert chat.confirm(s, {}, {})["state"] == "submitted"
    assert Grievance.objects.count() == 1


@pytest.mark.parametrize("reply", ["cancel", "I don't know", "not sure", "no water since Monday", "नाही माहीत", "पता नहीं"])
def test_a_reply_that_is_not_a_place_never_becomes_the_locality(reply):
    s = drafted(NO_LOCALITY)
    assert s.draft["asked_locality"] and not s.draft.get("locality")
    r = chat.handle_message(s, reply, "en")
    assert (r.get("draft") or {}).get("locality") != reply
    assert Grievance.objects.count() == 0


@pytest.mark.parametrize("place", ["ward no 5", "near bus stop"])
def test_a_place_name_reply_still_fills_the_locality(place):
    r = chat.handle_message(drafted(NO_LOCALITY), place, "en")
    assert r["draft"]["locality"] == place
