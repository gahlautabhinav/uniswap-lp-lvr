"""Prices and pool state on the 12-second slot grid, read from the local raw data."""
from pathlib import Path

import numpy as np
import pandas as pd

from lp_lvr.pool import Q96
from lp_lvr.study import day_end

RAW = Path(__file__).resolve().parents[1] / "data/raw"
DAY = 86400


def last_prices(times, days, load):
    """Last trade before each time: the close of the last candle with a trade that opened at or before t - 1.

    days: consecutive dates. load(day) gives the candles of that day. Quiet seconds and missing rows carry the last price.
    """
    second = np.asarray(times) - 1
    out, carry = np.full(len(second), np.nan), np.nan
    for d in days:
        begin = day_end(d) + 1 - DAY
        df = load(d)
        df = df[df["trades"] > 0]
        close = np.full(DAY + 1, np.nan)
        close[0] = carry
        close[df["t"].to_numpy() - begin + 1] = df["close"].to_numpy()
        close = close[np.maximum.accumulate(np.where(np.isnan(close), 0, np.arange(DAY + 1)))]
        here = (second >= begin) & (second < begin + DAY)
        out[here] = close[second[here] - begin + 1]
        carry = close[-1]
    if np.isnan(out).any():
        raise ValueError("no trade before some of the times")
    return out


def value_at(times, when, value, first):
    """Value after the last change stamped at or before each time. `first` holds before any change."""
    i = np.searchsorted(when, times, side="right")
    return np.concatenate(([first], value))[i]


def day_index(times, opening):
    """0 for times after the opening mark up to and including the end of the first day, and so on."""
    return (np.asarray(times) - opening - 1) // DAY


def load_steps(pool, ds):
    """Fee steps of the replay, as a dict of arrays."""
    df = pd.concat([pd.read_parquet(RAW / "replay" / pool / f"{d}.parquet") for d in ds], ignore_index=True)
    if not (df["start"].to_numpy()[1:] == df["end"].to_numpy()[:-1]).all() or not df["ts"].is_monotonic_increasing:
        raise ValueError("steps do not join up")
    return {c: df[c].to_numpy() for c in df}


def load_liquidity(pool, ds):
    df = pd.concat([pd.read_parquet(RAW / "replay" / f"{pool}_liquidity" / f"{d}.parquet") for d in ds], ignore_index=True)
    return df["ts"].to_numpy(), df["liquidity"].to_numpy()


# Price series of the study: Binance symbol and seconds added to the read time.
SERIES = {"main": ("ETHUSDC", 0), "2s_earlier": ("ETHUSDC", -2), "2s_later": ("ETHUSDC", 2), "4s_later": ("ETHUSDC", 4),
          "12s_later": ("ETHUSDC", 12), "ETHUSDT": ("ETHUSDT", 0)}
PRICES = RAW / "price_grid.npz"


def on_grid(first, values):
    """Price function for slot times, from values on the grid first, first + 12, ..."""
    def at(times):
        i, rest = np.divmod(np.asarray(times) - first, 12)
        if np.any(rest) or np.any(i < 0) or np.any(i >= len(values)):
            raise ValueError("time is not a slot of the grid")
        return values[i]
    return at


def price_functions():
    with np.load(PRICES) as z:
        first = int(z["first"])
        return {name: on_grid(first, z[name]) for name in SERIES}


def pool_state(pool, ds, snapshot):
    """Fee steps, and functions for the pool's s and active liquidity after the last block at or before a time."""
    steps = load_steps(pool, ds)
    when, depth = load_liquidity(pool, ds)
    s0, l0 = int(snapshot[pool]["sqrt_price_x96"]) / Q96, float(snapshot[pool]["liquidity"])
    if steps["start"][0] != s0:
        raise ValueError("steps do not start at the snapshot")
    return steps, lambda t: value_at(t, steps["ts"], steps["end"], s0), lambda t: value_at(t, when, depth, l0)
