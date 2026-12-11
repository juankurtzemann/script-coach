"""Edit-distance alignment between the phonemes we expected and the ones we heard.

The result tells, for every expected phoneme, whether it was said correctly,
replaced by another sound, or dropped, plus any extra sounds that were
inserted (e.g. the Spanish-speaker 'e' before 'students').
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Literal, Sequence

Op = Literal["ok", "sub", "del", "ins"]


@dataclass(frozen=True)
class Step:
    op: Op
    exp: int | None  # index into expected (None for insertions)
    hyp: int | None  # index into heard (None for deletions)


def _default_match(expected: str, heard: str) -> bool:
    return expected == heard


def align(
    expected: Sequence[str],
    heard: Sequence[str],
    match: Callable[[str, str], bool] = _default_match,
) -> list[Step]:
    """Levenshtein alignment with backtrace (substitution = insertion = deletion = 1).

    Ties prefer a match/substitution over an insertion+deletion pair, so a
    wrong sound shows up as "you said X instead of Y".
    """
    n, m = len(expected), len(heard)
    cost = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0] = i
    for j in range(1, m + 1):
        cost[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            diag = cost[i - 1][j - 1] + (0 if match(expected[i - 1], heard[j - 1]) else 1)
            cost[i][j] = min(diag, cost[i - 1][j] + 1, cost[i][j - 1] + 1)

    steps: list[Step] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            same = match(expected[i - 1], heard[j - 1])
            if cost[i][j] == cost[i - 1][j - 1] + (0 if same else 1):
                steps.append(Step("ok" if same else "sub", i - 1, j - 1))
                i, j = i - 1, j - 1
                continue
        if i > 0 and cost[i][j] == cost[i - 1][j] + 1:
            steps.append(Step("del", i - 1, None))
            i -= 1
        else:
            steps.append(Step("ins", None, j - 1))
            j -= 1
    steps.reverse()
    return steps


def error_rate(steps: Sequence[Step], n_expected: int) -> float:
    errors = sum(1 for s in steps if s.op != "ok")
    return errors / max(n_expected, 1)
