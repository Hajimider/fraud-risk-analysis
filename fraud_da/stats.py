import numpy as np


def p_limits(rate, n, sigma_z: float = 1.0):
    width = 3 * sigma_z * np.sqrt(rate * (1 - rate) / np.maximum(n, 1))
    return np.maximum(0.0, rate - width), np.minimum(1.0, rate + width)


def p_prime_sigma(rate, daily_rate, daily_n, day):
    """Estimate excess dispersion using successive standardized daily moving ranges."""
    if not 0 < rate < 1:
        return 1.0
    z = (np.asarray(daily_rate) - rate) / np.sqrt(rate * (1 - rate) / np.asarray(daily_n))
    moving_ranges = np.abs(np.diff(z))[np.diff(np.asarray(day)) == 1]
    return max(1.0, float(moving_ranges.mean() / 1.128)) if moving_ranges.size else 1.0


def wilson_interval(frauds, n):
    z = 1.959963984540054
    n = np.asarray(n, dtype=float)
    n = np.where(n > 0, n, np.nan)
    p = np.asarray(frauds) / n
    denominator = 1 + z**2 / n
    center = (p + z**2 / (2 * n)) / denominator
    margin = z * np.sqrt((p * (1 - p) + z**2 / (4 * n)) / n) / denominator
    return np.maximum(0, center - margin), np.minimum(1, center + margin)


def bh_fdr(p_values):
    p = np.asarray(p_values, dtype=float)
    adjusted = np.full_like(p, np.nan)
    tested = np.flatnonzero(np.isfinite(p))
    order = tested[np.argsort(p[tested], kind="stable")]
    ranks = np.arange(1, len(order) + 1)
    adjusted[order] = np.minimum.accumulate((p[order] * len(order) / ranks)[::-1])[::-1]
    return np.minimum(1.0, adjusted)
