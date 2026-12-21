"""Replay every pool event through lp_lvr.pool and check the result against the chain: C1 and C2.

Prints and stores counts and error sizes only. The fee steps and the active liquidity are saved to data/raw/replay (not committed) for the main
study; no total of them is formed here.
"""
import json
import time
from datetime import date, timedelta
from math import log
from multiprocessing import Pool as Workers
from pathlib import Path

import numpy as np
import pandas as pd

from lp_lvr import rpc
from lp_lvr.checksums import json_digest, record
from lp_lvr.events import decode
from lp_lvr.lvr import ETH, USDC, Position, fees
from lp_lvr.pool import Q96, Q128, WRAP, Pool, growth_inside
from lp_lvr.study import AFTER, BEFORE, FEES, POOLS, TICK_SPACING, days

ROOT = Path(__file__).resolve().parents[1]
CHAIN, OUT = ROOT / "data/raw/chain", ROOT / "data/raw/replay"
STUDY = days(BEFORE[0], AFTER[1])
SELECTOR = "0xf30dba93"  # ticks(int24)
LIMIT = 1e-6


def events(d, pool, only=None):
    e = pd.read_parquet(CHAIN / "events" / f"{d}.parquet", columns=["ts", "pool", "event", "topics", "data"])
    e = e[e["pool"] == pool]
    if only:
        e = e[e["event"].isin(only)]
    return zip(e["ts"], e["event"], e["topics"], e["data"])


def pick_ranges(snap, state):
    """60 ranges for the tick-range part of C1, by the rule in the pre-registration. Uses only ticks, mints and burns."""
    gross = {int(t): int(v[0]) for t, v in snap["005"]["ticks"].items()}
    starts = {w[0] + timedelta(35 * k) for w in (BEFORE, AFTER) for k in range(10)}
    out, stay, first = [], None, None

    def close(last):
        c = state[str(first - timedelta(1))]["005"]["tick"]
        for w in (0.01, 0.05, 0.20):
            step = log(1 + w) / log(1.0001)
            lo = min((t for t in stay if t <= c), key=lambda t: (abs(t - (c - step)), t))
            hi = min((t for t in stay if t > c), key=lambda t: (abs(t - (c + step)), t))
            out.append({"first": str(first), "last": str(last), "width": w, "lower": lo, "upper": hi})

    for d in STUDY:
        if d in starts:
            first, stay = d, {t for t, g in gross.items() if g}
        for _, name, topics, data in events(d, "005", ("Mint", "Burn")):
            x = decode(name, topics, data)
            for t in (x["lower"], x["upper"]):
                gross[t] = gross.get(t, 0) + (x["amount"] if name == "Mint" else -x["amount"])
                if not gross[t] and stay:
                    stay.discard(t)
        if first and d == first + timedelta(34):
            close(d)
            first = stay = None
    return out


def chain_range_growth(ranges, blocks, state):
    """Growth inside each range at both ends of its period, from the pool's own ticks()."""
    path = CHAIN / "range_ticks.json"
    if not path.exists():
        asks = sorted({(day, t) for r in ranges for day in (str(date.fromisoformat(r["first"]) - timedelta(1)), r["last"])
                       for t in (r["lower"], r["upper"])})
        res = rpc.batch([("eth_call", [{"to": POOLS["005"], "data": SELECTOR + (t % WRAP).to_bytes(32, "big").hex()},
                                       hex(blocks[day])]) for day, t in asks])
        path.write_text(json.dumps({f"{day} {t}": [str(int(r[2 + 64 * i:66 + 64 * i], 16)) for i in (0, 2, 3)]
                                    for (day, t), r in zip(asks, res)}))
    record(ROOT / "data/range_ticks.sha256", f"{json_digest(path)}  range_ticks.json\n")
    got = json.loads(path.read_text())

    def inside(day, r):
        s = state[day]["005"]
        a, b = ([int(x) for x in got[f"{day} {r[k]}"]] for k in ("lower", "upper"))
        if not a[0] or not b[0]:
            raise ValueError("a chosen tick is not initialised on the chain")
        return growth_inside(s["tick"], [int(g) for g in s["fee_growth_global"]], r["lower"], r["upper"], a[1:], b[1:])

    return [[(y - x) % WRAP for x, y in zip(inside(str(date.fromisoformat(r["first"]) - timedelta(1)), r), inside(r["last"], r))]
            for r in ranges]


