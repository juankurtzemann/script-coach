"""Load any recording as 16 kHz mono float32."""

from __future__ import annotations

import io
import shutil
import subprocess

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

SAMPLE_RATE = 16_000


def to_mono_16k(data: np.ndarray, sr: int) -> np.ndarray:
    if data.ndim > 1:
        data = data.mean(axis=1)
    if sr != SAMPLE_RATE:
        g = np.gcd(sr, SAMPLE_RATE)
        data = resample_poly(data, SAMPLE_RATE // g, sr // g)
    return data.astype(np.float32)


def load_audio(raw: bytes) -> np.ndarray:
    """WAV/FLAC/OGG via libsndfile; anything else (webm, m4a) via ffmpeg."""
    try:
        data, sr = sf.read(io.BytesIO(raw), dtype="float32")
        return to_mono_16k(data, sr)
    except Exception:
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            raise ValueError("Unsupported audio format and ffmpeg is not installed")
        out = subprocess.run(
            [ffmpeg, "-loglevel", "error", "-i", "pipe:0", "-ac", "1",
             "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"],
            input=raw, capture_output=True, check=True,
        ).stdout
        return np.frombuffer(out, dtype=np.float32).copy()
