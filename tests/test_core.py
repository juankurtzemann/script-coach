"""Fast unit tests for the pieces that do not need the neural model."""

from __future__ import annotations

import pytest

from coach.align import align, error_rate
from coach.phonemes import PHONEME_INFO, ipa, is_vowel, parse_script, strip_stress
from coach.scorer import phone_matches, weaken

CMU_PHONES = {
    "AA", "AE", "AH", "AO", "AW", "AY", "B", "CH", "D", "DH", "EH", "ER", "EY",
    "F", "G", "HH", "IH", "IY", "JH", "K", "L", "M", "N", "NG", "OW", "OY", "P",
    "R", "S", "SH", "T", "TH", "UH", "UW", "V", "W", "Y", "Z", "ZH",
}


class FakeRecognizer:
    """Stands in for the wav2vec2 recognizer: only the TIMIT-39 phone folding."""

    model_id = "fake"

    def fold(self, phone: str) -> str:
        p = strip_stress(phone)
        return {"AO": "AA", "ZH": "SH", "AX": "AH"}.get(p, p)


# ---------- alignment ----------

def ops(steps):
    return [s.op for s in steps]


def test_align_identical_is_all_ok():
    seq = ["TH", "IH", "NG", "K"]
    steps = align(seq, seq)
    assert ops(steps) == ["ok"] * 4
    assert error_rate(steps, len(seq)) == 0


def test_align_substitution_th_to_t():
    steps = align(["TH", "IH", "NG", "K"], ["T", "IH", "NG", "K"])
    assert ops(steps) == ["sub", "ok", "ok", "ok"]
    assert steps[0].exp == 0 and steps[0].hyp == 0


def test_align_deletion_of_final_consonant():
    steps = align(["TH", "IH", "NG", "K"], ["TH", "IH", "NG"])
    assert ops(steps) == ["ok", "ok", "ok", "del"]
    assert steps[-1].exp == 3 and steps[-1].hyp is None


def test_align_spanish_e_before_students_is_an_insertion():
    expected = ["S", "T", "UW", "D", "AH", "N", "T", "S"]
    heard = ["EH", "S", "T", "UW", "D", "AH", "N", "T", "S"]
    steps = align(expected, heard)
    assert steps[0].op == "ins" and steps[0].hyp == 0 and steps[0].exp is None
    assert ops(steps[1:]) == ["ok"] * len(expected)


def test_align_empty_inputs():
    assert ops(align([], ["AH"])) == ["ins"]
    assert ops(align(["AH"], [])) == ["del"]
    assert align([], []) == []


def test_align_custom_match_function():
    steps = align(["AH0"], ["IH"], match=lambda e, h: True)
    assert ops(steps) == ["ok"]


# ---------- expected pronunciations ----------

def test_parse_script_think():
    script = parse_script("I think.")
    assert [w.text for w in script.words] == ["I", "think"]
    assert script.words[1].phones == ["TH", "IH1", "NG", "K"]
    assert script.words[1].source == "cmudict"


def test_parse_script_keeps_character_offsets():
    text = "Hello, world"
    script = parse_script(text)
    for w in script.words:
        assert text[w.char_start : w.char_end] == w.text


def test_phoneme_info_covers_all_39_cmu_phones():
    assert set(PHONEME_INFO) == CMU_PHONES
    for ipa_symbol, example, tip in PHONEME_INFO.values():
        assert ipa_symbol and example and tip


def test_ipa_and_vowel_helpers():
    assert ipa("TH") == "θ"
    assert ipa("IH1") == "ɪ"
    assert is_vowel("AE1") and not is_vowel("S")


def test_weaken_marks_function_word_vowels_unstressed():
    phones = weaken(parse_script("can think"))
    can, think = phones[:3], phones[3:]
    assert [p for p in can if is_vowel(p)] == ["AE0"]
    assert think == ["TH", "IH1", "NG", "K"]  # content words keep their stress


# ---------- leniency for normal native reductions ----------

@pytest.mark.parametrize(
    "expected, heard, ok",
    [
        ("TH", "TH", True),
        ("TH", "T", False),       # the classic error stays an error
        ("DH", "D", False),
        ("V", "B", False),
        ("AH0", "IH", True),      # schwa reduction
        ("AE0", "AH", True),      # weak form: 'can' /kən/
        ("AE1", "AH", False),     # stressed vowel must be right
        ("IY1", "IH", False),     # 'sheep' vs 'ship'
        ("T", "D", True),         # American flap: 'better'
        ("AO1", "AA", True),      # TIMIT-39 folds AO into AA
    ],
)
def test_phone_matches(expected, heard, ok):
    assert phone_matches(FakeRecognizer(), expected, heard) is ok


