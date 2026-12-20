"""Data checks C5, C6 and C8 of the pre-registration, plus a day-end completeness check.

Prints and stores pass/fail counts only: no fee, volume, price or LVR figure leaves this script.
"""
import csv
import hashlib
import json
import random
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from lp_lvr import rpc
from lp_lvr.binance import gaps, read_day
from lp_lvr.events import COLUMNS, TOPICS, decode, raw_row
from lp_lvr.study import AFTER, BEFORE, POOLS, day_end, days

ROOT = Path(__file__).resolve().parents[1]
CHAIN = ROOT / "data/raw/chain"
STUDY = days(BEFORE[0], AFTER[1])
PUBLISHED_SWAPS = 534_377  # 0xenriconagata/uniswap-lp-economics, 2026-07-01 to 2026-09-30


def events(d, columns=None):
    return pd.read_parquet(CHAIN / "events" / f"{d}.parquet", columns=columns)


def c5(blocks, samples=200, width=100):
    """The same 100-block ranges, asked from a second node, must match what is stored, field by field."""
    rnd = random.Random(20251227)
    first, last = blocks[str(STUDY[0] - timedelta(1))] + 1, blocks[str(STUDY[-1])]
    same = rows_compared = 0
    bad = []
    for _ in range(samples):
        a = rnd.randint(first, last - width + 1)
        b = a + width - 1
        logs = rpc.get_logs(list(POOLS.values()), list(TOPICS.values()), a, b, url=rpc.SECOND)
        theirs = sorted((raw_row(x, {v: k for k, v in POOLS.items()}) for x in logs), key=lambda r: (r[0], r[2]))
        near = [d for d in STUDY if blocks[str(d - timedelta(1))] < b and blocks[str(d)] >= a]
        df = pd.concat([events(d) for d in near])
        ours = list(df[df["block"].between(a, b)][COLUMNS].itertuples(index=False, name=None))
        rows_compared += len(ours)
        if ours == theirs:
            same += 1
        else:
            bad.append([a, b, len(ours), len(theirs)])
        time.sleep(0.2)
    return {"samples": samples, "identical": same, "events_compared": rows_compared, "different": bad,
            "pass": same == samples}


def c6():
    """Every file matches its committed checksum, and gaps over 60 seconds are listed."""
    sums = dict(reversed(x.split()) for x in (ROOT / "data/checksums.sha256").read_text().splitlines())
    out, listed, checked, wrong = {}, [], 0, []
    wanted = [STUDY[0] - timedelta(1), *STUDY, STUDY[-1] + timedelta(1)]
    for sym in ("ETHUSDC", "ETHUSDT"):
        g = {}
        for d in wanted:
            start = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
            f = ROOT / f"data/raw/binance/{sym}/{sym}-1s-{d}.zip"
            checked += 1
            if hashlib.sha256(f.read_bytes()).hexdigest() != sums.get(f.name):
                wrong.append(f.name)
            g[d] = gaps(read_day(f), start)
            if max(g[d]["longest_missing"], g[d]["longest_without_trades"]) > 60:
                listed.append([sym, d, *g[d].values()])
        out[sym] = {
            "days": len(g),
            "days_with_missing_rows": sum(x["missing_seconds"] > 0 for x in g.values()),
            "missing_seconds": sum(x["missing_seconds"] for x in g.values()),
            "share_of_seconds_without_trades": round(sum(x["seconds_without_trades"] for x in g.values()) / (86400 * len(g)), 4),
            "longest_stretch_without_trades_s": max(x["longest_without_trades"] for x in g.values()),
            "days_with_missing_rows_over_60s": sum(x["longest_missing"] > 60 for x in g.values()),
            "days_with_no_trade_over_60s": sum(x["longest_without_trades"] > 60 for x in g.values()),
        }
    with open(ROOT / "results/binance_gaps.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["symbol", "day", "missing_seconds", "longest_missing", "seconds_without_trades", "longest_without_trades"])
        w.writerows(listed)
    return {"files_checked": checked, "checksum_mismatches": wrong, **out, "pass": not wrong and checked == len(sums)}


def c8():
    n = sum(int(((e["pool"] == "005") & (e["event"] == "Swap")).sum())
            for e in (events(d, ["pool", "event"]) for d in days(date(2026, 7, 1), date(2026, 9, 30))))
    return {"ours": n, "published": PUBLISHED_SWAPS, "pass": n == PUBLISHED_SWAPS}


def day_end_prices():
    """The pool's price and tick read from the chain at each day end must equal the day's last swap."""
    state = json.loads((CHAIN / "day_end_state.json").read_text())
    compared, bad = 0, []
    for d in STUDY:
        e = events(d)
        for p in POOLS:
            now = state[str(d)][p]
            s = e[(e["pool"] == p) & (e["event"] == "Swap")]
            if len(s):
                x = decode("Swap", s["topics"].iloc[-1], s["data"].iloc[-1])
                want = str(x["sqrt_price_x96"]), x["tick"]
            else:
                before = state[str(d - timedelta(1))][p]
                want = before["sqrt_price_x96"], before["tick"]
            compared += 1
            if want != (now["sqrt_price_x96"], now["tick"]):
                bad.append([str(d), p])
    return {"compared": compared, "different": bad, "pass": not bad}


def event_inventory():
    counts = sum((events(d, ["pool", "event"]).value_counts() for d in STUDY[:1]), start=0)
    for d in STUDY[1:]:
        counts = counts.add(events(d, ["pool", "event"]).value_counts(), fill_value=0)
    return {f"{p} {e}": int(n) for (p, e), n in sorted(counts.items())}


def main():
    blocks = json.loads((CHAIN / "day_blocks.json").read_text())
    (ROOT / "results").mkdir(exist_ok=True)
    out = {"events": event_inventory(), "C8_swap_count": c8(), "day_end_price_and_tick": day_end_prices(),
           "C6_binance": c6(), "C5_second_node": c5(blocks)}
    (ROOT / "results/data_checks.json").write_text(json.dumps(out, indent=2) + "\n", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
