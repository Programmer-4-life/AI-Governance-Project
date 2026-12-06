"""Small-sample statistics from section 7.6: Wilson/bootstrap CIs, kappa, Spearman,
permutation tests with Holm-Bonferroni correction."""
from __future__ import annotations

import math
import random
from typing import Callable, Sequence


def wilson_ci(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def bootstrap_ci(data: Sequence, stat: Callable, n_boot: int = 1000, seed: int = 0,
                 alpha: float = 0.05) -> tuple[float, float]:
    """Percentile bootstrap CI. Resamples where the statistic is undefined (NaN) are dropped."""
    rng = random.Random(seed)
    data = list(data)
    vals = sorted(v for v in (stat([data[rng.randrange(len(data))] for _ in data])
                              for _ in range(n_boot)) if v == v)
    if len(vals) < 20:
        return (float("nan"), float("nan"))
    return (vals[int(alpha / 2 * len(vals))], vals[int((1 - alpha / 2) * len(vals)) - 1])


def cohens_kappa(a: Sequence, b: Sequence) -> float:
    """Cohen's kappa. Returns NaN when it is undefined: no data, or chance agreement is 1
    (both raters used a single identical category for every item - 0/0, not "perfect")."""
    n = len(a)
    if n == 0:
        return float("nan")
    cats = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((sum(x == c for x in a) / n) * (sum(y == c for y in b) / n) for c in cats)
    return float("nan") if pe >= 1 - 1e-12 else (po - pe) / (1 - pe)


def percent_agreement(a: Sequence, b: Sequence) -> float:
    return sum(x == y for x, y in zip(a, b)) / len(a) if len(a) else float("nan")


def gwet_ac1(a: Sequence, b: Sequence) -> float:
    """Gwet's AC1: agreement coefficient that stays stable when one category dominates (the
    'kappa paradox': high raw agreement but low kappa). Reported next to kappa, not instead of it."""
    n = len(a)
    if n == 0:
        return float("nan")
    cats = sorted(set(a) | set(b))
    po = percent_agreement(a, b)
    if len(cats) < 2:
        return 1.0 if po == 1 else float("nan")
    pi = [(sum(x == c for x in a) + sum(y == c for y in b)) / (2 * n) for c in cats]
    pe = sum(p * (1 - p) for p in pi) / (len(cats) - 1)
    return (po - pe) / (1 - pe)


def _ranks(x: Sequence[float]) -> list[float]:
    order = sorted(range(len(x)), key=lambda i: x[i])
    ranks = [0.0] * len(x)
    i = 0
    while i < len(x):
        j = i
        while j + 1 < len(x) and x[order[j + 1]] == x[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def spearman(a: Sequence[float], b: Sequence[float]) -> float:
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return num / den if den else float("nan")


def permutation_test(a: Sequence[float], b: Sequence[float], n_perm: int = 5000,
                     seed: int = 0) -> tuple[float, float]:
    """Two-sided permutation test on the difference of means. Returns (diff, p)."""
    rng = random.Random(seed)
    obs = sum(a) / len(a) - sum(b) / len(b)
    pool, na = list(a) + list(b), len(a)
    extreme = 0
    for _ in range(n_perm):
        rng.shuffle(pool)
        d = sum(pool[:na]) / na - sum(pool[na:]) / (len(pool) - na)
        extreme += abs(d) >= abs(obs) - 1e-12
    return obs, (extreme + 1) / (n_perm + 1)


def holm(pvals: Sequence[float]) -> list[float]:
    m = len(pvals)
    order = sorted(range(m), key=lambda i: pvals[i])
    adj, running = [0.0] * m, 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        adj[i] = running
    return adj


def psi(reference: Sequence[float], current: Sequence[float], bins: int = 10) -> float:
    lo, hi = min(reference), max(reference)
    if hi == lo:
        return 0.0
    edges = [lo + (hi - lo) * i / bins for i in range(1, bins)]

    def dist(xs):
        counts = [0] * bins
        for x in xs:
            counts[sum(x > e for e in edges)] += 1
        return [max(c / len(xs), 1e-4) for c in counts]

    r, c = dist(reference), dist(current)
    return sum((ci - ri) * math.log(ci / ri) for ri, ci in zip(r, c))