def replay(job):
    name, snap, state, ranges = job
    pool = Pool(snap, TICK_SPACING[name], FEES[name])
    c2 = {"swaps": 0, "liquidity_equal": 0, "tick_equal": 0, "first_difference": None}
    pairs, at_start, inside = [], {}, [None] * len(ranges)
    before = pool.growth[:]

    def growth_in(r):
        return growth_inside(pool.tick, pool.growth, r["lower"], r["upper"], pool.ticks[r["lower"]][2:], pool.ticks[r["upper"]][2:])

    for d in STUDY:
        for i, r in enumerate(ranges):
            if r["first"] == str(d):
                at_start[i] = growth_in(r)
        rows, depth = [], []
        for ts, event, topics, data in events(d, name):
            x = decode(event, topics, data)
            rows += [(ts, s[0], s[1] / Q96, s[2] / Q96, s[3] / Q128, s[4] / Q128) for s in pool.apply(event, x)]
            if event != "Flash":
                depth.append((ts, float(pool.liquidity)))
            if event == "Swap":
                same = pool.liquidity == x["liquidity"], pool.tick == x["tick"]
                c2["swaps"] += 1
                c2["liquidity_equal"] += same[0]
                c2["tick_equal"] += same[1]
                if not all(same) and not c2["first_difference"]:
                    c2["first_difference"] = [str(d), int(ts), *same]
        df = pd.DataFrame(rows, columns=["ts", "token", "start", "end", "kept", "paid"]).astype({"token": "int8"})
        df.to_parquet(OUT / name / f"{d}.parquet", index=False)
        depth = pd.DataFrame(depth, columns=["ts", "liquidity"]).drop_duplicates("ts", keep="last")
        depth.to_parquet(OUT / f"{name}_liquidity" / f"{d}.parquet", index=False)
        chain = [int(state[str(d)][name]["fee_growth_global"][k]) for k in (0, 1)]
        prev = [int(state[str(d - timedelta(1))][name]["fee_growth_global"][k]) for k in (0, 1)]
        pairs += [(str(d), (g - b) % WRAP, (c - p) % WRAP) for g, b, c, p in zip(pool.growth, before, chain, prev)]
        before = pool.growth[:]
        for i, r in enumerate(ranges):
            if r["last"] == str(d):
                inside[i] = [(b - a) % WRAP for a, b in zip(at_start[i], growth_in(r))]
    return name, c2, pairs, inside


def growth_from_steps(r):
    """Growth inside a range from the saved steps and lp_lvr.lvr.fees, the function the study uses for positions."""
    total = np.zeros(2)
    for d in days(date.fromisoformat(r["first"]), date.fromisoformat(r["last"])):
        e = pd.read_parquet(OUT / "005" / f"{d}.parquet")
        x = [e[c].to_numpy() for c in ("ts", "token", "start", "end", "kept")]
        got = fees([Position(0, 2**40, r["lower"], r["upper"], 1.0)], *x, np.full(len(e), USDC / ETH))
        total += np.bincount(x[1], got, 2) / USDC
    return total


def compare(pairs):
    """pairs: (label, ours, chain). Sizes of the differences, never the values."""
    err = [(float(abs(a - b) / b if b else a != 0), n) for n, a, b in pairs]
    return {"compared": len(pairs), "exactly_equal": sum(bool(a == b) for _, a, b in pairs), "largest_relative_error": max(err)[0],
            "outside_limit": sorted({n for e, n in err if not e <= LIMIT}), "pass": all(e <= LIMIT for e, _ in err)}


def main():
    began = time.time()
    snap, state, blocks = (json.loads((CHAIN / f"{n}.json").read_text()) for n in ("snapshot", "day_end_state", "day_blocks"))
    for p in POOLS:
        (OUT / p).mkdir(parents=True, exist_ok=True)
        (OUT / f"{p}_liquidity").mkdir(exist_ok=True)
    ranges = pick_ranges(snap, state)
    chain_ranges = chain_range_growth(ranges, blocks, state)
    with Workers(2) as w:
        done = w.map(replay, [(p, snap[p], state, ranges if p == "005" else []) for p in POOLS], chunksize=1)
    out = {"C1_daily_fee_growth": {}, "C2_liquidity_and_tick": {}}
    for name, c2, pairs, inside in done:
        out["C1_daily_fee_growth"][name] = compare(pairs)
        out["C2_liquidity_and_tick"][name] = {**c2, "pass": c2["swaps"] == c2["liquidity_equal"] == c2["tick_equal"]}
        if name == "005":
            got = [(f"{r['first']} {r['width']}", a, b) for r, o, c in zip(ranges, inside, chain_ranges) for a, b in zip(o, c)]
            out["C1_growth_inside_ranges"] = compare(got)
            with Workers(3) as w:
                steps = w.map(growth_from_steps, ranges)
            out["same_ranges_from_saved_steps"] = compare(
                [(f"{r['first']} {r['width']}", a, b / Q128) for r, o, c in zip(ranges, steps, chain_ranges) for a, b in zip(o, c)])
    out["ranges"] = ranges
    (ROOT / "results/replay_checks.json").write_text(json.dumps(out, indent=1) + "\n", newline="\n")
    print(json.dumps({k: v for k, v in out.items() if k != "ranges"}, indent=1))
    print(f"{time.time() - began:.0f} s")


if __name__ == "__main__":
    main()
