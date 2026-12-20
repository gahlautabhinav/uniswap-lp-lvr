"""Binance one-second candles: one verified zip per day, read straight from the zip."""
import io
import zipfile

import numpy as np
import pandas as pd

URL = "https://data.binance.vision/data/spot/daily/klines/{s}/1s/{s}-1s-{d}.zip"


def read_day(path):
    """Rows as published: open second (Unix seconds), close price, number of trades."""
    with zipfile.ZipFile(path) as z:
        (name,) = z.namelist()
        df = pd.read_csv(io.BytesIO(z.read(name)), header=None, usecols=[0, 4, 8], names=["t", "close", "trades"],
                         dtype={0: "int64", 4: "float64", 8: "int64"})
    # Files switched from milliseconds to microseconds at the start of 2025.
    unit = 1_000_000 if df["t"].iloc[0] > 10**14 else 1_000
    if (df["t"] % unit).any():
        raise ValueError(f"{path}: candle does not open on a whole second")
    df["t"] //= unit
    return df


def gaps(df, start):
    """Missing rows and quiet stretches in one UTC day that starts at Unix second `start`."""
    t = df["t"].to_numpy()
    if len(np.unique(t)) != len(t) or t.min() < start or t.max() >= start + 86400:
        raise ValueError("duplicate or out-of-day candles")
    present = np.zeros(86400, bool)
    present[t - start] = True
    traded = np.zeros(86400, bool)
    traded[t[df["trades"].to_numpy() > 0] - start] = True
    return {"missing_seconds": int((~present).sum()), "longest_missing": _longest(~present),
            "seconds_without_trades": int((~traded).sum()), "longest_without_trades": _longest(~traded)}


def _longest(mask):
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(np.int8), [0]))))
    return int((edges[1::2] - edges[::2]).max()) if len(edges) else 0
