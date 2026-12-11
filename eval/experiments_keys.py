"""Option 4: more accent pairs, chosen greedily on TRAIN with a recall budget.

A red substitution/deletion key (EXPECTED>HEARD) with low precision on train becomes
amber, lowest precision first, while train recall drops <= BUDGET. Test is only read
with --test, once, for the chosen set.
"""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
from .eval_speechocean import prf
from .experiments import load, L2

BUDGET = float(sys.argv[sys.argv.index("--budget") + 1]) if "--budget" in sys.argv else 0.008
MIN_N = 8
a = load(L2, "train", f"mrrubino/{L2}")
red = a["cand"].copy()
n_pos = a["wrong"].sum()
cnt, tp = Counter(), Counter()
for k, r, w in zip(a["keys"], red, a["wrong"]):
    if r:
        cnt[k] += 1; tp[k] += int(w)
order = sorted((k for k in cnt if cnt[k] >= MIN_N), key=lambda k: tp[k] / cnt[k])
lost, extra = 0, []
for k in order:
    if (lost + tp[k]) / n_pos > BUDGET:
        continue
    if tp[k] / cnt[k] >= 0.20:
        break
    lost += tp[k]; extra.append(str(k))
newred = red & ~np.isin(a["keys"], extra)
print("budget", BUDGET, "extra amber keys", len(extra), extra)
print("train today", prf(red, a["wrong"]))
print("train new  ", prf(newred, a["wrong"]))
out = {"budget": BUDGET, "min_n": MIN_N, "extra_accent_pairs": extra}
if "--test" in sys.argv:
    x = load(L2, "test", f"mrrubino/{L2}")
    nr = x["cand"] & ~np.isin(x["keys"], extra)
    for lab, truth in (("any_expert", x["wrong"]), ("all_5", x["human"] == 0.0)):
        out[f"test_today_{lab}"] = prf(x["cand"], truth)
        out[f"test_new_{lab}"] = prf(nr, truth)
        print("test", lab, "today", out[f"test_today_{lab}"]); print("test", lab, "new  ", out[f"test_new_{lab}"])
Path(__file__).with_name(f"experiments_keys_{BUDGET}.json").write_text(json.dumps(out, indent=2))
