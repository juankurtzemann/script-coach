"""Expected pronunciations: text -> words -> ARPAbet phonemes.

Uses the CMU Pronouncing Dictionary first and falls back to a neural
grapheme-to-phoneme model (g2p_en) for words that are not in it
(names, slang, brand names).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import cmudict

WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")

# ARPAbet -> IPA, a learner-friendly example word and a one-line tip.
PHONEME_INFO: dict[str, tuple[str, str, str]] = {
    "AA": ("ɑ", "father", "Open your mouth wide, tongue low and back: 'ah'."),
    "AE": ("æ", "cat", "Smile and drop your jaw: between 'e' and 'a'. Not 'e' as in 'bed'."),
    "AH": ("ʌ", "cup", "Short, relaxed 'uh'. Jaw half open, no lip rounding."),
    "AO": ("ɔ", "thought", "Round your lips slightly: 'aw'."),
    "AW": ("aʊ", "now", "Glide from 'ah' to 'oo': 'ow'."),
    "AY": ("aɪ", "my", "Glide from 'ah' to 'ee': 'eye'."),
    "B": ("b", "bat", "Close both lips fully, then release with voice. Not 'v'."),
    "CH": ("tʃ", "chair", "Start with 't', release into 'sh'. Not plain 'sh'."),
    "D": ("d", "day", "Tongue tip on the ridge behind your teeth, with voice."),
    "DH": ("ð", "this", "Tongue between your teeth, with voice (buzz). Not 'd'."),
    "EH": ("ɛ", "bed", "Short 'e', jaw half open."),
    "ER": ("ɝ", "bird", "Curl the tongue back, lips slightly round: American 'r' vowel."),
    "EY": ("eɪ", "day", "Glide from 'e' to 'ee': 'ay'."),
    "F": ("f", "fun", "Top teeth on your bottom lip, blow air."),
    "G": ("ɡ", "go", "Back of the tongue up, release with voice."),
    "HH": ("h", "hat", "Soft breath from the throat. Not the Spanish 'j' scrape."),
    "IH": ("ɪ", "sit", "Short, relaxed 'i'. Shorter and lower than 'ee' in 'seat'."),
    "IY": ("i", "see", "Long 'ee', spread your lips."),
    "JH": ("dʒ", "job", "Like 'ch' but with voice: 'dj'. Not 'y'."),
    "K": ("k", "cat", "Back of the tongue up, release a puff of air."),
    "L": ("l", "let", "Tongue tip up on the ridge behind your teeth."),
    "M": ("m", "man", "Lips closed, hum."),
    "N": ("n", "no", "Tongue tip on the ridge, air through your nose."),
    "NG": ("ŋ", "sing", "Back of the tongue up, air through your nose. No 'g' at the end."),
    "OW": ("oʊ", "go", "Glide from 'o' to 'oo', rounding your lips."),
    "OY": ("ɔɪ", "boy", "Glide from 'aw' to 'ee'."),
    "P": ("p", "pen", "Close your lips and release a puff of air."),
    "R": ("ɹ", "red", "Curl the tongue back without touching anything. No tap or trill."),
    "S": ("s", "see", "Hiss with the tongue near the ridge. No 'e' before it."),
    "SH": ("ʃ", "she", "Round your lips and push air: 'shh'."),
    "T": ("t", "top", "Tongue tip on the ridge, release a puff of air."),
    "TH": ("θ", "think", "Tongue between your teeth, blow air. Not 't', 's' or 'f'."),
    "UH": ("ʊ", "book", "Short, relaxed 'u', lips slightly round."),
    "UW": ("u", "food", "Long 'oo', round your lips."),
    "V": ("v", "very", "Top teeth on your bottom lip, with voice. Not 'b'."),
    "W": ("w", "we", "Round your lips tight, then open."),
    "Y": ("j", "yes", "Tongue high like 'ee', then glide. Not 'j' as in 'job'."),
    "Z": ("z", "zoo", "Like 's' but with voice: buzz."),
    "ZH": ("ʒ", "vision", "Like 'sh' but with voice."),
}


def strip_stress(phone: str) -> str:
    """'IH1' -> 'IH'."""
    return phone.rstrip("012")


def is_vowel(phone: str) -> bool:
    return strip_stress(phone) in {
        "AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY",
        "IH", "IY", "OW", "OY", "UH", "UW",
    }


def ipa(phone: str) -> str:
    return PHONEME_INFO.get(strip_stress(phone), (phone.lower(), "", ""))[0]


@dataclass
class Word:
    text: str
    phones: list[str]  # ARPAbet with stress digits, e.g. ["TH", "IH1", "NG", "K"]
    char_start: int = 0
    char_end: int = 0
    source: str = "cmudict"


@dataclass
class Script:
    text: str
    words: list[Word] = field(default_factory=list)

    @property
    def phones(self) -> list[str]:
        return [p for w in self.words for p in w.phones]


@lru_cache(maxsize=1)
def _cmu() -> dict[str, list[list[str]]]:
    return cmudict.dict()


@lru_cache(maxsize=1)
def _g2p():
    from g2p_en import G2p  # lazy: loads a small neural net + nltk data

    return G2p()


@lru_cache(maxsize=4096)
def pronounce(word: str) -> tuple[tuple[str, ...], str]:
    """Most common dictionary pronunciation, or a g2p guess for unknown words."""
    key = word.lower()
    entries = _cmu().get(key)
    if entries:
        return tuple(entries[0]), "cmudict"
    if "'" in key:  # e.g. "students'" -> "students"
        base = key.replace("'", "")
        entries = _cmu().get(base)
        if entries:
            return tuple(entries[0]), "cmudict"
    guess = [p for p in _g2p()(word) if p and p[0].isalpha() and p != " "]
    return tuple(guess), "g2p"


def parse_script(text: str) -> Script:
    script = Script(text=text)
    for m in WORD_RE.finditer(text):
        phones, source = pronounce(m.group(0))
        if phones:
            script.words.append(
                Word(m.group(0), list(phones), m.start(), m.end(), source)
            )
    return script
