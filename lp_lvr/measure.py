"""Daily fees, LVR and costs of the study's positions over one window."""
import numpy as np
import pandas as pd

from lp_lvr.data import DAY, day_index
from lp_lvr.lvr import SWAP_FEE, SWAP_SHARE, bounds, costs, fees, lvr, plan

VALUE = 100_000
SLOT, MARK = 12, 300
INTERVALS = {"block": 12, "1min": 60, "5min": 300, "1h": 3600}
WIDTHS = {"full": None, "20%": 0.20, "5%": 0.05, "1%": 0.01}


def times_for(step, opening, closing, positions):
    """Interval ends every `step` seconds, plus the re-centring marks, which split longer intervals."""
    return np.union1d(np.arange(opening, closing + 1, step), [p.start for p in positions])


def window_positions(opening, closing, s_at, P_at, width, spacing):
    t = np.arange(opening, closing + 1, MARK)
    return plan(t, s_at(t), P_at(t), width, VALUE, spacing)


def recentring_marks(positions):
    return np.array([p.start for p in positions[1:]], dtype=np.int64)


def measure(opening, closing, s_at, steps, prices, positions, base_fee):
    """One row per day. s_at(times): pool state. prices: name -> price function of times; "main" is the study's price.

    base_fee: re-centring mark -> wei.
    """
    n = (closing - opening) // DAY
    per_day = lambda when, what: np.bincount(day_index(when, opening), what, n)
    out = {}
    for name, step in INTERVALS.items():
        t = times_for(step, opening, closing, positions)
        out[f"lvr_{name}"] = per_day(t[1:], lvr(positions, t, s_at(t), prices["main"](t)))
    t = times_for(MARK, opening, closing, positions)
    s = s_at(t)
    live = (steps["ts"] > opening) & (steps["ts"] <= closing)
    x = {k: v[live] for k, v in steps.items()}
    for name, price_at in prices.items():
        P = price_at(x["ts"])
        tag = "" if name == "main" else f"_{name}"
        if tag:
            out[f"lvr_5min{tag}"] = per_day(t[1:], lvr(positions, t, s, price_at(t)))
        for kind in ("kept", "paid"):
            out[f"fees_{kind}{tag}"] = per_day(x["ts"], fees(positions, x["ts"], x["token"], x["start"], x["end"], x[kind], P))
    P = prices["main"](t)
    if len(positions) == 1:  # full range: the formula of check C7
        out["formula_5min"] = per_day(t[1:], positions[0].L * 1e-12 * np.sqrt(P[:-1]) / 4 * np.diff(np.log(P)) ** 2)
    marks = recentring_marks(positions)
    total = costs(positions, VALUE, prices["main"](marks), np.array([base_fee[int(m)] for m in marks], float))
    out["recentrings"] = per_day(marks, None if not len(marks) else np.ones(len(marks))).astype(int)
    out["swap_cost"] = out["recentrings"] * VALUE * SWAP_SHARE * SWAP_FEE
    out["gas_cost"] = per_day(marks, total) - out["swap_cost"]
    return pd.DataFrame(out)


def realised_variance(opening, closing, price_at):
    t = np.arange(opening, closing + 1, MARK)
    return np.bincount(day_index(t[1:], opening), np.diff(np.log(price_at(t))) ** 2)


def liquidity_share(opening, closing, s_at, liquidity_at, positions):
    """Median and maximum of position liquidity over active liquidity, at 5-minute marks with the price in range."""
    t = np.arange(opening, closing + 1, MARK)
    k = np.clip(np.searchsorted([p.start for p in positions], t, side="right") - 1, 0, None)
    a, b = (np.array(v)[k] for v in zip(*(bounds(p.lower, p.upper) for p in positions)))
    s = s_at(t)
    share = (np.array([p.L for p in positions])[k] / liquidity_at(t))[(s >= a) & (s <= b)]
    return float(np.median(share)), float(share.max())
