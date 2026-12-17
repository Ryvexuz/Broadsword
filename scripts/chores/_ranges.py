"""Deterministic 95% ranges for the small samples agent-job reports see. Standard library only."""
from __future__ import annotations

from collections.abc import Callable, Sequence
from math import ceil, comb, floor, sqrt
import random
from typing import Any

# Below this many values a distribution-free 95% range for a median does not exist
# (with 5 values, min..max covers the median only 93.75% of the time).
SMALL = 6
Z = 1.959963984540054  # two-sided 95%
SEED = 20261216        # fixed so the same ledger gives the same report
RESAMPLES = 2000

Range = tuple[float, float]


def median_range(values: Sequence[float]) -> Range | None:
    """Order-statistic 95% range for the median: [x(r), x(n+1-r)] with the largest r whose
    two tails each hold at most 2.5% of Binomial(n, 1/2). None below SMALL values."""
    xs = sorted(values)
    n = len(xs)
    total, tail, r = 2 ** n, 0, 0
    while r < n and (tail + comb(n, r)) * 40 <= total:  # P(X <= r) <= 0.025
        tail += comb(n, r)
        r += 1
    return (xs[r - 1], xs[n - r]) if r else None


def wilson(successes: int, n: int) -> Range | None:
    """Wilson score 95% interval for a success rate."""
    if n <= 0:
        return None
    p, z2 = successes / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def rate_difference(s1: int, n1: int, s2: int, n2: int) -> Range | None:
    """Newcombe's hybrid score 95% interval for p1 - p2, built from the two Wilson intervals."""
    first, second = wilson(s1, n1), wilson(s2, n2)
    if first is None or second is None:
        return None
    p1, p2 = s1 / n1, s2 / n2
    d = p1 - p2
    return (d - sqrt((p1 - first[0]) ** 2 + (second[1] - p2) ** 2),
            d + sqrt((first[1] - p1) ** 2 + (p2 - second[0]) ** 2))


def bootstrap(stat: Callable[..., float | None], *samples: Sequence[Any]) -> Range | None:
    """Percentile 95% range of stat over resamples of each sample with replacement, from a
    fixed seed. None when a sample has fewer than SMALL items or stat is undefined on a resample."""
    if any(len(s) < SMALL for s in samples):
        return None
    rng = random.Random(SEED)
    values = []
    for _ in range(RESAMPLES):
        value = stat(*(rng.choices(s, k=len(s)) for s in samples))
        if value is None:
            return None
        values.append(value)
    values.sort()
    last = len(values) - 1
    return values[floor(0.025 * last)], values[ceil(0.975 * last)]
