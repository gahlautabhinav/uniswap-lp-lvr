"""Download pool events, the starting tick snapshot and day-end pool state. Safe to stop and rerun.

Default: the whole study, 2025-01-11 to 2026-12-13. `--days 2024-12-02` fetches single days into data/raw/pilot.
Nothing about fees, volumes or prices is printed.
"""
import argparse
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from lp_lvr import rpc
from lp_lvr.checksums import json_digest, record
from lp_lvr.events import COLUMNS, TOPICS, digest, raw_row
from lp_lvr.study import AFTER, BEFORE, POOLS, TICK_SPACING, day_end, days

ROOT = Path(__file__).resolve().parents[1]
POOL_OF = {a: p for p, a in POOLS.items()}
SLOT0, LIQUIDITY, FG0, FG1 = "0x3850c7bd", "0x1a686502", "0xf3058399", "0x46141319"
TICKS, BITMAP = "0xf30dba93", "0x5339c296"
ANCHOR = (21_300_000, 1_732_963_751)  # block and timestamp, 2024-11-30 10:49:11 UTC


def save(path, write):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    write(tmp)
    os.replace(tmp, path)


def arg(x):
    return (x % (1 << 256)).to_bytes(32, "big").hex()


def words(result):
    b = bytes.fromhex(result[2:])
    return [int.from_bytes(b[i:i + 32], "big") for i in range(0, len(b), 32)]


def signed(x):
    return x - (1 << 256) if x >> 255 else x


def eth_call(pool, data, block):
    return "eth_call", [{"to": POOLS[pool], "data": data}, hex(block)]


def day_blocks(wanted, path):
    """Last block of each day (and of the day before the first), cached."""
    known = {date.fromisoformat(k): v for k, v in json.loads(path.read_text()).items()} if path.exists() else {}
    need = sorted({d - timedelta(1) for d in wanted} | set(wanted))
    todo = [d for d in need if d not in known]
    if todo:
        found = rpc.last_blocks_at([day_end(d) for d in todo], ANCHOR, int(rpc.call("eth_blockNumber", []), 16))
        known.update(zip(todo, found))
        save(path, lambda p: p.write_text(json.dumps({str(k): known[k] for k in sorted(known)}, indent=0)))
    return known


def fetch_events(first, last, d):
    logs = rpc.get_logs(list(POOLS.values()), list(TOPICS.values()), first, last)
    rows = sorted((raw_row(x, POOL_OF) for x in logs), key=lambda r: (r[0], r[2]))
    keys = [(r[0], r[2]) for r in rows]
    if len(set(keys)) != len(keys):
        raise ValueError(f"{d}: duplicate logs")
    if not all(first <= r[0] <= last and day_end(d) - 86400 < r[1] <= day_end(d) and r[1] % 12 == 11 for r in rows):
        raise ValueError(f"{d}: log outside the day")
    return rows


def snapshot(block):
    out = {"block": block}
    for pool in POOLS:
        s, liq, g0, g1 = rpc.batch([eth_call(pool, x, block) for x in (SLOT0, LIQUIDITY, FG0, FG1)])
        sp = TICK_SPACING[pool]
        ws = range((-887272 // sp) >> 8, ((887272 // sp) >> 8) + 1)
        maps = rpc.batch([eth_call(pool, BITMAP + arg(w), block) for w in ws])
        ticks = [((w << 8) + bit) * sp for w, m in zip(ws, maps) for bit in range(256) if int(m, 16) >> bit & 1]
        info = [words(r) for r in rpc.batch([eth_call(pool, TICKS + arg(t), block) for t in ticks])]
        s = words(s)
        out[pool] = {"sqrt_price_x96": str(s[0]), "tick": signed(s[1]), "fee_protocol": s[5],
                     "liquidity": str(int(liq, 16)), "fee_growth_global": [str(int(g0, 16)), str(int(g1, 16))],
                     "ticks": {t: [str(i[0]), str(signed(i[1])), str(i[2]), str(i[3])] for t, i in zip(ticks, info)}}
        net = {t: signed(i[1]) for t, i in zip(ticks, info)}
        if sum(net.values()) != 0 or sum(v for t, v in net.items() if t <= out[pool]["tick"]) != int(liq, 16):
            raise ValueError(f"{pool}: snapshot ticks do not add up to the active liquidity")
    return out


def day_end_state(ds, blocks, path):
    have = json.loads(path.read_text()) if path.exists() else {}
    todo = [d for d in ds if str(d) not in have]
    for i in range(0, len(todo), 10):
        part = todo[i:i + 10]
        res = iter(rpc.batch([eth_call(p, x, blocks[d]) for d in part for p in POOLS for x in (SLOT0, LIQUIDITY, FG0, FG1)]))
        for d in part:
            have[str(d)] = {"block": blocks[d]}
            for p in POOLS:
                s = words(next(res))
                have[str(d)][p] = {"sqrt_price_x96": str(s[0]), "tick": signed(s[1]), "fee_protocol": s[5],
                                   "liquidity": str(int(next(res), 16)),
                                   "fee_growth_global": [str(int(next(res), 16)), str(int(next(res), 16))]}
        save(path, lambda q: q.write_text(json.dumps(have)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", nargs="*", type=date.fromisoformat)
    a = ap.parse_args()
    wanted = a.days or days(BEFORE[0], AFTER[1])
    raw = ROOT / "data/raw" / ("pilot" if a.days else "chain")
    blocks = day_blocks(wanted, raw / "day_blocks.json")
    print("day-end blocks ready:", len(blocks), flush=True)

    snap = raw / "snapshot.json"
    if not snap.exists():
        s = snapshot(blocks[min(wanted) - timedelta(1)])
        save(snap, lambda p: p.write_text(json.dumps(s)))
    print("snapshot ready", flush=True)

    day_end_state(sorted({min(wanted) - timedelta(1)} | set(wanted)), blocks, raw / "day_end_state.json")
    print("day-end state ready", flush=True)

    for n, d in enumerate(wanted):
        f = raw / "events" / f"{d}.parquet"
        if f.exists():
            continue
        rows = fetch_events(blocks[d - timedelta(1)] + 1, blocks[d], d)
        save(f, lambda p: pd.DataFrame(rows, columns=COLUMNS).to_parquet(p, index=False))
        if n % 50 == 0:
            print(d, "done", flush=True)
        time.sleep(0.2)

    if not a.days:
        lines = ["day,first_block,last_block,events,sha256\n"]
        for d in wanted:
            rows = list(pd.read_parquet(raw / "events" / f"{d}.parquet").itertuples(index=False, name=None))
            lines.append(f"{d},{blocks[d - timedelta(1)] + 1},{blocks[d]},{len(rows)},{digest(rows)}\n")
        record(ROOT / "data/chain_checksums.csv", "".join(lines))
        state = ("day_blocks.json", "day_end_state.json", "snapshot.json")
        record(ROOT / "data/chain_state.sha256", "".join(f"{json_digest(raw / n)}  {n}\n" for n in state))
    print("all events ready:", len(wanted), "days", flush=True)


if __name__ == "__main__":
    main()
