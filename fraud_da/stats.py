import numpy as np
from scipy.stats import norm


def wilson(successes: int, total: int, confidence: float = 0.95) -> tuple[float, float]:
    if total <= 0:
        return float("nan"), float("nan")
    z = norm.ppf(1 - (1 - confidence) / 2)
    p = successes / total
    d = 1 + z * z / total
    c = (p + z * z / (2 * total)) / d
    h = z * np.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / d
    return c - h, c + h


def holm(p_values):
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    out = np.empty(len(p))
    prev = 0.0
    for rank, i in enumerate(order):
        prev = max(prev, (len(p) - rank) * p[i])
        out[i] = min(1.0, prev)
    return out


def p_limits(rate: float, n: int):
    sd = np.sqrt(rate * (1 - rate) / max(n, 1))
    return max(0.0, rate - 3 * sd), min(1.0, rate + 3 * sd)


def laney_p_limits(rate: float, n: int, sigma_z: float):
    """Return Laney p' limits using standardized overdispersion."""
    sd = sigma_z * np.sqrt(rate * (1 - rate) / max(n, 1))
    return max(0.0, rate - 3 * sd), min(1.0, rate + 3 * sd)
