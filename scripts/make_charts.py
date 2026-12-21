"""Draw the two README charts as SVG from the committed results. `--check` fails if the committed files differ."""
import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INK, SOFT, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
COLOR = {"before": "#257de0", "after": "#f47230"}
LABEL = {"before": "Before the switch", "after": "After the switch"}
ROWS = {"005 full": "0.05% pool, full range", "005 20%": "0.05% pool, ±20%", "005 5%": "0.05% pool, ±5%", "005 1%": "0.05% pool, ±1%",
        "030 full": "0.30% pool, full range"}
ROLL = 28
W = 860


def text(x, y, s, size=13, color=INK, anchor="start", weight=400):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{s}</text>'


def line(x1, y1, x2, y2, color, width=1, extra=""):
    return f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{color}" stroke-width="{width}"{extra}/>'


def legend(x, y):
    out = []
    for w in ("before", "after"):
        out += [f'<circle cx="{x:.1f}" cy="{y - 4:.1f}" r="5" fill="{COLOR[w]}"/>', text(x + 11, y, LABEL[w], 13, SOFT)]
        x += 150
    return out


def svg(height, title, body):
    return "\n".join([f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {height}" width="{W}" height="{height}" role="img" '
                      f'font-family="system-ui, -apple-system, Segoe UI, Helvetica, Arial, sans-serif">', f"<title>{title}</title>",
                      f'<rect width="{W}" height="{height}" fill="#ffffff"/>', *body, "</svg>"]) + "\n"


def ratios(r):
    """Fees over LVR of every position, before and after, with 95% intervals."""
    left, right, top, step, lo, hi = 190, 790, 100, 52, 0.5, 1.3
    X = lambda v: left + (v - lo) / (hi - lo) * (right - left)
    bottom = top + step * len(ROWS)
    out = [text(24, 32, "Fees kept by LPs ÷ LVR", 18, weight=600),
           text(24, 54, "Below 1, fees do not cover the loss to arbitrage. Lines are 95% intervals. Before re-centring costs.", 13, SOFT), *legend(29, 80)]
    for v in np.arange(0.6, 1.21, 0.2):
        out += [line(X(v), top, X(v), bottom, GRID), text(X(v), bottom + 20, f"{v:.1f}", 12, SOFT, "middle")]
    out += [line(X(1), top - 6, X(1), bottom, SOFT, 1.5, ' stroke-dasharray="6 4"'), text(X(1), top - 12, "1.0: fees equal the loss", 12, SOFT, "middle"),
            line(left, bottom, right, bottom, AXIS)]
    for i, (k, name) in enumerate(ROWS.items()):
        mid = top + step * (i + 0.5)
        out.append(text(left - 14, mid + 4, name, 13, INK, "end"))
        for w, dy in (("before", -9), ("after", 9)):
            e = r["windows"][w][k]["R_net"]
            a, b = e["ci95"]
            if not lo <= a <= b <= hi:
                raise SystemExit("an interval does not fit the axis")
            out += [line(X(a), mid + dy, X(b), mid + dy, COLOR[w], 2, ' stroke-linecap="round"'),
                    f'<circle cx="{X(e["value"]):.1f}" cy="{mid + dy:.1f}" r="5" fill="{COLOR[w]}" stroke="#ffffff" stroke-width="2"/>',
                    text(X(a) - 8, mid + dy + 4, f"{e['value']:.2f}", 12, SOFT, "end")]
    return svg(bottom + 40, "Fees kept by LPs over LVR, before and after the fee switch, by pool and range", out)


def rolling(daily):
    """Sum of fees over sum of LVR in the last 28 days, inside each window. Full range, 0.05% pool."""
    out = {}
    for w in ("before", "after"):
        d = daily[(daily["window"] == w) & (daily["pool"] == "005") & (daily["position"] == "full")]
        s = d[["fees_kept", "lvr_5min"]].rolling(ROLL).sum().iloc[ROLL - 1:]
        out[w] = [date.fromisoformat(x) for x in d["day"].iloc[ROLL - 1:]], (s["fees_kept"] / s["lvr_5min"]).to_numpy()
    return out


def over_time(daily):
    left, right, top, bottom = 60, 830, 104, 340
    series = rolling(daily)
    first, last = date(2025, 2, 1), date(2026, 12, 31)
    high = np.ceil(max(v.max() for _, v in series.values()) / 0.5) * 0.5
    X = lambda d: left + (d - first).days / (last - first).days * (right - left)
    Y = lambda v: bottom - v / high * (bottom - top)
    out = [text(24, 32, f"Fees kept by LPs ÷ LVR over the last {ROLL} days", 18, weight=600),
           text(24, 54, "Full range, 0.05% pool. Exploratory: this chart was not pre-registered.", 13, SOFT), *legend(29, 80)]
    for v in np.arange(0, high + 0.01, 0.5):
        out += [line(left, Y(v), right, Y(v), AXIS if v == 0 else GRID), text(left - 10, Y(v) + 4, f"{v:.1f}", 12, SOFT, "end")]
    for y, m in ((2025, 4), (2025, 7), (2025, 10), (2026, 1), (2026, 4), (2026, 7), (2026, 10)):
        out.append(text(X(date(y, m, 1)), bottom + 20, date(y, m, 1).strftime("%b %Y"), 12, SOFT, "middle"))
    s = X(date(2025, 12, 27))
    out += [line(left, Y(1), right, Y(1), SOFT, 1.5, ' stroke-dasharray="6 4"'), text(s + 14, Y(1) - 7, "1.0: fees equal the loss", 12, SOFT),
            line(s, top - 6, s, bottom, SOFT), text(s, top - 12, "Fee switch, 27 Dec 2025", 12, SOFT, "middle")]
    for w, (ds, v) in series.items():
        points = " ".join(f"{X(d):.1f},{Y(y):.1f}" for d, y in zip(ds, v))
        out.append(f'<polyline points="{points}" fill="none" stroke="{COLOR[w]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')
    return svg(bottom + 40, f"Rolling {ROLL}-day fees over LVR, with the fee switch marked", out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    check = ap.parse_args(argv).check
    daily = pd.read_csv(ROOT / "data/derived/daily.csv", dtype={"pool": str})
    charts = {"ratio.svg": ratios(json.loads((ROOT / "results/results.json").read_text())), "rolling.svg": over_time(daily)}
    for name, new in charts.items():
        path = ROOT / "results/charts" / name
        if not check:
            path.parent.mkdir(exist_ok=True)
            path.write_text(new, encoding="utf-8", newline="\n")
        elif not path.exists() or path.read_text(encoding="utf-8") != new:
            raise SystemExit(f"{name} differs from the results. Run scripts/make_charts.py")
    if check:
        print("charts match the results")


if __name__ == "__main__":
    main()
