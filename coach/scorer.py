"""Turn (script text, recording) into a per-word, per-phoneme report card."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from .align import align
from .patterns import fingerprint
from .phonemes import PHONEME_INFO, Script, ipa, is_vowel, parse_script, strip_stress
from .recognizer import AlignedPhone, Recognizer

CALIBRATION = Path(__file__).with_name("calibration.json")


def _calibration(model_id: str) -> dict:
    if CALIBRATION.exists():
        return json.loads(CALIBRATION.read_text()).get(model_id, {})
    return {}


def accent_pairs(model_id: str) -> set[str]:
    """Substitutions experts usually score as 'accented but fine' (1 on their 0-2 scale).

    Learned on the train split by eval/calibrate.py: an 'EXPECTED>HEARD' pair is
    an accent mark (amber) when experts rarely call it wrong. Everything else is red.
    """
    return set(_calibration(model_id).get("accent_pairs", []))


def error_key(expected: str, heard: str | None) -> str:
    return f"{strip_stress(expected)}>{heard or '-'}"


def flag_threshold(model_id: str) -> float:
    """A phoneme is flagged when its score is below this.

    Tuned on the speechocean762 *train* split by eval/calibrate.py (never on test).
    Scores: 0.5 + 0.5*confidence when the recognizer heard the right sound,
    0.5*confidence when it heard another sound or nothing.
    """
    return float(_calibration(model_id).get("flag_below", 0.5))  # default: every mismatch


@dataclass
class PhoneResult:
    phone: str  # expected ARPAbet (no stress)
    ipa: str
    status: str  # "ok" | "accent" (amber) | "wrong" | "missing" | "unclear" (red)
    heard: str | None = None  # what we heard instead (ARPAbet)
    heard_ipa: str | None = None
    confidence: float = 0.0
    score: float = 0.0  # 0..1, used for ranking and correlation with experts
    start: float | None = None
    end: float | None = None
    tip: str = ""
    example: str = ""


@dataclass
class WordResult:
    text: str
    char_start: int
    char_end: int
    phones: list[PhoneResult] = field(default_factory=list)
    extra: list[str] = field(default_factory=list)  # inserted sounds (IPA)
    ok: bool = True
    level: str = "ok"  # "ok" | "accent" (amber, polish) | "error" (red, fix)
    start: float | None = None
    end: float | None = None


def phone_matches(rec: Recognizer, expected: str, heard: str) -> bool:
    """Same sound, allowing normal reductions of native speech."""
    e, h = rec.fold(expected), rec.fold(heard)
    if e == h:
        return True
    stress = expected[-1] if expected[-1].isdigit() else None
    if stress == "0" and is_vowel(expected) and h in {"AH", "IH"}:
        return True  # unstressed vowels reduce to schwa: 'about', 'can' /kən/, 'to' /tə/
    if {e, h} == {"T", "D"}:
        return True  # American flap: 'better', 'city'
    if e == "DH" and h == "TH":
        return True  # 'with' is said both ways; devoicing is not an intelligibility error
    return False


# Words natives say in a reduced "weak form" ('can' -> /kən/, 'to' -> /tə/).
FUNCTION_WORDS = {
    "a", "an", "the", "and", "or", "but", "of", "to", "for", "from", "at", "in",
    "on", "with", "as", "by", "can", "could", "would", "should", "will", "do",
    "does", "have", "has", "had", "was", "were", "is", "are", "am", "be", "been",
    "that", "than", "them", "their", "there", "you", "your", "we", "our", "us",
    "he", "she", "her", "his", "him", "some", "just",
}
SYLLABIC = {"N", "L", "M"}


def weaken(script: Script) -> list[str]:
    """Expected phones, with vowels of function words marked unstressed (reducible)."""
    out: list[str] = []
    for w in script.words:
        reduce = w.text.lower() in FUNCTION_WORDS
        out += [strip_stress(p) + "0" if reduce and is_vowel(p) else p for p in w.phones]
    return out


def score_phones(
    rec: Recognizer, log_probs: np.ndarray, expected: list[str]
) -> tuple[list[PhoneResult], dict[int, list[str]], list[str]]:
    """Core detector shared by the app and the evaluation.

    Returns per-expected-phone results, insertions keyed by the index of the
    expected phone they come *before*, and the raw heard phone sequence.
    """
    heard = rec.decode(log_probs)
    heard_phones = [h.phone for h in heard]
    steps = align(expected, heard_phones, lambda e, h: phone_matches(rec, e, h))
    aligned: list[AlignedPhone] | None = rec.force_align(log_probs, expected)

    threshold = flag_threshold(rec.model_id)
    amber = accent_pairs(rec.model_id)
    results: list[PhoneResult] = []
    inserted: dict[int, list[str]] = {}
    next_exp = 0
    for st in steps:
        if st.op == "ins":
            x = heard_phones[st.hyp]
            neighbours = {rec.fold(expected[j]) for j in (next_exp - 1, next_exp)
                          if 0 <= j < len(expected)}
            if x not in neighbours:  # a doubled neighbour is just linking: 'simple_app'
                inserted.setdefault(next_exp, []).append(x)
            continue
        i = st.exp
        next_exp = i + 1
        p = strip_stress(expected[i])
        op = st.op
        ap = aligned[i] if aligned else None
        if ap is None and st.hyp is not None:  # no forced alignment: use what was heard
            h = heard[st.hyp]
            ap = AlignedPhone(h.start, h.end, h.confidence if op == "ok" else 0.0)
        conf = ap.confidence if ap else 0.0
        nxt = strip_stress(expected[i + 1]) if i + 1 < len(expected) else ""
        if op == "del" and expected[i] in {"AH0", "IH0"} and nxt in SYLLABIC:
            op = "ok"  # syllabic consonant: 'students' /ˈstudn̩ts/, 'simple'
        if op == "sub" and p == "IH" and nxt == "NG" and heard_phones[st.hyp] in {"IY", "EY", "AE", "EH"}:
            op = "ok"  # the vowel in 'think', 'sing' is raised before /ŋ/ in American English
        heard_p = heard_phones[st.hyp] if op == "sub" else None
        score = 0.5 * conf + (0.5 if op == "ok" else 0.0)
        if score >= threshold:
            status = "ok"
        else:
            status = {"ok": "unclear", "sub": "wrong", "del": "missing"}[op]
            if error_key(expected[i], heard_p) in amber:
                status = "accent"
        info = PHONEME_INFO.get(p, ("", "", ""))
        results.append(
            PhoneResult(
                phone=p,
                ipa=ipa(p),
                status=status,
                heard=heard_p,
                heard_ipa=ipa(heard_p) if heard_p else None,
                confidence=round(conf, 3),
                score=round(score, 3),
                start=ap.start if ap else None,
                end=ap.end if ap else None,
                tip=info[2],
                example=info[1],
            )
        )
    return results, inserted, heard_phones


def assess(rec: Recognizer, text: str, audio: np.ndarray) -> dict:
    script: Script = parse_script(text)
    if not script.words:
        return {"error": "Type the sentence you are going to say."}
    expected = weaken(script)
    log_probs = rec.log_probs(audio)
    phones, inserted, heard = score_phones(rec, log_probs, expected)

    words: list[WordResult] = []
    k = 0
    for n, w in enumerate(script.words):
        wr = WordResult(w.text, w.char_start, w.char_end)
        last = k + len(w.phones) + (1 if n == len(script.words) - 1 else 0)
        for idx in range(k, last):  # sounds inserted before (or after the last) phone
            wr.extra += [ipa(x) for x in inserted.get(idx, [])]
        wr.phones = phones[k : k + len(w.phones)]
        k += len(w.phones)
        wr.ok = all(p.status == "ok" for p in wr.phones) and not wr.extra
        red = wr.extra or any(p.status not in {"ok", "accent"} for p in wr.phones)
        wr.level = "ok" if wr.ok else ("error" if red else "accent")
        times = [p.start for p in wr.phones if p.start is not None]
        ends = [p.end for p in wr.phones if p.end is not None]
        wr.start = min(times) if times else None
        wr.end = max(ends) if ends else None
        words.append(wr)

    n_ok = sum(p.status == "ok" for p in phones)
    n_accent = sum(p.status == "accent" for p in phones)
    word_dicts = [asdict(w) for w in words]
    return {
        "score": round(100 * (n_ok + 0.5 * n_accent) / max(len(phones), 1)),
        "phones_total": len(phones),
        "phones_ok": n_ok,
        "words": word_dicts,
        "accent": fingerprint(word_dicts),
        "heard": " ".join(ipa(p) for p in heard),
        "duration": round(len(audio) / 16_000, 2),
        "model": rec.model_id,
    }
