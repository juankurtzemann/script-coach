"""Practice catalog: short student sentences, and the next ones to practice for *you*.

The sentences live in phrases.json (data, not code). Which hard sounds each one trains
is computed from its dictionary pronunciation, never typed by hand, so a sentence added
to the JSON is tagged with no extra work.

After a read, ``personalize()`` turns the sounds the speaker got wrong into
``focus_sounds`` and recommends the catalog sentences that train exactly those sounds.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

from coach.phonemes import is_vowel, parse_script, strip_stress

CATALOG = Path(__file__).with_name("phrases.json")

# The hard sounds we train, in UI copy (lowercase, brand voice).
SOUNDS: dict[str, str] = {
    "th": "th, as in think and this",
    "v": "v, as in very",
    "ih": "short i, as in ship",
    "r_l": "r and l, as in right and light",
    "final": "final consonants, as in asked",
    "z": "z, as in is and was",
    "s_cluster": "s + consonant, as in students",
    "sh_ch": "sh and ch, as in share and check",
    "j": "j, as in job",
    "h": "h, as in help",
}
SHORT: dict[str, str] = {
    "th": "th", "v": "v", "ih": "short i", "r_l": "r and l", "final": "final consonants",
    "z": "z", "s_cluster": "s + consonant", "sh_ch": "sh and ch", "j": "j", "h": "h",
}
PHONE_SOUND = {"TH": "th", "DH": "th", "V": "v", "R": "r_l", "L": "r_l", "Z": "z",
               "SH": "sh_ch", "CH": "sh_ch", "JH": "j", "HH": "h"}
PATTERN_SOUND = {"th_stop": "th", "th_sibilant": "th", "s_epenthesis": "s_cluster", "v_b": "v",
                 "v_w": "v", "z_s": "z", "ih_iy": "ih", "r_l": "r_l", "sh_ch": "sh_ch",
                 "jh_y": "j", "final_drop": "final", "h_drop": "h"}
S_CLUSTER_NEXT = {"T", "P", "K", "M", "N", "L", "W"}
STOPS = {"P", "B", "T", "D", "K", "G"}
CAP = 3  # a sentence with 3 th's trains th as well as one with 6


def sound_counts(text: str) -> Counter[str]:
    """How many times each hard sound appears in a sentence (dictionary pronunciation)."""
    counts: Counter[str] = Counter()
    for word in parse_script(text).words:
        base = [strip_stress(p) for p in word.phones]
        for p, b in zip(word.phones, base):
            if b in PHONE_SOUND:
                counts[PHONE_SOUND[b]] += 1
            elif b == "IH" and p.endswith(("1", "2")):  # stressed short i only
                counts["ih"] += 1
        if len(base) > 1 and base[0] == "S" and base[1] in S_CLUSTER_NEXT:
            counts["s_cluster"] += 1
        if len(base) > 1 and not is_vowel(base[-1]) and (not is_vowel(base[-2]) or base[-1] in STOPS):
            counts["final"] += 1
    return counts


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z']+", text.lower()))


@lru_cache(maxsize=1)
def catalog() -> dict:
    data = json.loads(CATALOG.read_text())
    situations = {s["id"]: s["label"] for s in data["situations"]}
    phrases = []
    for p in data["phrases"]:
        if p["situation"] not in situations:
            raise ValueError(f"{p['id']}: unknown situation {p['situation']!r}")
        counts = sound_counts(p["text"])
        phrases.append({
            "id": p["id"],
            "situation": p["situation"],
            "text": p["text"],
            "words": len(parse_script(p["text"]).words),
            "sounds": [k for k, _ in counts.most_common() if k in SOUNDS],
            "counts": dict(counts),
        })
    return {
        "situations": [{"id": k, "label": v, "count": sum(p["situation"] == k for p in phrases)}
                       for k, v in situations.items()],
        "sounds": [{"key": k, "label": v} for k, v in SOUNDS.items()],
        "phrases": phrases,
    }


def weak_sounds(words: list[dict], accent: list[dict]) -> Counter[str]:
    """Weight of each hard sound in this read: red sound 1, amber 0.5, plus the accent patterns."""
    weights: Counter[str] = Counter()
    for w in words:
        phones = w["phones"]
        if w.get("extra") and len(phones) > 1 and strip_stress(phones[0]["phone"]) == "S" \
                and strip_stress(phones[1]["phone"]) in S_CLUSTER_NEXT:
            weights["s_cluster"] += 1.0  # "estudents": a vowel added before s + consonant
        for k, p in enumerate(phones):
            if p["status"] == "ok":
                continue
            weight = 0.5 if p["status"] == "accent" else 1.0
            b = strip_stress(p["phone"])
            if b in PHONE_SOUND:
                weights[PHONE_SOUND[b]] += weight
            elif b == "IH":
                weights["ih"] += weight
            elif k == len(phones) - 1 and not is_vowel(b) and p["status"] == "missing":
                weights["final"] += weight
    for a in accent:
        sound = PATTERN_SOUND.get(a.get("key", ""))
        if sound:
            weights[sound] += 0.5 * a.get("count", 1)
    return weights


def recommend(weights: dict[str, float], situation: str | None = None,
              exclude: str = "", n: int = 3) -> list[dict]:
    """The catalog sentences that train your weak sounds most.

    With a ``situation``, its sentences come first (ranked by your sounds), then the rest."""
    skip = _norm(exclude)
    scored = []
    for order, p in enumerate(catalog()["phrases"]):
        if skip and _norm(p["text"]) == skip:
            continue
        hit = sum(w * min(p["counts"].get(s, 0), CAP) for s, w in weights.items())
        if not weights:  # nothing to fix: harder sentences first
            hit = 0.1 * sum(min(c, CAP) for c in p["counts"].values())
        other = bool(situation) and p["situation"] != situation
        scored.append((other, -hit, order, p))
    scored.sort(key=lambda t: t[:3])
    top_weak = [s for s, _ in sorted(weights.items(), key=lambda kv: -kv[1])]
    out = []
    for *_, p in scored[:n]:
        trains = [s for s in top_weak if p["counts"].get(s)][:2]
        out.append({
            "id": p["id"],
            "situation": p["situation"],
            "text": p["text"],
            "sounds": p["sounds"],
            "trains": trains,
            "why": ("more " + " and ".join(SHORT[s] for s in trains)) if trains else "a new challenge",
        })
    return out


def personalize(result: dict, situation: str | None = None, n: int = 3) -> dict:
    """``focus_sounds`` (your weakest sounds) and ``next`` (sentences to practice them)."""
    weights = weak_sounds(result.get("words", []), result.get("accent", []))
    focus = [{"key": s, "label": SOUNDS[s], "weight": round(w, 2)}
             for s, w in sorted(weights.items(), key=lambda kv: -kv[1])[:3]]
    script = " ".join(w["text"] for w in result.get("words", []))
    return {"focus_sounds": focus, "next": recommend(weights, situation, script, n)}
