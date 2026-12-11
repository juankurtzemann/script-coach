"""Local web app: paste your script, read it out loud, fix every sound.

Run:  uvicorn app.server:app --port 8765
Audio is processed in memory on this machine and never stored or sent anywhere.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from coach.audio import load_audio
from coach.phonemes import parse_script
from coach.recognizer import get_recognizer
from coach.scorer import assess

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


@app.post("/api/assess")
async def assess_endpoint(text: str = Form(...), audio: UploadFile = File(...)) -> dict:
    raw = await audio.read()
    if not raw:
        raise HTTPException(400, "Empty recording")
    try:
        samples = await asyncio.to_thread(load_audio, raw)
    except Exception as exc:  # unreadable upload
        raise HTTPException(400, f"Could not read audio: {exc}") from exc
    if len(samples) < 16_000 * 0.3:
        raise HTTPException(400, "Recording too short. Hold the button and read the sentence.")
    samples = samples[: 16_000 * MAX_SECONDS]
    result = await asyncio.to_thread(assess, get_recognizer(), text, samples)
    if "error" in result:
        raise HTTPException(400, result["error"])
    return result
