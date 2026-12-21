"""Block bootstrap over days."""
import numpy as np

SEED, DRAWS = 20251227, 10_000


def draw_days(rng, n, block, draws=DRAWS):
    """Day numbers, one row per draw: circular blocks of `block` days, cut to n days."""
    starts = rng.integers(0, n, size=(draws, -(-n // block)))
    return ((starts[:, :, None] + np.arange(block)) % n).reshape(draws, -1)[:, :n]


def interval(values):
    lo, hi = np.percentile(values, [2.5, 97.5])
    return [float(lo), float(hi)]


def ratio(top, bottom, days):
    """Sum over sum: the point value and one value per draw."""
    with np.errstate(invalid="ignore"):  # 0/0 when a draw holds no day of a volatility group
        return top.sum() / bottom.sum(), top[days].sum(1) / bottom[days].sum(1)
