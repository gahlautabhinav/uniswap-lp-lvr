"""All results of the study from the committed daily tables. Needs no raw data. Writes results/results.json and tables.md.

`--check` rebuilds them and fails if the committed files differ.
"""
import argparse
import json
from math import isclose
from pathlib import Path

import numpy as np
import pandas as pd

from lp_lvr.stats import SEED, draw_days, interval, ratio

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = ("before", "after")
KEYS = ["005 full", "005 20%", "005 5%", "005 1%", "030 full"]
CUT = {"005": 1 / 4, "030": 1 / 6}
SHORT_BEFORE_LAST_DAY = "2025-11-09"
OTHER_PRICES = ["2s_earlier", "2s_later", "4s_later", "12s_later", "ETHUSDT"]


def entry(point, draws):
    """Point value and interval. Only volatility groups can be missing from a draw; such draws are left out and counted."""
    if np.isnan(point):
        return {"value": None, "ci95": None}
    empty = np.isnan(draws)
    return {"value": float(point), "ci95": interval(draws[~empty]), **({"draws_without_such_days": int(empty.sum())} if empty.any() else {})}


def make_draws(sizes, block):
    """One set of day draws per window, before first."""
    rng = np.random.default_rng(SEED)
    return {w: draw_days(rng, sizes[w], block) for w in WINDOWS}


def change(d, draws, pool):
    """After over before for full range, split into the protocol's cut and everything else."""
    out = {}
    r = {(w, k): ratio(d[w, f"{pool} full"][f"fees_{k}"], d[w, f"{pool} full"]["lvr_5min"], draws[w])
         for w in WINDOWS for k in ("kept", "paid")}
    for label, k in (("R_net_after_over_before", "kept"), ("G", "paid")):
        out[label] = entry(r["after", k][0] / r["before", k][0], r["after", k][1] / r["before", k][1])
    out["mechanical"] = 1 - CUT[pool]
    out["split_error"] = out["R_net_after_over_before"]["value"] / (out["mechanical"] * out["G"]["value"]) - 1
    lo, hi = out["G"]["ci95"]
    out["reading"] = ("other changes offset part of the cut" if lo > 1 else "other changes made it worse" if hi < 1
                      else "we cannot tell")
    return out


def over_full(d, w, k, draws):
    """R_net of a position relative to full range in the same pool, on the same days."""
    a, b = (ratio(d[w, key]["fees_kept"], d[w, key]["lvr_5min"], draws) for key in (k, k.split()[0] + " full"))
    return entry(a[0] / b[0], a[1] / b[1])


