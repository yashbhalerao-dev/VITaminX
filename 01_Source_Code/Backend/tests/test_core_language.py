"""C1 romanised Marathi, and C3 the dense embedder against a stand-in for the Gemini API."""
import math

import pytest
import requests

from agents.embeddings import GeminiEmbedder
from agents.text import detect_language


@pytest.mark.parametrize("text, language", [
    ("Nanded madhe station javal pipe futla", "mr"),
    ("Bhokar javal rasta tutla", "mr"),
    ("Paani nahin aa raha hai", "hi"),
    ("The pipe near the station is broken", "en"),
])
def test_language_detection_of_latin_script(text, language):
    assert detect_language(text) == language


def test_gemini_embeddings_are_parsed_and_normalised(monkeypatch, settings):
    settings.NIVARAN = {**settings.NIVARAN, "GEMINI_API_KEY": "test-key"}
    sent = {}

    class Reply:
        def raise_for_status(self):
            pass

        def json(self):
            return {"embeddings": [{"values": [3.0, 4.0]}]}

    def post(url, json, headers, timeout):
        sent.update(url=url, headers=headers, body=json)
        return Reply()

    monkeypatch.setattr(requests, "post", post)
    vector = GeminiEmbedder().embed("water pipe burst")
    assert math.isclose(math.hypot(*vector), 1.0, rel_tol=1e-4)
    assert sent["headers"]["x-goog-api-key"] == "test-key" and "test-key" not in sent["url"]
