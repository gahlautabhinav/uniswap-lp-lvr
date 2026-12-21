"""Daily fees, LVR and costs of every position, in both windows and both pools. Writes data/derived."""
import json

import pandas as pd

from lp_lvr.data import RAW, pool_state, price_functions
from lp_lvr.measure import WIDTHS, liquidity_share, measure, realised_variance, window_positions
from lp_lvr.study import AFTER, BEFORE, TICK_SPACING, days, window

ROOT = RAW.parents[1]
OUT = ROOT / "data/derived"
FIRST = {"before": BEFORE[0], "after": AFTER[0]}


def main():
    if not json.loads((ROOT / "results/c9_clock.json").read_text())["pass"]:
        raise SystemExit("C9 did not pass")
    snap = json.loads((RAW / "chain/snapshot.json").read_text())
    base_fee = {int(k): v[2] for k, v in json.loads((RAW / "chain/base_fees.json").read_text()).items()}
    prices = price_functions()
    tables, shares, variance = [], [], []
    for pool in ("005", "030"):
        steps, s_at, liquidity_at = pool_state(pool, days(BEFORE[0], AFTER[1]), snap)
        for w in ("before", "after"):
            a, b = window(w)
            for name, width in WIDTHS.items() if pool == "005" else [("full", None)]:
                pos = window_positions(a, b, s_at, prices["main"], width, TICK_SPACING[pool])
                df = measure(a, b, s_at, steps, prices, pos, base_fee)
                df.insert(0, "day", pd.date_range(FIRST[w], periods=len(df)).strftime("%Y-%m-%d"))
                df.insert(0, "position", name)
                df.insert(0, "pool", pool)
                df.insert(0, "window", w)
                tables.append(df)
                med, top = liquidity_share(a, b, s_at, liquidity_at, pos)
                shares.append([w, pool, name, len(pos), med, top])
                print(w, pool, name, "done", flush=True)
            if pool == "005":
                rv = realised_variance(a, b, prices["main"])
                variance.append(pd.DataFrame({"window": w, "day": pd.date_range(FIRST[w], periods=len(rv)).strftime("%Y-%m-%d"),
                                              "realised_variance": rv}))
        del steps, s_at, liquidity_at
    OUT.mkdir(exist_ok=True)
    kw = dict(index=False, lineterminator="\n", float_format="%.12g")
    pd.concat(tables).to_csv(OUT / "daily.csv", **kw)
    pd.concat(variance).to_csv(OUT / "realised_variance.csv", **kw)
    pd.DataFrame(shares, columns=["window", "pool", "position", "positions_opened", "median_share", "max_share"]).to_csv(
        OUT / "liquidity_share.csv", **kw)


if __name__ == "__main__":
    main()
