"""Threshold variants for the red flag, tuned on TRAIN only, measured once on TEST.

Needs eval/_exp/*.npz from `python -m eval.experiments_collect`.
Usage:  python -m eval.experiments            (train tuning only)
        python -m eval.experiments --test     (one measurement per candidate on test)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from .eval_speechocean import prf

EXP = Path(__file__).parent / "_exp"  # written by experiments_collect (not committed)
CAL = json.loads((Path(__file__).parents[1] / "coach" / "calibration.json").read_text())
L2 = "wav2vec2-large-xlsr-53-l2-arctic-phoneme"
BASE = "wav2vec2-base-timit-phoneme-arpa-39"
GRID = np.array([0.0, 0.001, 0.002, 0.004, 0.006, 0.008, 0.01, 0.0125, 0.015, 0.0175, 0.02,
                 0.025, 0.03, 0.04, 0.05, 0.075, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5])


def load(tag: str, split: str, model: str) -> dict:
    d = dict(np.load(EXP / f"{tag}_{split}.npz", allow_pickle=False))
    amber = set(CAL[model]["accent_pairs"])
    d["cand"] = np.isin(d["status"], ["wrong", "missing"]) & ~np.isin(d["keys"], list(amber))
    d["wrong"] = d["human"] < 1.0
    return d


def f05(m: dict) -> float:
    p, r = m["precision"], m["recall"]
    return 1.25 * p * r / max(0.25 * p + r, 1e-9)


def red(d: dict, t) -> np.ndarray:
    return d["cand"] & (d["score"] < t)


def per_phone(d: dict, t_global: float, min_n: int = 40, passes: int = 3) -> dict[str, float]:
    """Coordinate ascent on global train F0.5, one threshold per expected phone."""
    th = {p: t_global for p in np.unique(d["phones"])}
    counts = {p: int((d["phones"] == p).sum()) for p in th}
    for _ in range(passes):
        for p in sorted(th, key=lambda q: -counts[q]):
            if counts[p] < min_n:
                continue
            best = (f05(prf(red(d, vec(d, th)), d["wrong"])), th[p])
            for t in GRID:
                th[p] = float(t)
                s = f05(prf(red(d, vec(d, th)), d["wrong"]))
                if s > best[0] + 1e-6:
                    best = (s, float(t))
            th[p] = best[1]
    return th


def vec(d: dict, th: dict[str, float]) -> np.ndarray:
    return np.array([th[p] for p in d["phones"]])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    models = {"l2": f"mrrubino/{L2}", "base": f"mostafaashahin/{BASE}"}
    tr = {k: load(t, "train", m) for (k, m), t in zip(models.items(), (L2, BASE))
          if (EXP / f"{t}_train.npz").exists()}
    te = {k: load(t, "test", m) for (k, m), t in zip(models.items(), (L2, BASE))
          if (EXP / f"{t}_test.npz").exists()}
    a = tr["l2"]
    cands: dict[str, callable] = {}
    cands["today (t=0.02)"] = lambda d, b=None: red(d, 0.02)
    rows = []
    for t in GRID:
        m = prf(red(a, t), a["wrong"])
        rows.append((t, f05(m), m))
        print(f"train global t={t:<6} P={m['precision']:.3f} R={m['recall']:.3f} flag={m['flag_rate']:.3f} F0.5={f05(m):.3f}")
    tg = max(rows, key=lambda r: r[1])[0]
    print("best global on train:", tg)
    cands[f"global t={tg}"] = lambda d, b=None, t=tg: red(d, t)
    th = per_phone(a, 0.02)
    changed = {p: t for p, t in th.items() if t != 0.02}
    print("per-phone changed on train:", changed)
    mtr = prf(red(a, vec(a, th)), a["wrong"])
    print("per-phone train:", mtr, round(f05(mtr), 3))
    cands["per-phone"] = lambda d, b=None, th=th: red(d, vec(d, th))
    if "base" in tr:
        b = tr["base"]
        assert len(b["human"]) == len(a["human"])
        tb = CAL[models["base"]]["flag_below"]
        for name, fn in {
            "AND both red": lambda d, e: red(d, 0.02) & red(e, tb),
            "l2 red, base not ok": lambda d, e: red(d, 0.02) & (e["status"] != "unclear"),
        }.items():
            m = prf(fn(a, b), a["wrong"])
            print(f"train {name}: P={m['precision']:.3f} R={m['recall']:.3f} flag={m['flag_rate']:.3f} F0.5={f05(m):.3f}")
            cands[name] = fn
        # average score (mismatch -> 0.5*conf, match -> 0.5+0.5conf) tuned on train
        best = None
        for t in np.arange(0.02, 0.76, 0.02):
            m = prf(a["cand"] & ((a["score"] + b["score"]) / 2 < t), a["wrong"])
            if best is None or f05(m) > best[0]:
                best = (f05(m), float(round(t, 2)), m)
        print("train avg-score best:", best)
        cands[f"avg score t={best[1]}"] = lambda d, e, t=best[1]: d["cand"] & ((d["score"] + e["score"]) / 2 < t)
    out = {"train": {}, "test": {}}
    for name, fn in cands.items():
        out["train"][name] = prf(fn(a, tr.get("base")), a["wrong"])
    if args.test:
        x = te["l2"]
        for name, fn in cands.items():
            out["test"][name] = {"any_expert": prf(fn(x, te.get("base")), x["wrong"]),
                                 "all_5": prf(fn(x, te.get("base")), x["human"] == 0.0)}
    (Path(__file__).parent / "experiments_results.json").write_text(json.dumps(
        {"per_phone_thresholds": th, **out}, indent=2))
    for split in ("train", "test"):
        for name, m in out[split].items():
            m = m.get("any_expert", m)
            print(f"{split:5} {name:22} R={m['recall']:.3f} P={m['precision']:.3f} flags={m['flag_rate']:.3f} tp={m['tp']} fp={m['fp']}")


if __name__ == "__main__":
    main()
