"""The statistics behind the results page. Small on purpose, so they can be checked."""

import random
from math import comb, sqrt


def wilson(correct, n, z=1.96):
    """95% interval for a proportion. Better than p ± 1.96·SE when n is small."""
    if n == 0:
        return [0.0, 1.0]
    p = correct / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def mcnemar(first, second):
    """
    Exact paired test: do two versions differ on the SAME questions?
    Only the questions where exactly one version was right count. That makes it
    a sign test on those questions.
    """
    gained = sum(1 for a, b in zip(first, second) if b and not a)
    lost = sum(1 for a, b in zip(first, second) if a and not b)
    n = gained + lost
    if n == 0:
        return 1.0
    tail = sum(comb(n, k) for k in range(min(gained, lost) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def brier(confidences, correct):
    """Average squared gap between the confidence and what happened. 0 is perfect."""
    return sum((c - y) ** 2 for c, y in zip(confidences, correct)) / len(correct)


def calibration(confidences, correct, bins=5):
    """
    Group answers by confidence, then compare the average confidence with the
    share that were right. ECE is the average gap, weighted by group size.
    """
    groups = [[] for _ in range(bins)]
    for c, y in zip(confidences, correct):
        groups[min(int(c * bins), bins - 1)].append((c, y))
    rows, error = [], 0.0
    for i, group in enumerate(groups):
        if not group:
            continue
        said = sum(c for c, _ in group) / len(group)
        right = sum(y for _, y in group) / len(group)
        error += len(group) / len(correct) * abs(said - right)
        rows.append({"from": i / bins, "to": (i + 1) / bins, "n": len(group),
                     "said": said, "right": right,
                     "interval": wilson(sum(y for _, y in group), len(group))})
    return {"ece": error, "bins": rows}


def bootstrap(values, repeats=2000, seed=7):
    """95% interval for an average, by resampling the questions."""
    rng, n = random.Random(seed), len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(repeats))
    return [means[int(0.025 * repeats)], means[int(0.975 * repeats) - 1]]
