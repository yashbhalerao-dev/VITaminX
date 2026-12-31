"""Regression tests for gaps found in the core-capability audit (C1-C3)."""
import pytest
import requests

from agents import chat, retrieval
from grievances.models import Grievance
from tests.conftest import ROUTINE

pytestmark = pytest.mark.django_db


def drafted(text=ROUTINE):
    s = chat.new_session("en")
    r = chat.handle_message(s, text, "en")
    assert r["state"] == "awaiting_confirm", r
    return s


def test_typing_yes_does_not_file_a_complaint_without_its_owner():
    """A typed or spoken "yes" carries no account or consent, so only the Confirm button may file."""
    s = drafted()
    r = chat.handle_message(s, "yes", "en")
    assert Grievance.objects.count() == 0
    assert r["state"] == "awaiting_confirm" and r["draft"]


@pytest.mark.parametrize("extra", [
    "Some men keep following girls here and passing comments",
    "The contractor threatened to kill me if I complain",
    "A live electric wire is also lying open there",
])
def test_danger_added_while_editing_the_draft_tightens_the_gate(extra):
    s = drafted()
    r = chat.confirm(s, {"description": f"{ROUTINE}. {extra}"}, {})
    g = Grievance.objects.get(reference_no=r["tracking"]["reference_no"])
    assert g.sensitive and g.requires_human_review and not g.auto_resolved


def test_retrieval_survives_an_embedding_outage(monkeypatch):
    from agents.embeddings import GeminiEmbedder

    def down(self, text):
        raise requests.ConnectionError("embedding service down")

    monkeypatch.setattr(GeminiEmbedder, "embed", down)
    local = retrieval.active_embedder_and_index()[1]
    broken = GeminiEmbedder.__new__(GeminiEmbedder)
    broken.name = "gemini:test"  # the query cache is keyed by embedder name
    monkeypatch.setattr(retrieval, "active_embedder_and_index", lambda: (broken, local))
    assert retrieval.search(ROUTINE, k=3)
