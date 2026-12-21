"""Statistics, verdicts and the whole path from simulated blocks to the results table."""
import copy
import json

import make_results
import numpy as np
import pandas as pd
import pytest
from check_prices import verdict
from make_results import KEYS, OTHER_PRICES, summarise, tables, verdicts

from lp_lvr import stats
from lp_lvr.measure import WIDTHS, measure, realised_variance, window_positions
from lp_lvr.simulate import arbitraged_pool, market
from lp_lvr.stats import draw_days, interval, ratio
from lp_lvr.study import window


def test_draws_are_circular_blocks():
    d = draw_days(np.random.default_rng(0), 350, 7, 500)
    assert d.shape == (500, 350) and d.min() == 0 and d.max() == 349
    b = d.reshape(500, 50, 7)
    assert ((np.diff(b, axis=2) % 350) == 1).all() and (np.diff(b, axis=2) < 0).any()
    assert draw_days(np.random.default_rng(0), 303, 28, 10).shape == (10, 303)
    assert np.abs(np.bincount(d.ravel(), minlength=350) / 500 - 1).max() < 0.4  # every day about once per draw


def test_interval_matches_theory_on_independent_days():
    rng = np.random.default_rng(3)
    loss = np.full(350, 100.0)
    fee = 90 + 20 * rng.standard_normal(350)
    point, draws = ratio(fee, loss, draw_days(rng, 350, 7))
    lo, hi = interval(draws)
    assert point == pytest.approx(fee.mean() / 100)
    assert (hi - lo) / 2 == pytest.approx(1.96 * 0.2 / 350**0.5, rel=0.25)


def test_seed_draws_and_percentiles_are_the_registered_ones():
    assert (stats.SEED, stats.DRAWS) == (20251227, 10_000)
    assert interval(np.arange(1001.0)) == [25, 975]


def test_ratio_takes_fees_and_lvr_of_the_same_days():
    x = np.array([1.0, 2.0, 30.0])
    assert ratio(2 * x, x, np.array([[0, 1, 1], [2, 2, 0]]))[1].tolist() == [2, 2]


