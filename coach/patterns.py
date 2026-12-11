"""Accent fingerprint: group the detected errors into well-known L1 transfer patterns.

We do not claim to guess where someone is from. We name the *patterns* in
their errors and say which speaker groups commonly show them (from the L2
phonology literature, e.g. Swan & Smith, "Learner English", 2001).
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Pattern:
    key: str
    label: str
    common_in: str


PATTERNS = {
    "th_stop": Pattern("th_stop", "'th' said as t/d (think → tink, this → dis)",
                       "Spanish, Portuguese, Hindi, Italian, Russian"),
    "th_sibilant": Pattern("th_sibilant", "'th' said as s/z/f (think → sink)",
                           "Mandarin, French, German, Japanese"),
    "s_epenthesis": Pattern("s_epenthesis", "extra vowel before s + consonant (students → estudents)",
                            "Spanish, Portuguese, Persian, Arabic"),
    "v_b": Pattern("v_b", "'v' said as b (very → berry)", "Spanish, Japanese, Korean"),
    "v_w": Pattern("v_w", "'v' and 'w' swapped (very → wery)", "Hindi, German, Mandarin"),
    "z_s": Pattern("z_s", "'z' said as s (is → iss)", "Spanish, German, Mandarin, Portuguese"),
    "ih_iy": Pattern("ih_iy", "short 'i' said long (ship → sheep)",
                     "Spanish, Portuguese, Italian, French, Arabic"),
    "r_l": Pattern("r_l", "'r' and 'l' swapped (right → light)", "Japanese, Korean, Mandarin"),
    "sh_ch": Pattern("sh_ch", "'sh' and 'ch' swapped (share → chair)", "Spanish, French"),
    "jh_y": Pattern("jh_y", "'j' said as y (job → yob)", "Spanish, Scandinavian, German"),
    "final_drop": Pattern("final_drop", "final consonants dropped (help → hel)",
                          "Mandarin, Vietnamese, Thai, Cantonese"),
    "h_drop": Pattern("h_drop", "'h' dropped (help → elp)", "French, Italian, Portuguese"),
}


def classify(expected: str, heard: str | None, status: str, word_final: bool) -> str | None:
    """Map one phoneme error to a pattern key (or None)."""
    if status == "missing":
        if expected == "HH":
            return "h_drop"
        if word_final and expected not in {"R"}:
            return "final_drop"
        return None
    pair = (expected, heard)
    if expected in {"TH", "DH"} and heard in {"T", "D"}:
        return "th_stop"
    if expected in {"TH", "DH"} and heard in {"S", "Z", "F", "V"}:
        return "th_sibilant"
    if pair == ("V", "B"):
        return "v_b"
    if pair in {("V", "W"), ("W", "V")}:
        return "v_w"
    if pair == ("Z", "S"):
        return "z_s"
    if pair == ("IH", "IY"):
        return "ih_iy"
    if pair in {("R", "L"), ("L", "R")}:
        return "r_l"
    if pair in {("SH", "CH"), ("CH", "SH")}:
        return "sh_ch"
    if pair in {("JH", "Y"), ("JH", "ZH")}:
        return "jh_y"
    return None


def fingerprint(words: list[dict]) -> list[dict]:
    """Ranked accent patterns found in an assess() result's words."""
    counts: Counter[str] = Counter()
    examples: dict[str, str] = {}
    for w in words:
        phones = w["phones"]
        if w["extra"] and phones and phones[0]["phone"] == "S" and len(phones) > 1 \
                and phones[1]["phone"] in {"T", "P", "K", "M", "N", "L", "W"}:
            counts["s_epenthesis"] += 1
            examples.setdefault("s_epenthesis", w["text"])
        for k, p in enumerate(phones):
            if p["status"] == "ok":
                continue
            key = classify(p["phone"], p["heard"], p["status"], k == len(phones) - 1)
            if key:
                counts[key] += 1
                examples.setdefault(key, w["text"])
    return [
        {"key": k, "pattern": PATTERNS[k].label, "common_in": PATTERNS[k].common_in,
         "count": n, "example": examples[k]}
        for k, n in counts.most_common()
    ]
