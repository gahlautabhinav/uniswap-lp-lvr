"""Simulated prices for checking the LVR code. Nothing here touches real data."""
from math import sqrt

import numpy as np

YEAR = 365 * 86400
FEE = 0.0005


def market(rng, n, dt, vol, start=3000.0):
    """n + 1 prices of a driftless geometric Brownian motion."""
    s = vol * sqrt(dt / YEAR)
    return start * np.exp(np.concatenate(([0.0], np.cumsum(s * rng.standard_normal(n) - s * s / 2))))


def arbitraged_pool(P):
    """A pool that arbitrageurs move only when the gap exceeds the fee, and only back to the edge of that band.

    Returns the pool's s after each block, and the moves as (block, token paid in, s before, s after, growth paid).
    """
    s_mid, band = 1e6 / np.sqrt(P), sqrt(1 - FEE)
    out, steps, s = np.empty(len(P)), [], float(s_mid[0])
    for i, m in enumerate(s_mid.tolist()):
        new = max(min(s, m / band), m * band)
        if new != s:
            up = new > s  # s rises when WETH is paid in
            steps.append((i, int(up), s, new, FEE / (1 - FEE) * (new - s if up else 1 / new - 1 / s)))
            s = new
        out[i] = s
    return out, [np.array(c) for c in zip(*steps)]
