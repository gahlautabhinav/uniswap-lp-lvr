"""Write README.md from the committed results. `--check` fails if README.md is not exactly what the results give."""
import argparse
import json
from pathlib import Path

import pandas as pd

from make_charts import ROLL, rolling

ROOT = Path(__file__).resolve().parents[1]
RANGES = {"005 full": "0.05%, full range", "005 20%": "0.05%, ±20%", "005 5%": "0.05%, ±5%", "005 1%": "0.05%, ±1%",
          "030 full": "0.30%, full range"}


def ci(e, f=".2f"):
    return f"{e['value']:{f}} ({e['ci95'][0]:{f}} to {e['ci95'][1]:{f}})"


def usd(x):
    return f"{'−' if x < 0 else ''}${abs(x):,.2f}"


def load(name):
    return json.loads((ROOT / f"results/{name}.json").read_text(encoding="utf-8"))


def spike():
    """How much of the gas of the ±20% position before the switch fell on its most expensive day."""
    d = pd.read_csv(ROOT / "data/derived/daily.csv", dtype={"pool": str})
    d = d[(d["window"] == "before") & (d["pool"] == "005") & (d["position"] == "20%")]
    top = d.loc[d["gas_cost"].idxmax()]
    return top["day"], int(top["recentrings"]), top["gas_cost"], d["gas_cost"].sum()


def spread():
    """Lowest and highest rolling ratio in each window, as drawn in the second chart."""
    s = rolling(pd.read_csv(ROOT / "data/derived/daily.csv", dtype={"pool": str}))
    return {w: (v.min(), v.max()) for w, (_, v) in s.items()}


def wording_fits(r):
    """The sentences below were written for these findings. Stop if a rebuild ever changes them."""
    m, P = r["main_result"], r["predictions"]
    has_one = lambda ci95: ci95[0] <= 1 <= ci95[1]
    blocks = {n: has_one(b["R_net_after_over_before"]) for n, b in r["other_block_lengths"].items()}
    return (blocks == {"1 days": False, "14 days": True, "28 days": True}
            and m["R_net_after_over_before"]["ci95"][1] < 1 and has_one(m["G"]["ci95"])
            and all(r["windows"][w]["005 full"]["R_net"]["ci95"][1] < 1 for w in ("before", "after"))
            and [k for k, p in P.items() if p["verdict"] == "miss"] == ["P6"])


