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
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from coach.audio import load_audio
from coach.phonemes import parse_script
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


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "model": get_recognizer().model_id}


@app.get("/api/benchmark")
def benchmark() -> JSONResponse:
    if not RESULTS.exists():
        return JSONResponse({"available": False})
    return JSONResponse({"available": True, **json.loads(RESULTS.read_text())})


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
async def assess_endpoint(text: str = Form(...), audio: UploadFile = File(...)) -> dict:
    samples = await read_recording(audio, 0.3)
    result = await asyncio.to_thread(assess, get_recognizer(), text, samples)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result
