"""Standard positions: opening, re-centring, LVR, fees and costs. The maths is derived in docs/derivation.md.

`s` is the pool's raw square-root price as a float (WETH units per USDC unit, without the 96-bit shift). `P` is the
market price in USDC per ETH. Raw liquidity `L` is what the pool calls liquidity. Times are Unix seconds.
"""
from math import ceil, floor, log
from typing import NamedTuple

import numpy as np

from lp_lvr.pool import MAX_TICK, Q96, sqrt_at

ETH, USDC = 1e-18, 1e-6  # raw units to tokens
SWAP_SHARE, SWAP_FEE = 0.5, 0.0005
GAS, TIP_GWEI = 750_000, 0.25


class Position(NamedTuple):
    start: int  # holds from this mark ...
    end: int  # ... to this one
    lower: int
    upper: int
    L: float


def price(s):
    """USDC per ETH."""
    return 1e12 / np.square(s)


def bounds(lower, upper):
    return sqrt_at(lower) / Q96, sqrt_at(upper) / Q96


def holdings(s, lower, upper, L):
    """ETH and USDC in the position at pool price s."""
    a, b = bounds(lower, upper)
    s = np.clip(s, a, b)
    return L * (s - a) * ETH, L * (1 / s - 1 / b) * USDC


def tick_range(s, width, spacing):
    """C/(1+w) to C*(1+w) around the pool price, rounded outward to usable ticks. width None is full range."""
    if width is None:
        top = MAX_TICK // spacing * spacing
        return -top, top
    centre, step = 2 * log(s) / log(1.0001), log(1 + width) / log(1.0001)
    return floor((centre - step) / spacing) * spacing, ceil((centre + step) / spacing) * spacing


def plan(marks, s, P, width, value, spacing):
    """Positions worth `value` USDC, one after the other. Re-centred at a mark when the pool price is out of range.

    The last mark closes the position and never opens a new one.
    """
    out, i, last = [], 0, len(marks) - 1
    while i < last:
        lower, upper = tick_range(s[i], width, spacing)
        x, y = holdings(s[i], lower, upper, 1.0)
        a, b = bounds(lower, upper)
        j, size = i + 1, 256
        while j < last:  # look ahead in growing pieces
            hit = np.flatnonzero((s[j:min(j + size, last)] < a) | (s[j:min(j + size, last)] > b))
            if len(hit):
                j += int(hit[0])
                break
            j, size = min(j + size, last), size * 2
        out.append(Position(int(marks[i]), int(marks[j]), lower, upper, float(value / (x * P[i] + y))))
        i = j
    return out


def lvr(positions, t, s, P):
    """LVR of each interval between the times t. Every start and end of a position must be one of these times."""
    out = np.zeros(len(t) - 1)
    for p in positions:
        i, j = np.searchsorted(t, (p.start, p.end))
        if j == len(t) or t[i] != p.start or t[j] != p.end:
            raise ValueError("a position starts or ends between two times")
        x, y = holdings(s[i:j + 1], p.lower, p.upper, p.L)
        # x0 (P1 - P0) - [(x1 P1 + y1) - (x0 P0 + y0)], with x0 P0 cancelled
        out[i:j] = -(np.diff(x) * P[i + 1:j + 1] + np.diff(y))
    return out


def fees(positions, ts, token, start, end, growth, P):
    """USDC value of the fees each swap step pays to the position.

    A step belongs to the interval that ends at or after its block time. Along a step the fee is proportional to the
    input, which is proportional to the move in s (WETH paid in) or in 1/s (USDC paid in), so the part inside the range
    earns that share of the growth. Steps that do not move the price count in full when they happen inside the range.
    """
    first = np.array([p.start for p in positions])
    k = np.searchsorted(first, ts, side="left") - 1
    alive = (k >= 0) & (ts <= positions[-1].end)
    k = np.maximum(k, 0)
    a, b = (np.array(v)[k] for v in zip(*(bounds(p.lower, p.upper) for p in positions)))
    lo, hi = np.minimum(start, end), np.maximum(start, end)
    whole = (lo >= a) & (hi <= b) & ~((lo == hi) & (hi == b))
    cl, ch = np.clip(lo, a, b), np.clip(hi, a, b)
    weth = token == 1
    with np.errstate(divide="ignore", invalid="ignore"):
        share = (ch - cl) / (hi - lo)
    # (1/cl - 1/ch) / (1/lo - 1/hi), written so that a tiny step does not become 0/0
    share = np.where(weth, share, share * (lo * hi) / (cl * ch))
    share = np.where(whole, 1.0, np.where(lo == hi, 0.0, share)) * alive
    L = np.array([p.L for p in positions])[k]
    return share * growth * L * np.where(weth, ETH * P, USDC)


def costs(positions, value, P, base_fee_wei, gas=GAS):
    """USDC cost of each re-centring: a swap of half the value plus gas. P and base fee are those at the re-centring.

    The first opening and the last closing are free, so there is one cost fewer than there are positions.
    """
    if not len(P) == len(base_fee_wei) == len(positions) - 1:
        raise ValueError("one price and one base fee per re-centring")
    return value * SWAP_SHARE * SWAP_FEE + gas * (np.asarray(base_fee_wei) * 1e-9 + TIP_GWEI) * 1e-9 * np.asarray(P)
