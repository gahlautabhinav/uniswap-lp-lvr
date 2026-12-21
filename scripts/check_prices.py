"""Build the price grid and run C9: the clock and unit check. Prints the median gaps and nothing else.

Must pass before scripts/build_daily.py runs.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import timedelta

import numpy as np

from lp_lvr.binance import read_day
from lp_lvr.data import PRICES, RAW, SERIES, last_prices, on_grid, pool_state
from lp_lvr.lvr import price
from lp_lvr.measure import MARK
from lp_lvr.study import AFTER, BEFORE, days, window

OUT = RAW.parents[1] / "results/c9_clock.json"
SHIFTS = {"correct": 0, "5min_earlier": -300, "5min_later": 300, "1h_earlier": -3600, "1h_later": 3600}


def one_symbol(symbol, first, last):
    """All series of a symbol, reading every file once."""
    names = [n for n, (s, _) in SERIES.items() if s == symbol]
    grid = np.arange(first, last + 1, 12)
    files = days(BEFORE[0] - timedelta(1), AFTER[1] + timedelta(1))
    got = last_prices(np.concatenate([grid + SERIES[n][1] for n in names]), files,
                      lambda d: read_day(RAW / f"binance/{symbol}/{symbol}-1s-{d}.zip"))
    return dict(zip(names, np.split(got, len(names))))


def verdict(medians):
    now = medians["correct"]
    return (now < min(medians["5min_earlier"], medians["5min_later"])
            and now < min(medians["1h_earlier"], medians["1h_later"]) / 4)


def main():
    first, last = window("before")[0] - 3600, window("after")[1] + 3600
    with ProcessPoolExecutor(2) as ex:
        parts = [ex.submit(one_symbol, s, first, last) for s in ("ETHUSDC", "ETHUSDT")]
        series = {k: v for f in parts for k, v in f.result().items()}
    np.savez(PRICES, first=first, **series)
    main_price = on_grid(first, series["main"])
    snap = json.loads((RAW / "chain/snapshot.json").read_text())
    _, s_at, _ = pool_state("005", days(BEFORE[0], AFTER[1]), snap)
    out = {}
    for w in ("before", "after"):
        a, b = window(w)
        t = np.arange(a, b + 1, MARK)
        pool = np.log(price(s_at(t)))
        m = {k: float(np.median(np.abs(pool - np.log(main_price(t + d))))) for k, d in SHIFTS.items()}
        out[w] = {"marks": len(t), "median_absolute_log_gap": m, "pass": bool(verdict(m))}
    out["pass"] = all(out[w]["pass"] for w in ("before", "after"))
    OUT.write_text(json.dumps(out, indent=2) + "\n", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