@pytest.fixture(scope="module")
def simulated():
    """28 simulated days per window. After the switch LPs keep 3/4 and 5/6 of the fees on the same kind of path."""
    rows, var, shares = [], [], []
    for n, w in enumerate(("before", "after")):
        a, days = window(w)[0], 28
        P = market(np.random.default_rng(n), days * 7200, 12, 0.65)
        s, (i, token, s0, s1, paid) = arbitraged_pool(P)
        t = a + 12 * np.arange(len(P))
        price_at, s_at = (lambda x, P=P, a=a: P[(x - a) // 12]), (lambda x, s=s, a=a: s[(x - a) // 12])
        prices = {"main": price_at, **{k: price_at for k in OTHER_PRICES}}
        for pool, cut in (("005", 1 / 4), ("030", 1 / 6)):
            steps = {"ts": t[i], "token": token, "start": s0, "end": s1, "paid": paid, "kept": paid * (1 - cut * n)}
            for name, width in WIDTHS.items() if pool == "005" else [("full", None)]:
                pos = window_positions(a, a + days * 86400, s_at, price_at, width, 10)
                df = measure(a, a + days * 86400, s_at, steps, prices, pos, {p.start: 10**9 for p in pos})
                df.insert(0, "day", pd.date_range(pd.Timestamp(a + 12, unit="s").date(), periods=days).strftime("%Y-%m-%d"))
                for c, v in (("position", name), ("pool", pool), ("window", w)):
                    df.insert(0, c, v)
                rows.append(df)
                shares.append([w, pool, name, len(pos), 0.01, 0.06 if name == "1%" else 0.02])
        var.append(pd.DataFrame({"window": w, "day": rows[-1]["day"], "realised_variance": realised_variance(a, a + days * 86400, price_at)}))
    return (pd.concat(rows, ignore_index=True), pd.concat(var, ignore_index=True),
            pd.DataFrame(shares, columns=["window", "pool", "position", "positions_opened", "median_share", "max_share"]))


@pytest.fixture(scope="module")
def result(simulated):
    return summarise(*simulated, {"pass": True})


def test_whole_path_on_simulated_blocks(simulated, result):
    daily = simulated[0]
    m = result["main_result"]
    g = daily[(daily["pool"] == "005") & (daily["position"] == "full")].groupby("window")[["fees_kept", "fees_paid", "lvr_5min"]].sum()
    assert result["windows"]["after"]["005 full"]["R_net"]["value"] == pytest.approx(g.loc["after", "fees_kept"] / g.loc["after", "lvr_5min"])
    assert m["mechanical"] == 0.75 and abs(m["split_error"]) < 1e-12
    assert abs(result["comparison_pool_0.30%"]["split_error"]) < 1e-12
    assert m["reading"] == "we cannot tell" and m["G"]["ci95"][0] < 1 < m["G"]["ci95"][1]
    for w in ("before", "after"):
        for k in KEYS:
            x = result["windows"][w][k]
            assert 0.6 < x["R_gross"]["value"] < 0.75  # as in the C4 simulation
            assert x["R_net_after_costs"]["value"] == pytest.approx(x["R_net"]["value"] - x["costs_over_lvr"]["value"])
            assert x["R_net_after_costs_by_size_and_gas"]["$100,000 gas x1"] == pytest.approx(x["R_net_after_costs"]["value"])
        assert abs(result["C7"]["005"][w]) < 0.1
        assert sum(result["volatility_days"][w]) == 28
        assert result["windows"][w]["005 1%"]["liquidity_share"]["$100,000"]["dollar_amounts_not_realistic"]
        assert not result["windows"][w]["005 1%"]["liquidity_share"]["$10,000"]["dollar_amounts_not_realistic"]
    json.dumps(result, allow_nan=False)
    assert "| P8 |" in tables(result)


def test_every_block_length_uses_its_own_draws(simulated, result):
    d = simulated[0]
    d = d[(d["pool"] == "005") & (d["position"] == "full")]
    for block, got in [(7, result["main_result"]["G"]["ci95"]), *((b, result["other_block_lengths"][f"{b} days"]["G"]) for b in (1, 14, 28))]:
        rng, r = np.random.default_rng(20251227), {}
        for w in ("before", "after"):
            g, i = d[d["window"] == w], draw_days(rng, 28, block)
            r[w] = g["fees_paid"].to_numpy()[i].sum(1) / g["lvr_5min"].to_numpy()[i].sum(1)
        assert got == pytest.approx(np.percentile(r["after"] / r["before"], [2.5, 97.5]).tolist())


def test_smaller_positions_pay_more_gas_per_dollar(result):
    x = result["windows"]["before"]["005 1%"]["R_net_after_costs_by_size_and_gas"]
    assert x["$10,000 gas x1"] < x["$100,000 gas x2"] < x["$100,000 gas x1"] < x["$1,000,000 gas x1"]


def test_volatility_groups_by_hand(simulated):
    daily, var, shares = (x.copy() for x in simulated)
    first = np.arange(28) + 1.5
    cut = np.quantile(first, 1 / 3)
    var["realised_variance"] = np.concatenate((first, np.full(28, cut)))  # equal to the cut-off: lower group
    r = summarise(daily, var, shares, {})
    assert cut == pytest.approx(10.5) and r["volatility_days"]["after"] == [28, 0, 0]
    assert sum(r["volatility_days"]["before"]) == 28 and r["volatility_days"]["before"][1] in (9, 10)
    x = {n: r["windows"]["before"]["005 full"]["R_net_by_volatility"][n]["value"] for n in ("low", "high")}
    g = daily[(daily["window"] == "before") & (daily["pool"] == "005") & (daily["position"] == "full")]
    assert x["high"] == pytest.approx(g["fees_kept"][-9:].sum() / g["lvr_5min"][-9:].sum())
    assert r["windows"]["after"]["005 full"]["R_net_by_volatility"]["high"]["value"] is None
    assert r["predictions"]["P7"]["verdict"] == "miss"


def hits():
    e = lambda v, lo=None, hi=None: {"value": v, "ci95": [lo if lo is not None else v - 0.1, hi if hi is not None else v + 0.1]}
    pos = {"R_net": e(0.7), "R_gross": e(0.9), "costs_over_lvr": e(0.01), "R_net_over_full_range": e(1.0), "R_net_by_volatility": {"low": e(0.9), "high": e(0.6)},
           "lvr_change_by_price": {"2s_earlier": e(-0.01), "2s_later": e(0.0)}}
    w = {k: copy.deepcopy(pos) for k in KEYS}
    w["005 1%"]["costs_over_lvr"] = e(0.05)
    w["030 full"]["R_gross"] = e(1.1)
    return {"main_result": {"G": e(1.0)}, "windows": {"before": w, "after": copy.deepcopy(w)}}


def test_verdicts_hit_and_each_condition_can_miss():
    r = hits()
    assert {p["verdict"] for p in verdicts(r).values()} == {"hit"}
    flips = [("P1", ("windows", "after", "005 full", "R_net", "ci95"), [0.6, 1.0]),
             ("P2", ("windows", "before", "005 full", "R_net", "value"), 1.0),
             ("P3", ("main_result", "G", "value"), 0.7499), ("P3", ("main_result", "G", "value"), 1.3301),
             ("P6", ("windows", "after", "005 5%", "costs_over_lvr", "value"), 0.05), ("P6", ("windows", "after", "005 20%", "costs_over_lvr", "value"), 0.02)]
    for w in ("before", "after"):
        flips += [("P4", ("windows", w, "030 full", "R_gross", "value"), 0.9),
                  ("P5", ("windows", w, "005 1%", "R_net_over_full_range", "value"), 1.101), ("P5", ("windows", w, "005 20%", "R_net_over_full_range", "value"), 0.899),
                  ("P6", ("windows", w, "005 1%", "costs_over_lvr", "value"), 0.2001), ("P6", ("windows", w, "005 1%", "costs_over_lvr", "value"), 0.0499),
                  ("P7", ("windows", w, "005 full", "R_net_by_volatility", "high", "value"), 0.9),
                  ("P8", ("windows", w, "005 full", "lvr_change_by_price", "2s_earlier", "value"), -0.03),
                  ("P8", ("windows", w, "005 full", "lvr_change_by_price", "2s_later", "value"), 0.03)]
    for name, where, value in flips:
        r = hits()
        x = r
        for k in where[:-1]:
            x = x[k]
        x[where[-1]] = value
        assert [k for k, p in verdicts(r).items() if p["verdict"] == "miss"] == [name], (name, where)


def test_c9_rule():
    good = {"correct": 4, "5min_earlier": 8, "5min_later": 9, "1h_earlier": 20, "1h_later": 17}
    assert verdict(good)
    for k, v in (("5min_later", 4), ("5min_earlier", 3), ("1h_later", 16), ("1h_earlier", 15)):
        assert not verdict({**good, k: v})


def test_shorter_before_window_keeps_9_november():
    assert make_results.SHORT_BEFORE_LAST_DAY == "2025-11-09"
    ds = pd.date_range("2025-01-11", periods=350).strftime("%Y-%m-%d")
    assert (ds <= make_results.SHORT_BEFORE_LAST_DAY).sum() == 303
