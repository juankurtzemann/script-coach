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
STOPS = {"P", "B", "T", "D", "K", "G"}
HOMORGANIC_STOP = {"N": "T", "M": "P", "NG": "K"}  # 'prince' /nts/, 'warmth' /mpθ/


def weaken(script: Script) -> list[str]:
    """Expected phones, with vowels of function words marked unstressed (reducible)."""
    out: list[str] = []
    for w in script.words:
        reduce = w.text.lower() in FUNCTION_WORDS
        out += [strip_stress(p) + "0" if reduce and is_vowel(p) else p for p in w.phones]
    return out


def score_phones(
    rec: Recognizer,
    log_probs: np.ndarray,
    expected: list[str],
    word_final: set[int] | None = None,
) -> tuple[list[PhoneResult], dict[int, list[str]], list[str]]:
    """Core detector shared by the app and the evaluation.

    Returns per-expected-phone results, insertions keyed by the index of the
    expected phone they come *before*, and the raw heard phone sequence.
    """
    heard = rec.decode(log_probs)
    heard_phones = [h.phone for h in heard]
    steps = align(expected, heard_phones, lambda e, h: phone_matches(rec, e, h))
    aligned: list[AlignedPhone] | None = rec.force_align(log_probs, expected)

    word_final = word_final or set()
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
            prev = rec.fold(expected[next_exp - 1]) if next_exp > 0 else ""
            linking = x in neighbours  # a doubled neighbour: 'simple_app'
            bridge = HOMORGANIC_STOP.get(prev) == x  # natural stop: 'confidence' /-nts/
            if not linking and not bridge:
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
        if op == "del" and nxt and rec.fold(expected[i]) == rec.fold(expected[i + 1]):
            op = "ok"  # same sound twice across a word boundary is said once: 'students_speak'
        final_stop = i in word_final and p in STOPS
        if op == "sub" and final_stop and heard_phones[st.hyp] in STOPS:
            op = "accent"  # word-final stops are often unreleased; the recognizer mixes them up
        heard_p = heard_phones[st.hyp] if op in {"sub", "accent"} else None
        score = 0.5 * conf + (0.5 if op == "ok" else 0.0)
        if op == "accent":
            status = "accent"
        elif score >= threshold:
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
    ends, k = set(), 0
    for w in script.words:
        k += len(w.phones)
        ends.add(k - 1)
    phones, inserted, heard = score_phones(rec, log_probs, expected, ends)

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
        "practice": practice_queue(word_dicts),
        "accent": fingerprint(word_dicts),
        "heard": " ".join(ipa(p) for p in heard),
        "duration": round(len(audio) / 16_000, 2),
        "model": rec.model_id,
    }


# --------------------------------------------------------------------------
# Practice mode: after the sentence, drill each red word on its own.
# --------------------------------------------------------------------------

RED = {"wrong", "missing", "unclear"}
WORD_PAD_SECONDS = 0.5  # silence around a lone word gives the recognizer context


def problem_text(p: dict) -> str:
    """One calm, lowercase line for a red or amber sound (brand voice, docs/BRAND.md)."""
    target = f"/{p['ipa']}/"
    if p["status"] == "missing":
        return f"you skipped the {target}"
    if p["status"] == "unclear":
        return f"the {target} wasn't clear"
    return f"you said /{p['heard_ipa']}/, not {target}"


def calm_tip(tip: str) -> str:
    """'Tongue between your teeth, blow air.' -> 'tongue between your teeth, blow air'."""
    return tip.strip().rstrip(".").lower()


def practice_queue(words: list[dict]) -> list[dict]:
    """Every red word, in reading order, with the sounds to work on."""
    queue = []
    for i, w in enumerate(words):
        if w["level"] != "error":
            continue
        focus = [k for k, p in enumerate(w["phones"]) if p["status"] in RED]
        problems = [
            {"index": k, "ipa": w["phones"][k]["ipa"], "heard_ipa": w["phones"][k]["heard_ipa"],
             "status": w["phones"][k]["status"], "text": problem_text(w["phones"][k]),
             "tip": calm_tip(w["phones"][k]["tip"]), "example": w["phones"][k]["example"]}
            for k in focus
        ]
        if w["extra"]:
            problems.append({"index": None, "ipa": "".join(w["extra"]), "heard_ipa": None,
                             "status": "extra", "text": f"you added /{''.join(w['extra'])}/ before it",
                             "tip": "start right on the first sound",
                             "example": ""})
        queue.append({
            "word_index": i,
            "text": w["text"],
            "ipa": "/" + "".join(p["ipa"] for p in w["phones"]) + "/",
            "focus": focus,
            "extra": bool(w["extra"]),
            "problems": problems,
        })
    return queue


def practice_word(
    rec: Recognizer, word: str, audio: np.ndarray, focus: list[int] | None, had_extra: bool
) -> dict:
    """Judge one practice attempt of a single word.

    Only the sounds that were wrong in the sentence (``focus``) decide the
    result, so a new, unrelated slip does not block progress: that is what
    makes the drill actionable. With no focus given the whole word is judged.
    """
    pad = np.zeros(int(WORD_PAD_SECONDS * 16_000), dtype=np.float32)
    result = assess(rec, word, np.concatenate([pad, audio, pad]))
    w = result["words"][0]
    for key in ("start", "end"):  # timestamps back on the unpadded recording
        if w[key] is not None:
            w[key] = max(0.0, round(w[key] - WORD_PAD_SECONDS, 2))

    phones = w["phones"]
    if focus is None:
        judged = [k for k in range(len(phones))]
        extra_counts = True
    else:
        judged = [k for k in focus if 0 <= k < len(phones)]
        extra_counts = had_extra
        if had_extra and phones and 0 not in judged:
            judged.insert(0, 0)  # an extra vowel can also be heard as a wrong first sound
    still_red = [k for k in judged if phones[k]["status"] in RED]
    extra_left = extra_counts and bool(w["extra"])
    passed = not still_red and not extra_left
    perfect = passed and all(phones[k]["status"] == "ok" for k in judged)

    if perfect:
        message, tip = "nailed it", ""
    elif passed:
        message, tip = "clear enough", "a little accent left, that's fine"
    elif still_red:
        message, tip = problem_text(phones[still_red[0]]), calm_tip(phones[still_red[0]]["tip"])
    else:
        message, tip = f"you added /{''.join(w['extra'])}/ before it", "start right on the first sound"
    return {
        "passed": passed,
        "perfect": perfect,
        "message": message,
        "tip": tip,
        "word": w,
        "focus_status": [{"index": k, "ipa": phones[k]["ipa"], "status": phones[k]["status"],
                          "heard_ipa": phones[k]["heard_ipa"]} for k in judged],
    }