def summarise(daily, variance, shares, c9):
    """daily: one row per window, pool, position and day."""
    d = {(w, f"{p} {n}"): {c: g[c].to_numpy() for c in g.columns[4:]} for (w, p, n), g in daily.groupby(["window", "pool", "position"])}
    day = {w: g["day"].to_numpy() for w, g in variance.groupby("window")}
    rv = {w: g["realised_variance"].to_numpy() for w, g in variance.groupby("window")}
    sizes = {w: len(day[w]) for w in WINDOWS}
    draws = make_draws(sizes, 7)
    out = {"days": sizes, "main_result": change(d, draws, "005"), "comparison_pool_0.30%": change(d, draws, "030")}

    cuts = np.quantile(rv["before"], [1 / 3, 2 / 3])
    group = {w: np.searchsorted(cuts, rv[w], side="left") for w in WINDOWS}  # a day equal to a cut-off goes lower
    out["volatility_days"] = {w: np.bincount(group[w], minlength=3).tolist() for w in WINDOWS}

    out["windows"] = {}
    for w in WINDOWS:
        for k in KEYS:
            x, i = d[w, k], draws[w]
            loss, kept, cost = x["lvr_5min"], x["fees_kept"], x["swap_cost"] + x["gas_cost"]
            hedged = kept - loss
            r = {"R_net": entry(*ratio(kept, loss, i)), "R_gross": entry(*ratio(x["fees_paid"], loss, i)),
                 "recentrings": int(x["recentrings"].sum()),
                 "costs_over_lvr": entry(*ratio(cost, loss, i)),
                 "R_net_over_full_range": over_full(d, w, k, i),
                 "R_net_after_costs": entry(*ratio(kept - cost, loss, i)),
                 "R_net_after_costs_by_size_and_gas": {
                     f"${size:,} gas x{g}": float(((kept - x["swap_cost"]) * size / 1e5 - g * x["gas_cost"]).sum() / (loss.sum() * size / 1e5))
                     for size in (10_000, 100_000, 1_000_000) for g in (0.5, 1, 2)},
                 "hedged_usd_per_day": {**entry(hedged.mean(), hedged[i].mean(1)), "share_of_days_above_zero": float((hedged > 0).mean())},
                 "R_net_by_interval": {n: float(kept.sum() / x[f"lvr_{n}"].sum()) for n in ("block", "1min", "5min", "1h")},
                 "R_net_by_price": {n: float(x[f"fees_kept_{n}"].sum() / x[f"lvr_5min_{n}"].sum()) for n in OTHER_PRICES},
                 "lvr_change_by_price": {n: entry(*(v - 1 for v in ratio(x[f"lvr_5min_{n}"], loss, i))) for n in OTHER_PRICES},
                 "R_net_by_volatility": {n: entry(*ratio(kept * (group[w] == j), loss * (group[w] == j), i))
                                         for j, n in enumerate(("low", "middle", "high"))}}
            s = shares[(shares["window"] == w) & (shares["pool"] + " " + shares["position"] == k)].iloc[0]
            r["liquidity_share"] = {f"${v:,}": {"median": float(s["median_share"] * v / 1e5), "max": float(s["max_share"] * v / 1e5),
                                                "dollar_amounts_not_realistic": bool(s["max_share"] * v / 1e5 > 0.05)}
                                    for v in (10_000, 100_000, 1_000_000)}
            out["windows"].setdefault(w, {})[k] = r

    out["other_block_lengths"] = {}
    for b in (1, 14, 28):
        c = change(d, make_draws(sizes, b), "005")
        out["other_block_lengths"][f"{b} days"] = {k: c[k]["ci95"] for k in ("R_net_after_over_before", "G")}
    keep = day["before"] <= SHORT_BEFORE_LAST_DAY
    short = {key: ({c: v[keep] for c, v in x.items()} if key[0] == "before" else x) for key, x in d.items()}
    n = {"before": int(keep.sum()), "after": sizes["after"]}
    i = make_draws(n, 7)
    out["before_window_cut_at_2025-11-09"] = {"days": n["before"], **change(short, i, "005"), "R_net_before": entry(
        *ratio(short["before", "005 full"]["fees_kept"], short["before", "005 full"]["lvr_5min"], i["before"]))}

    out["C7"] = {p: {w: float(d[w, f"{p} full"]["lvr_5min"].sum() / d[w, f"{p} full"]["formula_5min"].sum() - 1) for w in WINDOWS}
                 for p in ("005", "030")}
    out["C7"]["pass"] = all(abs(out["C7"]["005"][w]) <= 0.10 for w in WINDOWS)
    out["C9"] = c9
    out["predictions"] = verdicts(out)
    return out


