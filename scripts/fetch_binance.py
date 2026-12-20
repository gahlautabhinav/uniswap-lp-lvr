"""Download Binance one-second candles and verify them against Binance's own checksums. Safe to stop and rerun."""
import argparse
import hashlib
import os
import time
from datetime import date, timedelta
from pathlib import Path

import requests

from lp_lvr.binance import URL
from lp_lvr.checksums import record
from lp_lvr.study import AFTER, BEFORE, days

ROOT = Path(__file__).resolve().parents[1]
SUMS = ROOT / "data/checksums.sha256"


def get(session, url, tries=8):
    for k in range(tries):
        try:
            r = session.get(url, timeout=60)
            r.raise_for_status()
            return r.content
        except requests.RequestException as e:
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", nargs="*", type=date.fromisoformat)
    a = ap.parse_args()
    # One extra day on each side, for prices read before the first mark and for shifted clocks.
    wanted = a.days or days(BEFORE[0] - timedelta(1), AFTER[1] + timedelta(1))
    raw = ROOT / "data/raw" / ("pilot_binance" if a.days else "binance")
    s = requests.Session()
    s.headers["User-Agent"] = "python-client"
    lines = []
    for sym in ("ETHUSDC", "ETHUSDT"):
        (raw / sym).mkdir(parents=True, exist_ok=True)
        for n, d in enumerate(wanted):
            url = URL.format(s=sym, d=d)
            f = raw / sym / url.rsplit("/", 1)[1]
            note = f.with_suffix(".sha256")
            if not note.exists():
                note.write_text(get(s, url + ".CHECKSUM").decode().split()[0])
            want = note.read_text()
            if not f.exists():
                body = get(s, url)
                if hashlib.sha256(body).hexdigest() != want:
                    raise SystemExit(f"checksum mismatch: {f.name}")
                tmp = f.with_suffix(".tmp")
                tmp.write_bytes(body)
                os.replace(tmp, f)
                time.sleep(0.05)
            elif hashlib.sha256(f.read_bytes()).hexdigest() != want:
                raise SystemExit(f"checksum mismatch: {f.name}")
            lines.append(f"{want}  {f.name}\n")
            if n % 100 == 0:
                print(sym, d, "ok", flush=True)
    if not a.days:
        record(SUMS, "".join(lines))
    print("files verified:", len(lines), flush=True)


if __name__ == "__main__":
    main()
