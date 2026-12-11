"""How well does the detector agree with human experts?

Benchmark: speechocean762 (Apache-2.0). 5,000 English sentences read by 250
non-native speakers; every phoneme scored 0-2 by 5 experts (we get the mean).
We run the exact detector the app uses on a fixed random sample of the
official *test* split, using the dataset's canonical phonemes, and report:

  * mispronunciation detection: precision / recall / F1 of the phonemes we
    flag vs. the ones experts marked wrong (mean score < 1, and strict = 0);
  * AUC of our per-phoneme score (threshold-free ranking quality);
  * Pearson correlation of our scores with the experts, per phoneme and per sentence.

Usage:  python -m eval.eval_speechocean --n 300
"""

from __future__ import annotations

import argparse
import json
import random
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from huggingface_hub import hf_hub_download

from coach.audio import load_audio
from coach.phonemes import _cmu, is_vowel, strip_stress
from coach.recognizer import DEFAULT_MODEL, Recognizer, get_recognizer
from coach.scorer import FUNCTION_WORDS, error_key, score_phones

RESULTS_DIR = Path(__file__).parent


@dataclass
class Collected:
    human: np.ndarray  # mean expert score per phoneme, 0..2
    ours: np.ndarray  # our score per phoneme, 0..1
    sentence_human: np.ndarray  # expert sentence accuracy, 0..10
    sentence_ids: np.ndarray  # which sentence each phoneme belongs to
    status: np.ndarray  # the app's verdict per phoneme (ok / accent / wrong / ...)
    keys: list[str]  # 'EXPECTED>HEARD' for every phoneme, used to learn accent pairs


def load_split(split: str):
    path = hf_hub_download("mispeech/speechocean762", f"data/{split}-00000-of-00001.parquet",
                           repo_type="dataset")
    return pq.read_table(path)


def with_dictionary_stress(word: str, phones: list[str]) -> list[str]:
    """speechocean762 stress marks are unreliable (most vowels are '0').

    Take stress from CMUdict when its pronunciation has the same phonemes, so
    the evaluation sees exactly what the app sees; otherwise mark every vowel
    as stressed (no schwa leniency). Function-word vowels are reducible.
    """
    plain = [strip_stress(p) for p in phones]
    out = None
    for cand in _cmu().get(word.lower(), []):
        if [strip_stress(p) for p in cand] == plain:
            out = list(cand)
            break
    if out is None:
        out = [p + "1" if is_vowel(p) else p for p in plain]
    if word.lower() in FUNCTION_WORDS:
        out = [strip_stress(p) + "0" if is_vowel(p) else p for p in out]
    return out


def collect(rec: Recognizer, table, rows: list[int]) -> Collected:
    human, ours, sent_h, sent_ids, status, keys = [], [], [], [], [], []
    t0 = time.time()
    for k, i in enumerate(rows):
        row = table.slice(i, 1).to_pylist()[0]
        audio = load_audio(row["audio"]["bytes"])
        expected, truth, ends = [], [], set()
        for w in row["words"]:
            expected += with_dictionary_stress(w["text"], w["phones"])
            truth += w["phones-accuracy"]
            ends.add(len(expected) - 1)
        results, _, _ = score_phones(rec, rec.log_probs(audio), expected, ends)
        human += truth
        ours += [r.score for r in results]
        status += [r.status for r in results]
        keys += [error_key(e, r.heard) for e, r in zip(expected, results)]
        sent_ids += [k] * len(results)
        sent_h.append(row["accuracy"])
        if (k + 1) % 100 == 0:
            print(f"  {k + 1}/{len(rows)} sentences, {time.time() - t0:.0f}s", flush=True)
    return Collected(np.array(human), np.array(ours), np.array(sent_h), np.array(sent_ids),
                     np.array(status), keys)


def auc(scores: np.ndarray, positives: np.ndarray) -> float:
    """Probability that a mispronounced phoneme scores lower than a correct one."""
    order = np.argsort(scores, kind="mergesort")
    ranks = np.empty(len(scores))
    ranks[order] = np.arange(1, len(scores) + 1)
    for v in np.unique(scores):  # average ranks for ties
        idx = scores == v
        ranks[idx] = ranks[idx].mean()
    n_pos, n_neg = positives.sum(), (~positives).sum()
    rank_sum_neg = ranks[~positives].sum()
    return float((rank_sum_neg - n_neg * (n_neg + 1) / 2) / (n_pos * n_neg))


def prf(flagged: np.ndarray, truth: np.ndarray) -> dict:
    tp = int((flagged & truth).sum())
    fp = int((flagged & ~truth).sum())
    fn = int((~flagged & truth).sum())
    p = tp / max(tp + fp, 1)
    r = tp / max(tp + fn, 1)
    f = 2 * p * r / max(p + r, 1e-9)
    return {"precision": round(p, 3), "recall": round(r, 3), "f1": round(f, 3),
            "tp": tp, "fp": fp, "fn": fn, "base_rate": round(float(truth.mean()), 3),
            "flag_rate": round(float(flagged.mean()), 3)}


def report(c: Collected) -> dict:
    red = np.isin(c.status, ["wrong", "missing", "unclear"])  # what the app shows in red
    any_flag = c.status != "ok"  # red + amber
    wrong = c.human < 1.0  # experts on average said "wrong" (0 on their 0-2 scale)
    strict = c.human == 0.0  # all 5 experts said "wrong"
    docked = c.human < 2.0  # at least one expert heard a problem (accent or error)
    sent_ours = np.array([1 - red[c.sentence_ids == k].mean() for k in range(len(c.sentence_human))])
    return {
        "red_flags_vs_experts_wrong": prf(red, wrong),
        "red_flags_vs_all_5_experts_said_0": prf(red, strict),
        "red_or_amber_vs_any_expert_docked": prf(any_flag, docked),
        "auc_mean_below_1": round(auc(c.ours, wrong), 3),
        "pearson_phone_score": round(float(np.corrcoef(c.ours, c.human)[0, 1]), 3),
        "pearson_sentence_score": round(float(np.corrcoef(sent_ours, c.sentence_human)[0, 1]), 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=762)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    args = ap.parse_args()

    table = load_split("test")
    rows = random.Random(args.seed).sample(range(table.num_rows), args.n)
    rec = get_recognizer(args.model)
    t0 = time.time()
    c = collect(rec, table, rows)
    out = {
        "dataset": "mispeech/speechocean762 (test split)",
        "model": args.model,
        "sentences": args.n,
        "phonemes": int(len(c.human)),
        "seed": args.seed,
        **report(c),
        "seconds": round(time.time() - t0, 1),
    }
    name = "results.json" if args.model == DEFAULT_MODEL else f"results_{args.model.split('/')[-1]}.json"
    (RESULTS_DIR / name).write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