def render():
    r, replay, engine, data = (load(n) for n in ("results", "replay_checks", "engine_checks", "data_checks"))
    if not wording_fits(r):
        raise SystemExit("the wording of the README no longer fits the results")
    m, W, P, C9 = r["main_result"], r["windows"], r["predictions"], r["C9"]
    before, after = W["before"]["005 full"], W["after"]["005 full"]
    change, G = m["R_net_after_over_before"], m["G"]
    b14, b28 = (r["other_block_lengths"][n]["R_net_after_over_before"] for n in ("14 days", "28 days"))
    short = r["before_window_cut_at_2025-11-09"]
    hits = sum(p["verdict"] == "hit" for p in P.values())
    day, n_day, gas_day, gas_all = spike()
    roll = spread()
    if not all(lo < 1 < hi for lo, hi in roll.values()):
        raise SystemExit("the wording on the rolling chart no longer fits")
    c1, c2 = replay["C1_daily_fee_growth"], replay["C2_liquidity_and_tick"]
    daily = sum(x["compared"] for x in c1.values()), sum(x["exactly_equal"] for x in c1.values())
    swaps = sum(x["swaps"] for x in c2.values())
    inside = replay["C1_growth_inside_ranges"]
    c4 = max(x["gap_over_lvr"] for x in engine["C4_hedged_cash"].values())
    c6 = data["C6_binance"]
    gap = {w: {k: v * 1e4 for k, v in C9[w]["median_absolute_log_gap"].items()} for w in ("before", "after")}
    p5, p6, p7, p8 = (P[k]["seen"] for k in ("P5", "P6", "P7", "P8"))
    worst5 = p5["after"]["005 1%"]
    largest_p8 = max(abs(v["value"]) for w in p8.values() for v in w.values())
    vol = r["volatility_days"]
    share = lambda w, k: W[w][k]["liquidity_share"]["$100,000"]
    flagged = lambda w: ", ".join("±" + k.split()[1] for k in RANGES if share(w, k)["dollar_amounts_not_realistic"])
    cost_cells = lambda k: ("no re-centring | no re-centring" if k.endswith("full") else
                            " | ".join(ci(W[w][k]["R_net_after_costs"]) for w in ("before", "after")))
    rows = "\n".join(f"| {label} | {ci(W['before'][k]['R_net'])} | {ci(W['after'][k]['R_net'])} | {cost_cells(k)} |"
                     for k, label in RANGES.items())
    interval = lambda w, n: f"{W[w]['005 full']['R_net_by_interval'][n]:.2f}"
    price = lambda w, n: f"{W[w]['005 full']['R_net_by_price'][n]:.2f}"
    verdict = lambda k: "hit" if P[k]["verdict"] == "hit" else "**miss**"

    return f"""# uniswap-lp-lvr

**Do the fees that Uniswap v3 liquidity providers (LPs) earn cover what they lose to arbitrageurs, and what changed when the protocol started keeping a quarter of those fees?**

A measurement study of USDC/WETH on Ethereum: {r['days']['before']} days before and {r['days']['after']} days after the fee switch of 27 December 2025.

## Result

`R_net` is the fees an LP keeps divided by LVR (loss-versus-rebalancing, what the LP loses to arbitrage). Below 1, fees do not cover the loss. Brackets are 95% intervals.

![Fees kept by LPs divided by LVR, before and after the switch. In the 0.05% pool every range is below 1 in both periods. In the 0.30% pool both intervals include 1.](results/charts/ratio.svg)

| Full range, 0.05% pool, 5-minute LVR | |
|---|---|
| `R_net` before the switch | **{ci(before['R_net'], '.3f')}** |
| `R_net` after the switch | **{ci(after['R_net'], '.3f')}** |
| After ÷ before | {ci(change, '.3f')} |
| of which the switch itself | {m['mechanical']} (arithmetic: a quarter of the fees is gone) |
| of which everything else, `G` | {ci(G, '.3f')} |

- **Fees did not cover LVR in either period.** Both intervals are below 1.
- **We do not claim a significant fall.** The after ÷ before interval is below 1 with the pre-registered 7-day blocks, but it includes 1 with 14-day blocks ({b14[0]:.2f} to {b14[1]:.2f}) and with 28-day blocks ({b28[0]:.2f} to {b28[1]:.2f}).
- **Only the {m['mechanical']} is attributed to the switch.** `G` covers volatility, volume, competing pools and liquidity. Its interval includes 1, so we cannot tell whether those changes helped or hurt.

### By pool and range

| Pool, range | `R_net` before | `R_net` after | After costs, before the switch | After costs, after the switch |
|---|---|---|---|---|
{rows}

Narrow ranges are re-centred at a 5-minute mark when the pool price is outside the range. Costs are a swap of half the position plus gas, for a $100,000 position. In the 0.30% pool the protocol keeps 1/6 of the fees, and both intervals include 1.

### How the answer moves

| Full range, 0.05% pool | Before | After |
|---|---|---|
| LVR every block | {interval('before', 'block')} | {interval('after', 'block')} |
| every minute | {interval('before', '1min')} | {interval('after', '1min')} |
| every 5 minutes (main) | {interval('before', '5min')} | {interval('after', '5min')} |
| every hour | {interval('before', '1h')} | {interval('after', '1h')} |
| ETHUSDT prices instead of ETHUSDC | {price('before', 'ETHUSDT')} | {price('after', 'ETHUSDT')} |

- With the before window cut at 9 November 2025, because the proposal became public that month, `R_net` before is {short['R_net_before']['value']:.2f} and `G` is {ci(short['G'])}.
- A delta-hedged LP who opened a full-range position with $100,000 made {usd(before['hedged_usd_per_day']['value'])} a day before the switch and {usd(after['hedged_usd_per_day']['value'])} a day after it, before hedging costs.

### Over time

![Rolling {ROLL}-day fees divided by LVR for the full range in the 0.05% pool, with the switch marked.](results/charts/rolling.svg)

The {ROLL}-day ratio moves a lot on both sides of the switch: from {roll['before'][0]:.2f} to {roll['before'][1]:.2f} before it and from {roll['after'][0]:.2f} to {roll['after'][1]:.2f} after it. So the average of either period hides long stretches above and below it. This chart is exploratory: it was added after the results and was not pre-registered.

All results: [results/tables.md](results/tables.md) and [results/results.json](results/results.json).

## Predictions

Eight predictions were written down and tagged (`git tag preregistration`) before this repo held any code: [docs/preregistration.md](docs/preregistration.md). **{hits} hit, {8 - hits} missed.**

| # | Prediction | Verdict | What we saw |
|---|---|---|---|
| P1 | After the switch, the whole interval of `R_net` is below 1 | {verdict('P1')} | upper end {P['P1']['seen']['ci95'][1]:.3f} |
| P2 | `R_net` before is below 1 | {verdict('P2')} | {P['P2']['seen']['value']:.3f} |
| P3 | `G` is between 0.75 and 1.33 | {verdict('P3')} | {G['value']:.3f}; its interval reaches {G['ci95'][1]:.3f} |
| P4 | The 0.30% pool has the higher gross ratio in both periods | {verdict('P4')} | {W['before']['030 full']['R_gross']['value']:.2f} against {before['R_gross']['value']:.2f}, then {W['after']['030 full']['R_gross']['value']:.2f} against {after['R_gross']['value']:.2f} |
| P5 | Before costs, every width is within 10% of full range | {verdict('P5')}, only just | ±1% after the switch: {worst5['value']:.3f} of full range against a limit of 0.90, interval {worst5['ci95'][0]:.2f} to {worst5['ci95'][1]:.2f} |
| P6 | Re-centring costs are 5–20% of LVR at ±1%, under 5% at ±5%, under 2% at ±20% | {verdict('P6')} | ±20% before the switch: {p6['before']['005 20%']['value']:.2%} |
| P7 | `R_net` is lower on high-volatility days than on low ones, in both periods | {verdict('P7')} | {p7['before']['high']['value']:.2f} against {p7['before']['low']['value']:.2f}, then {p7['after']['high']['value']:.2f} against {p7['after']['low']['value']:.2f} (these last two intervals overlap) |
| P8 | Reading prices 2 seconds earlier or later moves LVR by less than 3% | {verdict('P8')} | at most {largest_p8:.1%} |

**Why P6 missed:** ${gas_day:,.0f} of the ${gas_all:,.0f} gas that the ±20% position paid before the switch fell on one day, {day}, in {n_day} re-centrings during a gas-price spike. The other parts of P6 held.

## Cautions

- **P1 and P2 are weak tests.** They leaned on published numbers for the same pool.
- **The after window was calmer.** By the before window's cut-offs it has {vol['after'][0]} low- and {vol['after'][2]} high-volatility days, against {vol['before'][0]} and {vol['before'][2]} before.
- **Dollar amounts for narrow ranges are not realistic.** We assume the position does not change the swaps. We flag a $100,000 position if it ever holds more than 5% of the pool's active liquidity. Flagged ranges before the switch: {flagged('before')}. After it: {flagged('after')}, where ±1% peaks at {share('after', '005 1%')['max']:.0%}.
- **Not blind to earlier work.** The pre-registration lists what we had seen, including a study that overlaps three months of the after window.

Limits stated in advance:

- These are standard positions, not the returns of real LPs.
- Two pools, one token pair, one chain.
- Binance is a reference, not "the" price, and ETHUSDC is thinner than ETHUSDT.
- Before and after differ in much more than the switch.
- Hedging costs are not included.

## Method

- **Fees:** every swap is replayed in integers through a rebuilt tick book, including swaps that cross ticks, flash loans and the protocol's cut.
- **LVR:** the ETH held at the start of an interval × the change in the Binance price, minus the change in the position's value. It is measured before fees, so no fee is counted twice. Derivation: [docs/derivation.md](docs/derivation.md).
- **Intervals:** block bootstrap over days, 7-day blocks, 10,000 draws, fixed seed.

### Self-audit

These checks are our own. No outside party has reviewed the code or the results.

| # | Check | Result |
|---|---|---|
| C1 | Fee growth per day against the pool's own counters | {daily[1]:,} of {daily[0]:,} exactly equal |
| C1 | Fee growth inside real tick ranges | {inside['exactly_equal']} of {inside['compared']} exactly equal |
| C2 | Liquidity and tick after every swap | liquidity {sum(x['liquidity_equal'] for x in c2.values()):,} and tick {sum(x['tick_equal'] for x in c2.values()):,} of {swaps:,} equal |
| C3 | LVR code against the formula, simulated prices | {abs(engine['C3_full_range_formula']['relative_error']):.2%} off, limit 0.5% |
| C4 | Fees − LVR against a separate hedged cash account, simulated prices | gap {c4:.0e} of LVR, limit 1e-09 |
| C5 | Events from a second node, random samples | {data['C5_second_node']['identical']} of {data['C5_second_node']['samples']} identical |
| C6 | Binance files against published checksums | {c6['files_checked'] - len(c6['checksum_mismatches']):,} of {c6['files_checked']:,} match; {c6['ETHUSDC']['days_with_no_trade_over_60s']} ETHUSDC days have a stretch of over 60 seconds without a trade ([list](results/binance_gaps.csv)) |
| C7 | Measured LVR against the formula, real prices | {r['C7']['005']['before']:+.1%} before, {r['C7']['005']['after']:+.1%} after, limit 10% |
| C8 | Swap count against a published one | {data['C8_swap_count']['ours']:,}, published {data['C8_swap_count']['published']:,} |
| C9 | Median gap between pool and Binance price | {gap['before']['correct']:.1f} bp before, {gap['after']['correct']:.1f} bp after; at least {min(gap[w][k] for w in gap for k in gap[w] if k.startswith('5min')):.1f} bp when shifted by 5 minutes |

### Choices settled before the real run

The pre-registration left 15 choices open. They were dated and committed before any real fee or LVR total was computed, and no rule, prediction or tolerance changed. Full text: [docs/preregistration-amendments.md](docs/preregistration-amendments.md).

1. Share of active liquidity: at 5-minute marks with the price in range.
2. One-block interval: every 12-second slot; a missed slot adds zero.
3. Shifted and ETHUSDT prices: positions stay those of the main run.
4. Quiet seconds: the last candle with a trade counts.
5. Costs: on the day of the re-centring mark.
6. Other position sizes: scaled from the $100,000 run.
7. Bootstrap: one set of day draws for all quantities, restarted from the seed for each block length.
8. Volatility cut-offs: quantiles of the before days; ties go to the lower group.
9. Shorter before window: 9 November 2025 is its last day.
10. C7: judged on full range in the 0.05% pool.
11. C9: every 5-minute mark, with the Binance price shifted.
12. Prediction limits: "between" includes the ends, "under" does not.
13. P6: swap cost plus gas at the main gas setting.
14. Hedged LP: mean per day, its interval and the share of days above zero.
15. P5, P6 and P8: intervals from the same 7-day draws.

## Related work

- **Closest:** Eric Falkenstein, [Uniswap LPs Losing More After Fee Switch](https://efalken.substack.com/p/uniswap-lps-losing-more-after-fee) (August 2026), tracks LP costs over fees for 22 pools with hourly prices and reports that the ratio rose in 2026. We found it only after our results were in. Our study covers one pair and adds LVR at 5-minute marks, a fee replay checked against the chain, results by range width, intervals, and a split of the change into the cut and everything else.
- Wang, [arXiv 2607.08525](https://arxiv.org/abs/2607.08525): causal study of the same switch and how liquidity responded. It does not measure LVR.
- [uniswap-lp-economics](https://github.com/0xenriconagata/uniswap-lp-economics): fees against LVR in the same 0.05% pool, July to September 2026. C8 uses its swap count.
- Revert Finance, [What the Uniswap fee switch actually costs LPs](https://paragraph.com/@revertfinance/what-the-uniswap-fee-switch-actually-costs-lps): real positions against holding.
- Fritsch & Canidio, [arXiv 2404.05803](https://arxiv.org/abs/2404.05803): fees were about 80% of arbitrage losses in this pool in 2022–2023.
- Khaldoun, [arXiv 2608.13340](https://arxiv.org/abs/2608.13340): fees against variance in the 0.30% pool.
- Milionis, Moallemi, Roughgarden & Zhang, [arXiv 2208.06046](https://arxiv.org/abs/2208.06046): defines LVR.

## Reproduce

Python 3.10. The results and this README rebuild from the committed daily data, without a download:

```
python -m pip install -r requirements.txt
python -m pip install --no-deps -e .
python -m pytest
python scripts/make_results.py --check
python scripts/make_charts.py --check
python scripts/readme.py --check
```

CI runs the same commands and fails if a result, a chart or a number in this README differs. To start from the raw data (public sources, no key needed), run in this order:

```
python scripts/fetch_chain.py
python scripts/fetch_binance.py
python scripts/check_data.py
python scripts/check_engines.py
python scripts/replay.py
python scripts/fetch_base_fees.py
python scripts/check_prices.py
python scripts/build_daily.py
python scripts/make_results.py
python scripts/make_charts.py
python scripts/readme.py
```

Raw events and prices are not redistributed. The repo holds their checksums, and the fetch scripts stop if a download differs.

## AI assistance

Claude (Anthropic) helped with code and drafts: the implementation, the data and result scripts and their runs, code reviews by separate AI agents, and drafts of these docs. Abhinav Gahlaut chose the project, approved the pre-registered predictions and tolerances, and is responsible for the final work.

## Not advice

This is a measurement study. It uses no wallet, sends no transactions and recommends nothing.

## License

[MIT](LICENSE)
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    check = ap.parse_args().check
    text, path = render(), ROOT / "README.md"
    if not check:
        path.write_text(text, encoding="utf-8", newline="\n")
    elif not path.exists() or path.read_text(encoding="utf-8") != text:
        raise SystemExit("README.md differs from the results. Run scripts/readme.py")
    else:
        print("README.md matches the results")


if __name__ == "__main__":
    main()