def verdicts(r):
    """P1 to P8 exactly as pre-registered. A prediction is a hit only if every part holds, in both windows."""
    W, main = r["windows"], "005 full"
    G = r["main_result"]["G"]
    P = {}

    def add(name, claim, hit, seen):
        P[name] = {"prediction": claim, "verdict": "hit" if hit else "miss", "seen": seen}

    x = W["after"][main]["R_net"]
    add("P1", "after the switch the whole 95% interval of R_net is below 1", x["ci95"][1] < 1, x)
    x = W["before"][main]["R_net"]
    add("P2", "R_net before the switch is below 1", x["value"] < 1, x)
    add("P3", "G is between 0.75 and 1.33", 0.75 <= G["value"] <= 1.33,
        {**G, "interval_inside_0.75_to_1.33": bool(0.75 <= G["ci95"][0] and G["ci95"][1] <= 1.33)})
    x = {w: {k: W[w][k]["R_gross"] for k in (main, "030 full")} for w in WINDOWS}
    add("P4", "the 0.30% pool has a higher R_gross in both windows",
        all(x[w]["030 full"]["value"] > x[w][main]["value"] for w in WINDOWS), x)
    x = {w: {k: W[w][k]["R_net_over_full_range"] for k in KEYS[1:4]} for w in WINDOWS}
    add("P5", "before costs, R_net at each width is within 10% of full range in each window",
        all(0.90 <= v["value"] <= 1.10 for w in WINDOWS for v in x[w].values()), x)
    x = {w: {k: W[w][k]["costs_over_lvr"] for k in KEYS[1:4]} for w in WINDOWS}
    add("P6", "costs are 5-20% of LVR at 1%, under 5% at 5% and under 2% at 20%",
        all(0.05 <= x[w]["005 1%"]["value"] <= 0.20 and x[w]["005 5%"]["value"] < 0.05 and x[w]["005 20%"]["value"] < 0.02 for w in WINDOWS), x)
    x = {w: {k: W[w][main]["R_net_by_volatility"][k] for k in ("low", "high")} for w in WINDOWS}
    add("P7", "R_net is lower on high-volatility days than on low ones, in both windows",
        all(None not in (x[w]["high"]["value"], x[w]["low"]["value"]) and x[w]["high"]["value"] < x[w]["low"]["value"] for w in WINDOWS), x)
    x = {w: {k: W[w][main]["lvr_change_by_price"][k] for k in ("2s_earlier", "2s_later")} for w in WINDOWS}
    add("P8", "reading the price 2 seconds earlier or later changes LVR by less than 3%, in each window",
        all(abs(v["value"]) < 0.03 for w in WINDOWS for v in x[w].values()), x)
    return P


def tables(r):
    ci = lambda e, f=".3f": f"{e['value']:{f}} ({e['ci95'][0]:{f}} to {e['ci95'][1]:{f}})"
    m, W = r["main_result"], r["windows"]
    L = ["# Results", "", "Written by `scripts/make_results.py`. Brackets are 95% intervals.", "",
         "## Main result: full range, 0.05% pool, 5-minute LVR", "", "| | |", "|---|---|",
         f"| R_net before | {ci(W['before']['005 full']['R_net'])} |", f"| R_net after | {ci(W['after']['005 full']['R_net'])} |",
         f"| After ÷ before | {ci(m['R_net_after_over_before'])} |", f"| Mechanical part | {m['mechanical']} |",
         f"| G, everything else | {ci(m['G'])}: {m['reading']} |", "",
         "## By position", "", "| Window | Pool, range | R_net | R_gross | Costs ÷ LVR | R_net after costs | Largest share of liquidity |",
         "|---|---|---|---|---|---|---|"]
    for w in WINDOWS:
        for k in KEYS:
            x = W[w][k]
            s = x["liquidity_share"]["$100,000"]
            L.append(f"| {w} | {k} | {ci(x['R_net'])} | {ci(x['R_gross'])} | {ci(x['costs_over_lvr'], '.2%')} | {ci(x['R_net_after_costs'])} | "
                     f"{s['max']:.2%}{' (dollar amounts not realistic)' if s['dollar_amounts_not_realistic'] else ''} |")
    L += ["", "## Predictions", "", "| | Prediction | Verdict |", "|---|---|---|"]
    L += [f"| {k} | {p['prediction']} | {p['verdict']} |" for k, p in r["predictions"].items()]
    return "\n".join(L) + "\n"


def same(a, b):
    """Equal up to the last digits of a float, which may differ between machines."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, float) and isinstance(b, float):
        return isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
    return type(a) is type(b) and a == b


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    check = ap.parse_args(argv).check
    src = ROOT / "data/derived"
    text = {"pool": str}
    r = summarise(pd.read_csv(src / "daily.csv", dtype=text), pd.read_csv(src / "realised_variance.csv"),
                  pd.read_csv(src / "liquidity_share.csv", dtype=text), json.loads((ROOT / "results/c9_clock.json").read_text()))
    if check:
        if not same(json.loads(json.dumps(r)), json.loads((ROOT / "results/results.json").read_text())):
            raise SystemExit("results/results.json differs from data/derived")
        if tables(r) != (ROOT / "results/tables.md").read_text(encoding="utf-8"):
            raise SystemExit("results/tables.md differs from data/derived")
        print("results match data/derived")
        return
    (ROOT / "results/results.json").write_text(json.dumps(r, indent=1) + "\n", newline="\n")
    (ROOT / "results/tables.md").write_text(tables(r), encoding="utf-8", newline="\n")
    print(tables(r))


if __name__ == "__main__":
    main()
