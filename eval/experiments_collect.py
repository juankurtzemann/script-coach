"""Collect raw per-phoneme detector outputs (no threshold, no accent pairs) for
speechocean762 train (seed 1, 600, as calibrate.py) and test (seed 762, 300, as
eval_speechocean.py), so threshold variants can be tuned on train and measured
on test without re-running the model.

Usage:  python -m eval.experiments_collect [--model ...]
"""

from __future__ import annotations

import argparse
import random
from pathlib import Path

import numpy as np

import coach.scorer as scorer
from coach.recognizer import DEFAULT_MODEL, get_recognizer

from .eval_speechocean import collect, load_split

OUT = Path(__file__).parent / "_exp"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()
    # raw verdicts: everything not 'ok' by op gets a status; no accent pairs
    scorer.flag_threshold = lambda model_id: 1.01
    scorer.accent_pairs = lambda model_id: set()
    rec = get_recognizer(args.model)
    OUT.mkdir(exist_ok=True)
    tag = args.model.split("/")[-1]
    for split, n, seed in (("train", 600, 1), ("test", 300, 762)):
        table = load_split(split)
        rows = random.Random(seed).sample(range(table.num_rows), n)
        c = collect(rec, table, rows)
        phones = [k.split(">")[0] for k in c.keys]
        np.savez(OUT / f"{tag}_{split}.npz", human=c.human, score=c.ours, status=c.status,
                 keys=np.array(c.keys), phones=np.array(phones), sid=c.sentence_ids)
        print(split, len(c.human), flush=True)


if __name__ == "__main__":
    main()
