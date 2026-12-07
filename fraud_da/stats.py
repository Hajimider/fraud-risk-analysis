import numpy as np


def p_limits(rate: float, n: int):
    standard_error = np.sqrt(rate * (1 - rate) / max(n, 1))
    return max(0.0, rate - 3 * standard_error), min(1.0, rate + 3 * standard_error)
