import pytest
import requests
from django.core.files.uploadedfile import SimpleUploadedFile

from agents import llm
from core import i18n
from grievances.models import Grievance

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(("lang", "text", "topic"), [
    ("en", "What happens after a missed deadline?", "page.faq.9.a"),
    ("hi", "शिकायत कैसे दर्ज करें", "voice.services"),
    ("mr", "पर्यवेक्षक काय करतात", "voice.roles"),
])
def test_guide(api, lang, text, topic):
    result = api.post("/api/voice/help/", {"text": text, "language": lang}, format="json").json()
    assert result == {"answer": i18n.tr(topic, lang), "topic": topic, "source": "guide"}
    assert not Grievance.objects.exists()


def test_context(api, monkeypatch):
    def respond(system, prompt):
        assert "earlier turn" in prompt and "9876543210" not in prompt
        return {"answer": "Read the timeline."}, {}

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "generate_json", respond)
    body = {"text": "Where is it?", "history": ["earlier turn 9876543210", "Open My complaints"]}
    result = api.post("/api/voice/help/", body, format="json").json()
    assert result["source"] == "ai" and result["answer"] == "Read the timeline."
    assert not Grievance.objects.exists()


def test_failure(api, monkeypatch):
    def unavailable(*args):
        raise llm.LLMUnavailable

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "generate_json", unavailable)
    result = api.post("/api/voice/help/", {"text": "pothole"}, format="json").json()
    assert result["source"] == "guide" and "SLA" in result["answer"]


@pytest.mark.parametrize("data", [[], {"text": "x"*1201}, {"text": "x", "history": [1]}, {"text": "x", "language":"de"}])
def test_invalid(api, data):
    assert api.post("/api/voice/help/", data, format="json").status_code == 400


def test_speech(api, settings, monkeypatch):
    url = "/api/voice/speech/"
    settings.NIVARAN = {**settings.NIVARAN, "SARVAM_API_KEY": ""}
    assert api.post(url, {}, format="json").status_code == 503
    settings.NIVARAN["SARVAM_API_KEY"] = "test"
    assert api.post(url, {"language":"hi", "audio":SimpleUploadedFile("a", b"bad")}).status_code == 400

    def offline(*args, **kwargs):
        raise requests.Timeout

    monkeypatch.setattr(requests, "post", offline)
    assert api.post(url, {"language":"mr", "text":"test"}, format="json").status_code == 502


def test_cloud_reader_only_accepts_signed_guide(api, monkeypatch):
    from agents import speech

    monkeypatch.setattr(speech, "available", lambda: True)
    data = api.post("/api/voice/help/", {"text": "Nivaran"}, format="json").json()
    token = data["speech_token"]
    for lang, value in [("hi", token), ("en", token + "x")]:
        assert api.post("/api/voice/speech/", {"language":lang, "speech_token":value}, format="json").status_code == 400