# --- accent fingerprint -------------------------------------------------------

from coach.patterns import classify, fingerprint


def _word(text, phones, extra=()):
    return {"text": text, "extra": list(extra),
            "phones": [{"phone": p, "status": s, "heard": h} for p, s, h in phones]}


def test_classify_known_patterns():
    assert classify("TH", "T", "wrong", False) == "th_stop"
    assert classify("DH", "Z", "wrong", False) == "th_sibilant"
    assert classify("V", "B", "wrong", False) == "v_b"
    assert classify("P", None, "missing", True) == "final_drop"
    assert classify("K", "G", "wrong", False) is None


def test_fingerprint_ranks_spanish_like_errors():
    words = [
        _word("think", [("TH", "wrong", "T"), ("IH", "ok", None), ("NG", "ok", None), ("K", "ok", None)]),
        _word("three", [("TH", "wrong", "T"), ("R", "ok", None), ("IY", "ok", None)]),
        _word("students", [("S", "ok", None), ("T", "ok", None), ("UW", "ok", None)], extra=["ɛ"]),
    ]
    fp = fingerprint(words)
    assert fp[0]["count"] == 2 and "th" in fp[0]["pattern"]
    assert any("before s" in p["pattern"] for p in fp)


# --- practice queue (word-by-word drill) ---------------------------------------

from coach.scorer import practice_queue


def _ph(ipa, status="ok", heard=None):
    return {"ipa": ipa, "status": status, "heard_ipa": heard, "tip": "tip", "example": "ex"}


def test_practice_queue_only_red_words_in_order():
    words = [
        {"text": "I", "level": "ok", "extra": [], "phones": [_ph("aɪ")]},
        {"text": "think", "level": "error", "extra": [],
         "phones": [_ph("θ", "wrong", "t"), _ph("ɪ"), _ph("ŋ"), _ph("k")]},
        {"text": "this", "level": "accent", "extra": [], "phones": [_ph("ð", "accent", "d"), _ph("ɪ"), _ph("s")]},
        {"text": "students", "level": "error", "extra": ["ɛ"], "phones": [_ph("s"), _ph("t")]},
    ]
    q = practice_queue(words)
    assert [x["text"] for x in q] == ["think", "students"]
    assert q[0]["focus"] == [0] and q[0]["ipa"] == "/θɪŋk/"
    assert q[0]["problems"][0]["text"] == "you said /t/, not /θ/"
    assert q[1]["focus"] == [] and q[1]["extra"] is True
    assert q[1]["problems"][0]["status"] == "extra"


# ---------------------------------------------------------------- practice catalog
from coach.phrases import SOUNDS, catalog, personalize, recommend  # noqa: E402


def test_catalog_is_sized_for_the_model():
    c = catalog()
    assert 30 <= len(c["phrases"]) <= 40
    assert all(8 <= p["words"] <= 20 for p in c["phrases"])  # where the model is reliable
    assert all(s["count"] >= 5 for s in c["situations"])
    assert len({p["id"] for p in c["phrases"]}) == len(c["phrases"])


def test_every_hard_sound_has_sentences():
    covered = {s for p in catalog()["phrases"] for s in p["sounds"]}
    assert set(SOUNDS) <= covered


def test_recommend_targets_weak_sounds_and_skips_current_script():
    current = "I think this app can help three thousand students speak with confidence."
    recs = recommend({"s_cluster": 1.0}, exclude=current, n=3)
    assert all("s_cluster" in r["sounds"] for r in recs)
    assert all(r["text"] != current for r in recs)
    assert recs[0]["why"] == "more s + consonant"


def test_recommend_puts_chosen_situation_first():
    recs = recommend({"th": 1.0}, situation="daily", n=3)
    assert [r["situation"] for r in recs] == ["daily"] * 3


def test_personalize_reads_red_sounds_from_a_result():
    th = {"phone": "TH", "status": "wrong"}
    ok = {"phone": "IH1", "status": "ok"}
    result = {"words": [{"text": "think", "phones": [th, ok], "extra": []}],
              "accent": [{"key": "th_stop", "count": 1}]}
    out = personalize(result)
    assert out["focus_sounds"][0]["key"] == "th"
    assert len(out["next"]) == 3 and "th" in out["next"][0]["trains"]
