"""GET /api/tts: the word said right, by a local voice, as WAV."""

from __future__ import annotations

import io
import shutil

import pytest
import soundfile as sf
from fastapi.testclient import TestClient

from app.server import app
from coach import tts

client = TestClient(app)  # no `with`: skips startup, so the recognizer is not loaded

needs_voice = pytest.mark.skipif(
    not (tts.MODEL_FILE.exists() or shutil.which("say")), reason="no local voice on this machine"
)


def _seconds(wav: bytes) -> float:
    data, sr = sf.read(io.BytesIO(wav))
    return len(data) / sr


@needs_voice
def test_tts_returns_wav():
    r = client.get("/api/tts", params={"text": "think"})
    assert r.status_code == 200
    assert r.headers["content-type"] == "audio/wav"
    assert r.content[:4] == b"RIFF"
    assert r.headers["x-tts-engine"] in {"kokoro", "say"}
    assert 0.3 < _seconds(r.content) < 3.0


@pytest.mark.skipif(not tts.MODEL_FILE.exists(), reason="Kokoro model not downloaded")
def test_tts_uses_kokoro_when_model_present():
    r = client.get("/api/tts", params={"text": "world"})
    assert r.headers["x-tts-engine"] == "kokoro"


@needs_voice
def test_tts_slow_is_longer_and_cached():
    normal = client.get("/api/tts", params={"text": "comfortable"}).content
    slow = client.get("/api/tts", params={"text": "comfortable", "slow": "1"}).content
    assert _seconds(slow) > _seconds(normal)
    again = client.get("/api/tts", params={"text": "Comfortable"}).content
    assert again == normal  # served from the cache (case-insensitive)


def test_tts_rejects_empty_and_long_text():
    assert client.get("/api/tts", params={"text": "  "}).status_code == 400
    assert client.get("/api/tts", params={"text": "123"}).status_code == 400
    assert client.get("/api/tts", params={"text": "a" * 400}).status_code == 400


@pytest.mark.skipif(not shutil.which("say"), reason="macOS `say` not available")
def test_tts_falls_back_to_say(monkeypatch):
    monkeypatch.setattr(tts, "_engine", "say")
    r = client.get("/api/tts", params={"text": "three"})
    assert r.status_code == 200
    assert r.headers["x-tts-engine"] == "say"
    assert r.content[:4] == b"RIFF"


def test_tts_503_when_no_voice(monkeypatch):
    monkeypatch.setattr(tts, "_engine", "none")
    assert client.get("/api/tts", params={"text": "zzzq"}).status_code == 503
