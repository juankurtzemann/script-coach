"""Word-level agreement with experts on speechocean762 test (same 300 sentences, seed 762),
with the app's exact detector and calibration. A word is flagged when any of its sounds is
red (wrong/missing/unclear) or the app heard an extra sound inserted inside it.
Usage: python -m eval.word_level [model_id]
"""
from __future__ import annotations
import json, random, sys
from pathlib import Path
import numpy as np
from coach.audio import load_audio
from coach.recognizer import DEFAULT_MODEL, get_recognizer
from coach.scorer import score_phones
from .eval_speechocean import load_split, with_dictionary_stress, prf

RED = {"wrong", "missing", "unclear"}
MODEL = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
rec = get_recognizer(MODEL)
table = load_split("test")
rows = random.Random(762).sample(range(table.num_rows), 300)
W = {"flag": [], "flag_noins": [], "minh": [], "wacc": [], "sent": []}
S = {"flag": [], "acc": []}
for k, i in enumerate(rows):
    row = table.slice(i, 1).to_pylist()[0]
    audio = load_audio(row["audio"]["bytes"])
    expected, spans, ends = [], [], set()
    for w in row["words"]:
        a = len(expected)
        expected += with_dictionary_stress(w["text"], w["phones"])
        spans.append((a, len(expected), w))
        ends.add(len(expected) - 1)
    res, ins, _ = score_phones(rec, rec.log_probs(audio), expected, ends)
    for a, b, w in spans:
        red = any(r.status in RED for r in res[a:b])
        extra = any(j in ins for j in range(a + 1, b))  # inserted strictly inside the word
        W["flag"].append(red or extra); W["flag_noins"].append(red)
        W["minh"].append(min(w["phones-accuracy"])); W["wacc"].append(w["accuracy"]); W["sent"].append(k)
    S["acc"].append(row["accuracy"])
W = {k: np.array(v) for k, v in W.items()}
out = {}
for fl in ("flag_noins", "flag"):
    f = W[fl]
    out[fl] = {
        "word_any_sound_mean_below_1": prf(f, W["minh"] < 1.0),
        "word_any_sound_all5_said_0": prf(f, W["minh"] == 0.0),
        "word_score_below_5_of_10": prf(f, W["wacc"] < 5),
        "word_score_below_7_of_10": prf(f, W["wacc"] < 7),
        "word_score_le_2_of_10": prf(f, W["wacc"] <= 2),
    }
out["words"] = int(len(W["flag"]))
out["model"] = MODEL
Path(__file__).with_name("word_level_results.json" if MODEL == DEFAULT_MODEL else f"word_level_results_{MODEL.split('/')[-1]}.json").write_text(json.dumps(out, indent=2))
for fl in ("flag_noins", "flag"):
    for k, m in out[fl].items():
        print(fl, k, "R", m["recall"], "P", m["precision"], "flagged", m["flag_rate"], "base", m["base_rate"], "tp", m["tp"], "fn", m["fn"])
print("words", out["words"])
