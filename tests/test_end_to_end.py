"""The study scripts from files to results, on two fake 6-day windows, against sums written out here."""
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import build_daily
import check_prices
import make_results
import numpy as np
import pandas as pd
import pytest

from lp_lvr import data, study
from lp_lvr.lvr import bounds
from lp_lvr.measure import WIDTHS, window_positions
from lp_lvr.pool import sqrt_at
from lp_lvr.simulate import FEE
from lp_lvr.stats import draw_days, interval

BEFORE, AFTER = (date(2025, 1, 11), date(2025, 1, 16)), (date(2025, 1, 19), date(2025, 1, 24))
SHIFT = {"main": 0, "2s_earlier": -2, "2s_later": 2, "4s_later": 4, "12s_later": 12}
SERIES = [*SHIFT, "ETHUSDT"]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """Fake candles, replay files and base fees. Returns the paths' numbers for the direct sums."""
    root = tmp_path_factory.mktemp("study")
    raw = root / "data/raw"
    rng = np.random.default_rng(5)
    files = study.days(date(2025, 1, 10), date(2025, 1, 25))
    zero = study.day_end(files[0]) + 1 - 86400
    n = len(files) * 86400
    second = 3000 * np.exp(np.cumsum(0.65 / (365 * 86400) ** 0.5 * rng.standard_normal(n)))
    trades = {}
    for sym, factor in (("ETHUSDC", 1.0), ("ETHUSDT", 1.0007)):
        at = np.unique(np.concatenate(([0], rng.integers(0, n, n // 3))))
        trades[sym] = at + zero, np.round(second[at] * factor * np.exp(1e-4 * rng.standard_normal(len(at))), 2)
        (raw / "binance" / sym).mkdir(parents=True)
        for i, d in enumerate(files):
            here = (at >= i * 86400) & (at < (i + 1) * 86400)
            t, c = trades[sym][0][here], trades[sym][1][here]
            quiet = np.setdiff1d(t + 1, trades[sym][0])[:50]  # candles without a trade, with a price to ignore
            quiet = quiet[quiet < zero + (i + 1) * 86400]
            df = pd.DataFrame({k: 0 for k in range(12)}, index=range(len(t) + len(quiet)))
            df[0], df[4], df[8] = np.append(t, quiet) * 10**6, np.append(c, np.full(len(quiet), 9.0)), np.append(np.ones(len(t), int), 0 * quiet)
            with zipfile.ZipFile(raw / f"binance/{sym}/{sym}-1s-{d}.zip", "w") as z:
                z.writestr("x.csv", df.sort_values(0).to_csv(index=False, header=False))

    ds, first = study.days(BEFORE[0], AFTER[1]), study.day_end(date(2025, 1, 10))
    ts = np.arange(first + 12, study.day_end(AFTER[1]) + 1, 12)
    ts = ts[rng.random(len(ts)) > 0.01]  # missed slots
    snap, steps = {}, {}
    for pool, cut in (("005", 0.25), ("030", 1 / 6)):
        s = 1e6 / second[first - zero] ** 0.5
        snap[pool] = {"sqrt_price_x96": str(int(s * 2**96)), "liquidity": str(10**19)}
        s, rows = int(snap[pool]["sqrt_price_x96"]) / 2**96, []
        for t in ts.tolist():
            m, band = 1e6 / second[t - zero] ** 0.5, 1 - (FEE / 2 if pool == "005" else 0.0015)
            new = max(min(s, m / band), m * band)
            if new != s:
                up = new > s
                paid = 5e-4 * (new - s if up else 1 / new - 1 / s)
                rows.append((t, int(up), s, new, paid * (1 - cut if t > study.day_end(date(2025, 1, 17)) else 1), paid))
                s = new
        steps[pool] = df = pd.DataFrame(rows, columns=["ts", "token", "start", "end", "kept", "paid"])
        for kind in (pool, f"{pool}_liquidity"):
            (raw / "replay" / kind).mkdir(parents=True)
        for d in ds:
            e = study.day_end(d)
            df[(df["ts"] > e - 86400) & (df["ts"] <= e)].to_parquet(raw / f"replay/{pool}/{d}.parquet")
            pd.DataFrame({"ts": [e - 86400 + 12], "liquidity": [1e19 * (1 + d.day)]}).to_parquet(raw / f"replay/{pool}_liquidity/{d}.parquet")
    (raw / "chain").mkdir()
    (raw / "chain/snapshot.json").write_text(json.dumps(snap))
    marks = np.arange(first, study.day_end(AFTER[1]) + 1, 300)
    base_fee = {int(m): int(1e9 + 1e6 * i) for i, m in enumerate(marks)}
    (raw / "chain/base_fees.json").write_text(json.dumps({str(m): [7, m - 12, f] for m, f in base_fee.items()}))
    (root / "results").mkdir()

    with pytest.MonkeyPatch.context() as mp:
        for mod in (study, build_daily, check_prices):
            mp.setattr(mod, "BEFORE", BEFORE)
            mp.setattr(mod, "AFTER", AFTER)
        for mod in (data, build_daily, check_prices):
            mp.setattr(mod, "RAW", raw)
        for mod in (data, check_prices):
            mp.setattr(mod, "PRICES", raw / "price_grid.npz")
        mp.setattr(check_prices, "OUT", root / "results/c9_clock.json")
        mp.setattr(check_prices, "ProcessPoolExecutor", ThreadPoolExecutor)
        mp.setattr(build_daily, "ROOT", root)
        mp.setattr(build_daily, "OUT", root / "data/derived")
        mp.setattr(build_daily, "FIRST", {"before": BEFORE[0], "after": AFTER[0]})
        mp.setattr(make_results, "ROOT", root)
        check_prices.main()
        build_daily.main()
        make_results.main([])
        make_results.main(["--check"])
        windows = {w: study.window(w) for w in ("before", "after")}

    def price_at(times, name="main"):
        t, c = trades["ETHUSDT" if name == "ETHUSDT" else "ETHUSDC"]
        return c[np.searchsorted(t, np.asarray(times) + SHIFT.get(name, 0), side="left") - 1]  # strictly before t

    def s_at(times, pool="005"):
        e = steps[pool]
        i = np.searchsorted(e["ts"], times, side="right")
        return np.append(e["start"][0], e["end"])[i]

    daily = pd.read_csv(root / "data/derived/daily.csv", dtype={"pool": str})
    return dict(root=root, windows=windows, price_at=price_at, s_at=s_at, steps=steps, base_fee=base_fee, daily=daily,
                results=json.loads((root / "results/results.json").read_text()))


def rows(world, w, pool, position):
    d = world["daily"]
    return d[(d["window"] == w) & (d["pool"] == pool) & (d["position"] == position)].reset_index(drop=True)


def test_c9_medians(world):
    r = json.loads((world["root"] / "results/c9_clock.json").read_text())
    for w, (a, b) in world["windows"].items():
        t = np.arange(a, b + 1, 300)
        pool = np.log(1e12 / world["s_at"](t) ** 2)
        for name, d in (("correct", 0), ("5min_earlier", -300), ("5min_later", 300), ("1h_earlier", -3600), ("1h_later", 3600)):
            assert r[w]["median_absolute_log_gap"][name] == pytest.approx(np.median(abs(pool - np.log(world["price_at"](t + d)))), rel=1e-9)


@pytest.mark.parametrize("w", ["before", "after"])
@pytest.mark.parametrize("pool", ["005", "030"])
def test_full_range_days_against_direct_sums(world, w, pool):
    a, b = world["windows"][w]
    got = rows(world, w, pool, "full")
    first = {"before": BEFORE, "after": AFTER}[w][0]
    assert got["day"].tolist() == [str(d) for d in study.days(first, {"before": BEFORE, "after": AFTER}[w][1])]
    top = {"005": 887270, "030": 887220}[pool]
    s_low, s_high = sqrt_at(-top) / 2**96, sqrt_at(top) / 2**96
    s0, P0 = world["s_at"](a, pool), world["price_at"](a)
    L = 100_000 / ((s0 - s_low) * 1e-18 * P0 + (1 / s0 - 1 / s_high) * 1e-6)
    e = world["steps"][pool]
    for i in range(len(got)):
        lo, hi = a + i * 86400, a + (i + 1) * 86400
        for col, step in (("block", 12), ("1min", 60), ("5min", 300), ("1h", 3600)):
            t = np.arange(lo, hi + 1, step)
            s = world["s_at"](t, pool)
            for name in SERIES if col == "5min" else ["main"]:
                P = world["price_at"](t, name)
                want = -L * (1e-18 * (np.diff(s) * P[1:]).sum() + 1e-6 * np.diff(1 / s).sum())
                assert got[f"lvr_{col}" + ("" if name == "main" else f"_{name}")][i] == pytest.approx(want, rel=1e-6), (col, name)
        x = e[(e["ts"] > lo) & (e["ts"] <= hi)]
        for name in SERIES:
            value = np.where(x["token"] == 1, 1e-18 * world["price_at"](x["ts"], name), 1e-6)
            for kind in ("kept", "paid"):
                assert got[f"fees_{kind}" + ("" if name == "main" else f"_{name}")][i] == pytest.approx((x[kind] * value).sum() * L, rel=1e-9)
        t = np.arange(lo, hi + 1, 300)
        P = world["price_at"](t)
        assert got["formula_5min"][i] == pytest.approx((L * 1e-12 * P[:-1] ** 0.5 / 4 * np.diff(np.log(P)) ** 2).sum(), rel=1e-9)


@pytest.mark.parametrize("w", ["before", "after"])
def test_each_recentring_pays_its_own_base_fee_and_price(world, w):
    a, b = world["windows"][w]
    got = rows(world, w, "005", "1%")
    pos = window_positions(a, b, world["s_at"], world["price_at"], WIDTHS["1%"], 10)
    want, count = np.zeros(6), np.zeros(6)
    for p in pos[1:]:
        lo, hi = bounds(*[(q.lower, q.upper) for q in pos if q.end == p.start][0])
        assert not lo <= world["s_at"](p.start) <= hi
        i = (p.start - a - 1) // 86400
        count[i] += 1
        want[i] += 750_000 * (world["base_fee"][p.start] + 0.25e9) * 1e-18 * world["price_at"](p.start)
    assert count.sum() >= 5
    assert got["recentrings"].tolist() == count.tolist() and got["swap_cost"].tolist() == (25 * count).tolist()
    assert got["gas_cost"].tolist() == pytest.approx(want.tolist(), rel=1e-9)


def test_results_use_the_right_columns(world):
    r, shares = world["results"], pd.read_csv(world["root"] / "data/derived/liquidity_share.csv", dtype={"pool": str})
    rng = np.random.default_rng(20251227)
    draws = {w: draw_days(rng, 6, 7) for w in ("before", "after")}
    for w in ("before", "after"):
        for k in make_results.KEYS:
            pool, name = k.split()
            g, x = rows(world, w, pool, name), r["windows"][w][k]
            total = g.drop(columns=["window", "pool", "position", "day"]).sum()
            for n in ("block", "1min", "5min", "1h"):
                assert x["R_net_by_interval"][n] == pytest.approx(total["fees_kept"] / total[f"lvr_{n}"])
            for n in SERIES[1:]:
                assert x["R_net_by_price"][n] == pytest.approx(total[f"fees_kept_{n}"] / total[f"lvr_5min_{n}"])
                assert x["lvr_change_by_price"][n]["value"] == pytest.approx(total[f"lvr_5min_{n}"] / total["lvr_5min"] - 1)
            assert x["R_gross"]["value"] == pytest.approx(total["fees_paid"] / total["lvr_5min"])
            assert x["hedged_usd_per_day"]["value"] == pytest.approx((total["fees_kept"] - total["lvr_5min"]) / 6)
            assert x["costs_over_lvr"]["value"] == pytest.approx((total["swap_cost"] + total["gas_cost"]) / total["lvr_5min"])
            f = rows(world, w, pool, "full")
            q = lambda t: t["fees_kept"].to_numpy()[draws[w]].sum(1) / t["lvr_5min"].to_numpy()[draws[w]].sum(1)
            assert x["R_net_over_full_range"]["ci95"] == pytest.approx(interval(q(g) / q(f)))
            s = shares[(shares["window"] == w) & (shares["pool"] == pool) & (shares["position"] == name)].iloc[0]
            assert x["liquidity_share"]["$1,000,000"]["max"] == pytest.approx(10 * s["max_share"])
            if name == "full":
                assert r["C7"][pool][w] == pytest.approx(total["lvr_5min"] / total["formula_5min"] - 1)
    a = shares[(shares["pool"] == "005") & (shares["position"] == "full")].set_index("window")["max_share"]
    assert a["before"] > 1.4 * a["after"]  # the fake pool is deeper after, so the windows can be told apart
