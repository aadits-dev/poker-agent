"""Statistics for the evaluation: Wilson interval, paired bootstrap, latency summary."""
import math
import random


def wilson(k, n, z=1.96):
    """95% Wilson score interval for k successes in n trials. Returns (low, high) as fractions."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    center = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, center - half), min(1.0, center + half))


def paired_bootstrap(a, b, reps=10000, seed=1990):
    """a, b: lists of 0/1 results for the same cases (same order). Resamples whole case pairs.
    Returns (mean difference a-b, low, high) for a 95% interval."""
    assert len(a) == len(b) and a
    rng = random.Random(seed)
    n = len(a)
    diffs = [a[i] - b[i] for i in range(n)]
    means = []
    for _ in range(reps):
        means.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return (sum(diffs) / n, means[int(0.025 * reps)], means[int(0.975 * reps) - 1])


def percentile(values, q):
    """Linear-interpolation percentile, q in [0, 100]."""
    if not values:
        return float("nan")
    v = sorted(values)
    k = (len(v) - 1) * q / 100
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def mean(values):
    return sum(values) / len(values) if values else float("nan")
