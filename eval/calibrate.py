"""Pick the flag threshold on the speechocean762 TRAIN split (test stays untouched).

We maximise F-0.5 (precision counts double): a coach that cries wolf on every
other sound gets ignored, so a flag should usually be right.

Usage:  python -m eval.calibrate --n 600
"""

from __future__ import annotations

import argparse
import json
import random

import numpy as np

from coach.recognizer import DEFAULT_MODEL, get_recognizer
from coach.scorer import CALIBRATION

from .eval_speechocean import collect, load_split, prf


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    table = load_split("train")
    rows = random.Random(args.seed).sample(range(table.num_rows), args.n)
    c = collect(get_recognizer(args.model), table, rows)
    wrong = c.human < 1.0

    best = None
    for t in np.round(np.arange(0.02, 0.76, 0.02), 2):
        m = prf(c.ours < t, wrong)
        p, r = m["precision"], m["recall"]
        f05 = 1.25 * p * r / max(0.25 * p + r, 1e-9)
        print(f"flag_below={t:.2f}  precision={p:.3f} recall={r:.3f} flags={m['flag_rate']:.3f} F0.5={f05:.3f}")
        if best is None or f05 > best[1]:
            best = (float(t), f05, m)

    t, f05, m = best

    # Accent pairs: flagged substitutions that experts call "wrong" in < 15% of cases.
    flagged = c.ours < t
    stats: dict[str, list[int]] = {}
    for key, f, w in zip(c.keys, flagged, wrong):
        if f and not key.endswith(">-"):
            n_w = stats.setdefault(key, [0, 0])
            n_w[0] += 1
            n_w[1] += int(w)
    accent = sorted(k for k, (n, w) in stats.items() if n >= 5 and w / n < 0.15)
    print(f"accent pairs ({len(accent)}): {accent}")
    per_model = json.loads(CALIBRATION.read_text()) if CALIBRATION.exists() else {}
    per_model[args.model] = {
        "flag_below": t, "objective": "F0.5 vs experts (mean phone score < 1)",
        "split": "train", "sentences": args.n, "seed": args.seed, "model": args.model,
        "train_metrics": m, "train_f05": round(f05, 3),
        "accent_pairs": accent,
        "accent_rule": "flagged substitution seen >= 5 times on train, experts said wrong < 15%",
    }
    CALIBRATION.write_text(json.dumps(per_model, indent=2))
    print(f"\nchosen flag_below={t} -> coach/{CALIBRATION.name}")


if __name__ == "__main__":
    main()
