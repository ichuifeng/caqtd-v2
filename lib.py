"""Pure-stdlib linear algebra and statistics for QMSF.

No numpy. Everything here operates on plain Python lists / lists-of-lists.
Sizes are small by design (N assets <= 60, T <= a few thousand days), so the
quadratic implementations below are fast enough for interactive use.
"""
from __future__ import annotations

import math
from typing import Sequence

# --------------------------------------------------------------------------
# descriptives
# --------------------------------------------------------------------------


def mean(xs: Sequence[float]) -> float:
    n = len(xs)
    return sum(xs) / n if n else 0.0


def variance(xs: Sequence[float], ddof: int = 1) -> float:
    n = len(xs)
    if n - ddof <= 0:
        return 0.0
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (n - ddof)


def stdev(xs: Sequence[float], ddof: int = 1) -> float:
    return math.sqrt(max(variance(xs, ddof), 0.0))


def skewness(xs: Sequence[float]) -> float:
    n = len(xs)
    if n < 3:
        return 0.0
    m = mean(xs)
    s = stdev(xs, ddof=0)
    if s == 0:
        return 0.0
    return sum(((x - m) / s) ** 3 for x in xs) / n


def zscores(xs: Sequence[float]) -> list[float]:
    m = mean(xs)
    s = stdev(xs)
    if s == 0:
        return [0.0] * len(xs)
    return [(x - m) / s for x in xs]


def percentile_rank(history: Sequence[float], value: float) -> float:
    """Fraction of history <= value, in [0, 1]."""
    if not history:
        return 0.5
    return sum(1 for h in history if h <= value) / len(history)


def quantile(xs: Sequence[float], q: float) -> float:
    if not xs:
        return float("nan")
    s = sorted(xs)
    if q <= 0:
        return s[0]
    if q >= 1:
        return s[-1]
    pos = q * (len(s) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] * (1 - frac) + s[hi] * frac


# --------------------------------------------------------------------------
# correlation / regression
# --------------------------------------------------------------------------


def dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def corr(a: Sequence[float], b: Sequence[float]) -> float:
    n = len(a)
    if n < 3:
        return 0.0
    ma, mb = mean(a), mean(b)
    va = sum((x - ma) ** 2 for x in a)
    vb = sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return 0.0
    cov = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    return cov / math.sqrt(va * vb)


def corr_matrix(rows: Sequence[Sequence[float]]) -> list[list[float]]:
    """Correlation matrix from a list of equal-length series (rows = assets)."""
    n = len(rows)
    c = [[1.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            r = corr(rows[i], rows[j])
            c[i][j] = r
            c[j][i] = r
    return c


def ols(x: Sequence[float], y: Sequence[float]) -> dict:
    """Ordinary least squares y = a + b*x.

    Returns dict(b, a, r2, se_b, se_a, n, resid_sd).
    """
    n = len(x)
    if n < 3:
        return {"b": 0.0, "a": 0.0, "r2": 0.0, "se_b": float("inf"),
                "se_a": float("inf"), "n": n, "resid_sd": float("inf")}
    mx, my = mean(x), mean(y)
    sxx = sum((xi - mx) ** 2 for xi in x)
    if sxx == 0:
        return {"b": 0.0, "a": my, "r2": 0.0, "se_b": float("inf"),
                "se_a": float("inf"), "n": n, "resid_sd": float("inf")}
    sxy = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    b = sxy / sxx
    a = my - b * mx
    resid = [yi - (a + b * xi) for xi, yi in zip(x, y)]
    ss_res = sum(r * r for r in resid)
    ss_tot = sum((yi - my) ** 2 for yi in y)
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
    resid_sd = math.sqrt(ss_res / (n - 2)) if n > 2 else float("inf")
    se_b = resid_sd / math.sqrt(sxx) if sxx > 0 else float("inf")
    se_a = resid_sd * math.sqrt(1.0 / n + mx * mx / sxx) if sxx > 0 else float("inf")
    return {"b": b, "a": a, "r2": r2, "se_b": se_b, "se_a": se_a,
            "n": n, "resid_sd": resid_sd}


# --------------------------------------------------------------------------
# symmetric eigen-decomposition (cyclic Jacobi)
# --------------------------------------------------------------------------


def sym_eig(mat: Sequence[Sequence[float]], tol: float = 1e-12,
            max_sweeps: int = 100) -> tuple[list[float], list[list[float]]]:
    """Eigen-decomposition of a real symmetric matrix.

    Returns (eigenvalues_desc, eigenvectors_as_columns).
    Implements the classical cyclic Jacobi rotation method; numerically stable
    for the small positive-semidefinite matrices QMSF uses.
    """
    n = len(mat)
    if n == 0:
        return [], []
    a = [list(row) for row in mat]
    v = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]

    for _ in range(max_sweeps):
        off = sum(a[i][j] * a[i][j] for i in range(n) for j in range(i + 1, n))
        if off < tol:
            break
        for p in range(n - 1):
            for q in range(p + 1, n):
                apq = a[p][q]
                if abs(apq) < 1e-18:
                    continue
                theta = (a[q][q] - a[p][p]) / (2.0 * apq)
                t = math.copysign(1.0, theta) / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(n):
                    akp, akq = a[k][p], a[k][q]
                    a[k][p] = c * akp - s * akq
                    a[k][q] = s * akp + c * akq
                for k in range(n):
                    apk, aqk = a[p][k], a[q][k]
                    a[p][k] = c * apk - s * aqk
                    a[q][k] = s * apk + c * aqk
                for k in range(n):
                    vkp, vkq = v[k][p], v[k][q]
                    v[k][p] = c * vkp - s * vkq
                    v[k][q] = s * vkp + c * vkq

    evals = [a[i][i] for i in range(n)]
    order = sorted(range(n), key=lambda i: -evals[i])
    vals = [evals[i] for i in order]
    vecs = [[v[r][i] for i in order] for r in range(n)]  # columns reordered
    return vals, vecs


def mat_vec(mat: Sequence[Sequence[float]], vec: Sequence[float]) -> list[float]:
    return [dot(row, vec) for row in mat]


def outer(u: Sequence[float], v: Sequence[float]) -> list[list[float]]:
    return [[ui * vj for vj in v] for ui in u]


def add(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]],
        alpha: float = 1.0) -> list[list[float]]:
    return [[ai + alpha * bi for ai, bi in zip(ra, rb)] for ra, rb in zip(a, b)]


def identity(n: int) -> list[list[float]]:
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


# --------------------------------------------------------------------------
# classification helper (rank-based AUC, no dependencies)
# --------------------------------------------------------------------------


def auc(scores: Sequence[float], labels: Sequence[int]) -> float:
    """Probability that a positive-labelled item scores above a negative one.

    Ties handled with average ranks. Implemented via rank sums (Mann-Whitney U).
    """
    pairs = sorted(zip(scores, labels), key=lambda t: t[0])
    n = len(pairs)
    if n == 0:
        return float("nan")
    ranks = [0.0] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and pairs[j + 1][0] == pairs[i][0]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[k] = avg
        i = j + 1
    n_pos = sum(labels)
    n_neg = n - n_pos
    if n_pos == 0 or n_neg == 0:
        return float("nan")
    rank_sum_pos = sum(r for r, (_, y) in zip(ranks, pairs) if y == 1)
    u = rank_sum_pos - n_pos * (n_pos + 1) / 2.0
    return u / (n_pos * n_neg)
