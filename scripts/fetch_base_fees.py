"""Base fee of the last block at or before every re-centring mark. Safe to stop and rerun. Prints counts only.

Where a position re-centres depends only on the pool price, so no Binance price, fee or LVR is involved.
"""
import json

import numpy as np

from lp_lvr import rpc
from lp_lvr.checksums import json_digest, record
from lp_lvr.data import RAW, pool_state
from lp_lvr.lvr import price
from lp_lvr.measure import WIDTHS, recentring_marks, window_positions
from lp_lvr.study import AFTER, BEFORE, TICK_SPACING, days, window

PATH = RAW / "chain/base_fees.json"
ANCHOR = (21_300_000, 1_732_963_751)


def main():
    snap = json.loads((RAW / "chain/snapshot.json").read_text())
    _, s_at, _ = pool_state("005", days(BEFORE[0], AFTER[1]), snap)
    marks = set()
    for w in ("before", "after"):
        for width in WIDTHS.values():
            pos = window_positions(*window(w), s_at, lambda t: price(s_at(t)), width, TICK_SPACING["005"])
            marks |= {int(m) for m in recentring_marks(pos)}
    have = json.loads(PATH.read_text()) if PATH.exists() else {}
    todo = sorted(m for m in marks if str(m) not in have)
    print(len(marks), "marks,", len(todo), "to fetch", flush=True)
    head = int(rpc.call("eth_blockNumber", []), 16)
    for i in range(0, len(todo), 400):
        part = todo[i:i + 400]
        blocks = rpc.last_blocks_at(part, ANCHOR, head)
        for m, b, h in zip(part, blocks, rpc.batch([("eth_getBlockByNumber", [hex(b), False]) for b in blocks])):
            stamp = int(h["timestamp"], 16)
            if not m - 600 < stamp <= m:
                raise ValueError(f"block {b} does not fit mark {m}")
            have[str(m)] = [b, stamp, int(h["baseFeePerGas"], 16)]
        tmp = PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(have))
        tmp.replace(PATH)
        print(len(have), "ready", flush=True)
    if set(have) != {str(m) for m in marks}:
        raise SystemExit("base fee file holds marks the study does not use")
    record(RAW.parent / "base_fees.sha256", f"{json_digest(PATH)}  base_fees.json\n")


if __name__ == "__main__":
    main()
