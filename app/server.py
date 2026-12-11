"""Local web app: paste your script, read it out loud, fix every sound.

Run:  uvicorn app.server:app --port 8765
Audio is processed in memory on this machine and never stored or sent anywhere.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import numpy as np

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from coach import tts
from coach.audio import load_audio
from coach.phonemes import parse_script
from coach.phrases import SOUNDS, catalog, personalize, recommend
from coach.recognizer import get_recognizer
from coach.scorer import assess, practice_word

STATIC = Path(__file__).parent / "static"
RESULTS = Path(__file__).resolve().parent.parent / "eval" / "results.json"
MAX_SECONDS = 60

app = FastAPI(title="Script Coach")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.on_event("startup")
async def warm_up() -> None:
    await asyncio.to_thread(get_recognizer)  # load the model once, before the first request
    await asyncio.to_thread(parse_script, "warm up")
    await asyncio.to_thread(tts.warm_up)  # natural voice ready before the first word


# "/" serves the v2 screens (Juan's pick, 11 Dec). The first version stays at /static/index.html.
INDEX = STATIC / "v2" / "index.html"


@app.get("/")
def index() -> FileResponse:
    return FileResponse(INDEX)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "model": get_recognizer().model_id}


@app.get("/api/tts")
async def say_it_right(
    text: str, slow: bool = False, speed: float | None = None, voice: str | None = None
) -> Response:
    """The word (or sentence) said right, as WAV, by a local natural voice (Kokoro-82M).

    ?text=think            -> natural pace (the page slows words itself)
    ?text=think&slow=1     -> slower (0.8)
    ?text=think&speed=0.9  -> any pace from 0.5 to 1.3
    Header X-TTS-Engine: kokoro | say (fallback). 503 if no local voice: use speechSynthesis.
    """
    try:
        wav, engine = await asyncio.to_thread(tts.synthesize, text, slow, speed, voice)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(503, f"No local voice available: {exc}")
    return Response(
        wav,
        media_type="audio/wav",
        headers={"X-TTS-Engine": engine, "Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/tts/status")
def tts_status() -> dict:
    return tts.status()


@app.get("/api/benchmark")
def benchmark() -> JSONResponse:
    if not RESULTS.exists():
        return JSONResponse({"available": False})
    return JSONResponse({"available": True, **json.loads(RESULTS.read_text())})


@app.get("/api/phrases")
def phrases(situation: str | None = None, sounds: str | None = None, n: int | None = None) -> dict:
    """The practice catalog. ``situation`` filters; ``sounds`` (e.g. "th,v") ranks by those sounds."""
    data = catalog()
    items = data["phrases"]
    if situation:
        if situation not in {s["id"] for s in data["situations"]}:
            raise HTTPException(400, f"Unknown situation {situation!r}")
        items = [p for p in items if p["situation"] == situation]
    if sounds:
        keys = [k.strip() for k in sounds.split(",") if k.strip()]
        bad = [k for k in keys if k not in SOUNDS]
        if bad:
            raise HTTPException(400, f"Unknown sound {bad[0]!r}")
        ranked = recommend({k: 1.0 for k in keys}, situation, n=len(data["phrases"]))
        order = {p["id"]: i for i, p in enumerate(ranked)}
        items = sorted(items, key=lambda p: order.get(p["id"], len(order)))
    items = [{k: v for k, v in p.items() if k != "counts"} for p in items][: n or None]
    return {"situations": data["situations"], "sounds": data["sounds"], "phrases": items}


async def read_recording(audio: UploadFile, min_seconds: float) -> np.ndarray:
    raw = await audio.read()
    if not raw:
        raise HTTPException(400, "Empty recording")
    try:
        samples = await asyncio.to_thread(load_audio, raw)
    except Exception as exc:  # unreadable upload
        raise HTTPException(400, f"Could not read audio: {exc}") from exc
    if len(samples) < 16_000 * min_seconds:
        raise HTTPException(400, "Recording too short. Press record, then say it.")
    return samples[: 16_000 * MAX_SECONDS]


@app.post("/api/practice")
async def practice_endpoint(
    text: str = Form(...),
    audio: UploadFile = File(...),
    focus: str | None = Form(None),
    extra: bool = Form(False),
) -> dict:
    """One attempt at a single word.

    ``focus``: JSON list of phone indices to judge, exactly ``practice[].focus``
    (e.g. "[0]" or "[]"). Omitted: the whole word is judged.
    ``extra``: the word had an extra sound in the sentence (``practice[].extra``).
    """
    words = parse_script(text).words
    if len(words) != 1:
        raise HTTPException(400, "Practice one word at a time.")
    samples = await read_recording(audio, 0.2)
    try:
        focus_idx = None if focus is None else [int(x) for x in json.loads(focus)]
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, 'focus must be a JSON list like "[0, 2]"') from exc
    return await asyncio.to_thread(practice_word, get_recognizer(), text, samples, focus_idx, extra)


@app.post("/api/assess")
async def assess_endpoint(
    text: str = Form(...),
    audio: UploadFile = File(...),
    situation: str | None = Form(None),
) -> dict:
    """Score a read. Adds ``focus_sounds`` and ``next`` (catalog sentences for your weak sounds;
    ``situation`` puts that situation's sentences first)."""
    samples = await read_recording(audio, 0.3)
    result = await asyncio.to_thread(assess, get_recognizer(), text, samples)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return {**result, **personalize(result, situation)}
