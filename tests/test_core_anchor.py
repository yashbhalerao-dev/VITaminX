"""C4: an incident anchor embedded by another model is skipped, not compared."""
import pytest

from agents import chat
from grievances.models import Grievance
from tests.conftest import ROUTINE

pytestmark = pytest.mark.django_db


def filed():
    s = chat.new_session("en")
    chat.handle_message(s, ROUTINE, "en")
    return Grievance.objects.get(reference_no=chat.confirm(s, {}, {})["tracking"]["reference_no"])


def test_an_anchor_embedded_by_another_model_is_skipped_not_compared():
    anchor, _ = filed(), filed()
    anchor.refresh_from_db()
    anchor.embedding, anchor.embedding_model = [0.1] * 768, "gemini:test:768"
    anchor.save(update_fields=["embedding", "embedding_model"])
    assert filed().group_id is None
