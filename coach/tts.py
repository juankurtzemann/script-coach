"""Natural "hear it said right" voice, fully local.

Engine order:
  1. Kokoro-82M (Apache-2.0) through kokoro-onnx: neural, natural American English,
     CPU-only, ~0.1-0.3 s per word. Model files live outside the repo in
     ~/.cache/script-coach/kokoro (see `python -m coach.tts --download`).
  2. macOS `say` (the old robotic voice) if Kokoro cannot load.
  3. None -> the endpoint answers 503 and the page can still use speechSynthesis.

Nothing leaves the computer: text in, WAV bytes out, all in this process.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.request
from collections import OrderedDict
from pathlib import Path

import numpy as np
import soundfile as sf

MODEL_DIR = Path(os.environ.get("SCRIPT_COACH_TTS_DIR", Path.home() / ".cache" / "script-coach" / "kokoro"))
MODEL_FILE = MODEL_DIR / "kokoro-v1.0.onnx"
VOICES_FILE = MODEL_DIR / "voices-v1.0.bin"
RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"

# American English voices (Kokoro's best-rated ones). af_heart is the clearest.
VOICES = ("af_heart", "af_bella", "af_nicole", "am_michael", "am_fenrir")
DEFAULT_VOICE = "af_heart"
NORMAL_SPEED = 1.0  # natural pace: the v2 page slows words to 0.85x itself (pitch preserved)
SLOW_SPEED = 0.8    # the "slower" button (0.7 started to blur long words)
MAX_CHARS = 300
LEAD_SILENCE_S = 0.08  # so the first sound is not clipped while the speakers wake up

_lock = threading.Lock()
_kokoro = None
_engine: str | None = None  # "kokoro" | "say" | "none"
_load_error: str | None = None
_cache: OrderedDict[tuple, bytes] = OrderedDict()
_CACHE_MAX = 512


class TTSUnavailable(RuntimeError):
    pass


def download() -> None:
    """Fetch the two model files (~340 MB) once. Only model files are downloaded."""
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for f in (VOICES_FILE, MODEL_FILE):
        if f.exists():
            continue
        part = f.with_suffix(f.suffix + ".part")
        print(f"downloading {f.name} ...", flush=True)
        urllib.request.urlretrieve(RELEASE + f.name, part)
        part.rename(f)


def _load() -> str:
    """Load the best engine available, once. Returns its name."""
    global _kokoro, _engine, _load_error
    if _engine is not None:
        return _engine
    with _lock:
        if _engine is not None:
            return _engine
        try:
            if not (MODEL_FILE.exists() and VOICES_FILE.exists()):
                raise FileNotFoundError(f"Kokoro model files missing in {MODEL_DIR}")
            from kokoro_onnx import Kokoro

            _kokoro = Kokoro(str(MODEL_FILE), str(VOICES_FILE))
            _engine = "kokoro"
        except Exception as exc:  # any failure -> fall back, never crash the app
            _load_error = f"{type(exc).__name__}: {exc}"
            _engine = "say" if shutil.which("say") else "none"
        return _engine


def engine() -> str:
    return _load()


def status() -> dict:
    return {"engine": _load(), "voice": DEFAULT_VOICE, "error": _load_error}


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not re.search(r"[A-Za-z]", text):
        raise ValueError("Give a word or sentence to say.")
    if len(text) > MAX_CHARS:
        raise ValueError(f"Text too long (max {MAX_CHARS} characters).")
    return text


def _wav(samples: np.ndarray, sr: int) -> bytes:
    pad = np.zeros(int(sr * LEAD_SILENCE_S), dtype=np.float32)
    audio = np.concatenate([pad, np.asarray(samples, dtype=np.float32), pad])
    peak = float(np.max(np.abs(audio))) if audio.size else 0.0
    if peak > 0:
        audio = audio * (0.9 / peak)  # same loudness for every word
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def _kokoro_wav(text: str, speed: float, voice: str) -> bytes:
    # A final period gives a single word the falling, "dictionary" intonation.
    spoken = text if re.search(r"[.!?]$", text) else text + "."
    with _lock:
        samples, sr = _kokoro.create(spoken, voice=voice, speed=speed, lang="en-us")
    return _wav(samples, sr)


def _say_wav(text: str, speed: float) -> bytes:
    rate = str(int(175 * speed))  # `say` words per minute
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "say.wav"
        cmd = ["say", "-r", rate, "-o", str(out), "--file-format=WAVE", "--data-format=LEI16@22050", text]
        subprocess.run(cmd, check=True, timeout=20, capture_output=True)
        data, sr = sf.read(out, dtype="float32")
    return _wav(data, sr)


def synthesize(text: str, slow: bool = False, speed: float | None = None, voice: str | None = None) -> tuple[bytes, str]:
    """Return (wav_bytes, engine_name). Raises ValueError on bad input, TTSUnavailable if no engine."""
    text = _clean(text)
    speed = float(speed) if speed is not None else (SLOW_SPEED if slow else NORMAL_SPEED)
    speed = min(max(speed, 0.5), 1.3)
    voice = voice if voice in VOICES else DEFAULT_VOICE
    eng = _load()
    key = (eng, text.lower(), round(speed, 2), voice)
    with _lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit, eng
    if eng == "kokoro":
        try:
            wav = _kokoro_wav(text, speed, voice)
        except Exception:
            if not shutil.which("say"):
                raise
            return _say_wav(text, speed), "say"  # one-off failure: answer, but don't cache it
    elif eng == "say":
        wav = _say_wav(text, speed)
    else:
        raise TTSUnavailable(_load_error or "No local voice available.")
    with _lock:
        _cache[key] = wav
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)
    return wav, eng


def warm_up() -> str:
    """Load the model and say one word so the first real request is instant."""
    eng = _load()
    if eng in ("kokoro", "say"):
        try:
            synthesize("hello")
        except Exception:
            pass
    return eng


if __name__ == "__main__":
    words = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--download" in sys.argv:
        download()
        if not words:
            sys.exit(0)
    words = words or ["think", "world", "comfortable", "three"]
    out = Path(os.environ.get("TTS_OUT", "."))
    for w in words:
        wav, eng = synthesize(w, slow="--slow" in sys.argv)
        (out / f"tts_{w}.wav").write_bytes(wav)
        print(eng, w, len(wav), "bytes")
