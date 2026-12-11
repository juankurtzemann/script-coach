"""Phoneme recognition with a wav2vec2 CTC model that outputs ARPAbet.

Two things come out of one forward pass:
  * what the speaker actually said (greedy CTC decoding -> phonemes), and
  * a forced alignment of the phonemes they *should* have said, which gives
    each expected phoneme a time span and a confidence (how much of the
    model's speech probability went to that sound vs. any other sound).
Everything runs locally; audio never leaves the machine.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from huggingface_hub import snapshot_download
from transformers import Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC

from .phonemes import strip_stress

DEFAULT_MODEL = os.environ.get(
    "COACH_MODEL", "mrrubino/wav2vec2-large-xlsr-53-l2-arctic-phoneme"
)  # trained on L2-ARCTIC: non-native speakers. Alternative: mostafaashahin/wav2vec2-base-timit-phoneme-arpa-39
SAMPLE_RATE = 16_000
FRAME_SECONDS = 0.02  # wav2vec2 emits one frame every 320 samples


# The L2-ARCTIC model spells phonemes in IPA characters, words split by spaces.
IPA_TO_ARPABET = {
    "aɪ": "AY", "aʊ": "AW", "eɪ": "EY", "oʊ": "OW", "ɔɪ": "OY", "tʃ": "CH", "dʒ": "JH",
    "ɑ": "AA", "a": "AA", "æ": "AE", "ʌ": "AH", "ə": "AH", "ɔ": "AO", "ɚ": "ER", "ɝ": "ER",
    "ɛ": "EH", "e": "EY", "ɪ": "IH", "i": "IY", "o": "OW", "ʊ": "UH", "u": "UW",
    "b": "B", "d": "D", "ð": "DH", "f": "F", "ɡ": "G", "g": "G", "h": "HH", "j": "Y",
    "k": "K", "l": "L", "m": "M", "n": "N", "ŋ": "NG", "p": "P", "ɹ": "R", "r": "R",
    "s": "S", "ʃ": "SH", "t": "T", "θ": "TH", "v": "V", "w": "W", "z": "Z", "ʒ": "ZH",
}


@dataclass
class HeardPhone:
    phone: str  # ARPAbet
    start: float
    end: float
    confidence: float  # posterior of the emitted token at its peak frame


@dataclass
class AlignedPhone:
    start: float  # seconds
    end: float
    confidence: float  # 0..1, share of speech probability given to this phoneme


class Recognizer:
    def __init__(self, model_id: str = DEFAULT_MODEL, device: str = "cpu"):
        path = Path(snapshot_download(model_id))
        self.model_id = model_id
        self.device = device
        self.extractor = Wav2Vec2FeatureExtractor.from_pretrained(path)
        self.model = Wav2Vec2ForCTC.from_pretrained(path).to(device).eval()
        vocab: dict[str, int] = json.loads((path / "vocab.json").read_text())
        self.id_to_token = {i: t for t, i in vocab.items()}
        self.token_to_id = {t.upper(): i for t, i in vocab.items()}
        self.blank = self.model.config.pad_token_id
        self.ipa = "θ" in vocab  # character-level IPA model (L2-ARCTIC)
        self.space = vocab.get(" ")
        if self.ipa:
            self.phone_set = set(IPA_TO_ARPABET.values())
        else:
            self.phone_set = {
                t.upper() for t in vocab if not t.startswith("<") and not t.startswith("[")
            }

    # -- phone-set folding -------------------------------------------------
    def fold(self, phone: str) -> str:
        """Map a CMUdict phone onto the model's (TIMIT-39) inventory."""
        p = strip_stress(phone)
        if p in self.phone_set:
            return p
        return {"AO": "AA", "ZH": "SH", "AX": "AH"}.get(p, p)

    # -- inference ---------------------------------------------------------
    @torch.inference_mode()
    def log_probs(self, audio: np.ndarray) -> np.ndarray:
        inputs = self.extractor(audio, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        logits = self.model(inputs.input_values.to(self.device)).logits[0]
        return torch.log_softmax(logits.float(), dim=-1).cpu().numpy()

    def decode(self, log_probs: np.ndarray) -> list[HeardPhone]:
        """Greedy CTC decoding -> what the speaker actually said, as ARPAbet."""
        ids = log_probs.argmax(axis=-1)
        probs = np.exp(log_probs.max(axis=-1))
        tokens: list[tuple[str, int, float]] = []  # (token, frame, prob)
        prev = -1
        for t, i in enumerate(ids):
            if i != prev and i != self.blank:
                tok = self.id_to_token[int(i)]
                if not tok.startswith("<") and not tok.startswith("["):
                    tokens.append((tok, t, float(probs[t])))
            prev = i
        if not self.ipa:
            return [HeardPhone(tok.upper(), t * FRAME_SECONDS, (t + 1) * FRAME_SECONDS, c)
                    for tok, t, c in tokens]
        # IPA characters -> phonemes (longest match: diphthongs and affricates first)
        tokens = [x for x in tokens if x[0] not in {"\u0361", "ˌ", "ˈ"}]
        out: list[HeardPhone] = []
        k = 0
        while k < len(tokens):
            tok, t, c = tokens[k]
            pair = tok + tokens[k + 1][0] if k + 1 < len(tokens) else ""
            if pair in IPA_TO_ARPABET:
                t2, c2 = tokens[k + 1][1], tokens[k + 1][2]
                out.append(HeardPhone(IPA_TO_ARPABET[pair], t * FRAME_SECONDS,
                                      (t2 + 1) * FRAME_SECONDS, min(c, c2)))
                k += 2
                continue
            if tok in IPA_TO_ARPABET:
                out.append(HeardPhone(IPA_TO_ARPABET[tok], t * FRAME_SECONDS,
                                      (t + 1) * FRAME_SECONDS, c))
            k += 1
        return out

    def force_align(self, log_probs: np.ndarray, phones: list[str]) -> list[AlignedPhone] | None:
        """CTC Viterbi alignment of the expected phones; None if audio too short.

        Only for models whose tokens are whole phonemes (ARPAbet); the
        character-level IPA model falls back to the decoded phones' confidence.
        """
        if self.ipa:
            return None
        targets = [self.token_to_id.get(self.fold(p)) for p in phones]
        if not targets or any(t is None for t in targets):
            return None
        T = log_probs.shape[0]
        ext = [self.blank]
        for t in targets:
            ext += [t, self.blank]
        S = len(ext)
        if T < len(targets):
            return None

        ext_arr = np.array(ext)
        emit = log_probs[:, ext_arr]  # T x S
        # transitions from s-2 allowed only into a non-blank that differs from s-2
        skip_ok = np.zeros(S, dtype=bool)
        for s in range(2, S):
            skip_ok[s] = ext[s] != self.blank and ext[s] != ext[s - 2]

        neg = -1e30
        alpha = np.full((T, S), neg)
        back = np.zeros((T, S), dtype=np.int8)  # 0 stay, 1 from s-1, 2 from s-2
        alpha[0, 0] = emit[0, 0]
        if S > 1:
            alpha[0, 1] = emit[0, 1]
        for t in range(1, T):
            prev = alpha[t - 1]
            stay = prev
            one = np.concatenate(([neg], prev[:-1]))
            two = np.where(skip_ok, np.concatenate(([neg, neg], prev[:-2])), neg)
            stacked = np.stack([stay, one, two])
            choice = stacked.argmax(axis=0)
            alpha[t] = stacked[choice, np.arange(S)] + emit[t]
            back[t] = choice

        s = S - 1 if S == 1 or alpha[T - 1, S - 1] >= alpha[T - 1, S - 2] else S - 2
        if alpha[T - 1, s] <= neg / 2:
            return None
        states = np.empty(T, dtype=np.int64)
        for t in range(T - 1, -1, -1):
            states[t] = s
            s -= int(back[t, s])

        probs = np.exp(log_probs)
        speech_mass = np.clip(1.0 - probs[:, self.blank], 1e-6, None)
        result: list[AlignedPhone] = []
        for k, tid in enumerate(targets):
            frames = np.where(states == 2 * k + 1)[0]
            if len(frames) == 0:  # cannot happen in a valid path, kept for safety
                result.append(AlignedPhone(0.0, 0.0, 0.0))
                continue
            conf = float(np.max(probs[frames, tid] / speech_mass[frames]))
            result.append(
                AlignedPhone(
                    start=float(frames[0] * FRAME_SECONDS),
                    end=float((frames[-1] + 1) * FRAME_SECONDS),
                    confidence=min(conf, 1.0),
                )
            )
        return result


@lru_cache(maxsize=2)
def get_recognizer(model_id: str = DEFAULT_MODEL) -> Recognizer:
    return Recognizer(model_id)
