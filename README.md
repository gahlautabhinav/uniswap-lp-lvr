# uniswap-lp-lvr

**Do the fees that Uniswap v3 liquidity providers (LPs) earn cover what they lose to arbitrageurs, and what changed when the protocol started keeping a quarter of those fees?**

A measurement study of USDC/WETH on Ethereum: 350 days before and 350 days after the fee switch of 27 December 2025.

## Result

`R_net` is the fees an LP keeps divided by LVR (loss-versus-rebalancing, what the LP loses to arbitrage). Below 1, fees do not cover the loss. Brackets are 95% intervals.

![Fees kept by LPs divided by LVR, before and after the switch. In the 0.05% pool every range is below 1 in both periods. In the 0.30% pool both intervals include 1.](results/charts/ratio.svg)

| Full range, 0.05% pool, 5-minute LVR | |
|---|---|
| `R_net` before the switch | **0.890 (0.814 to 0.970)** |
| `R_net` after the switch | **0.749 (0.655 to 0.867)** |
| After ÷ before | 0.842 (0.713 to 0.995) |
| of which the switch itself | 0.75 (arithmetic: a quarter of the fees is gone) |
| of which everything else, `G` | 1.122 (0.951 to 1.327) |

- **Fees did not cover LVR in either period.** Both intervals are below 1.
- **We do not claim a significant fall.** The after ÷ before interval is below 1 with the pre-registered 7-day blocks, but it includes 1 with 14-day blocks (0.71 to 1.02) and with 28-day blocks (0.69 to 1.02).
- **Only the 0.75 is attributed to the switch.** `G` covers volatility, volume, competing pools and liquidity. Its interval includes 1, so we cannot tell whether those changes helped or hurt.

### By pool and range

| Pool, range | `R_net` before | `R_net` after | After costs, before the switch | After costs, after the switch |
|---|---|---|---|---|
| 0.05%, full range | 0.89 (0.81 to 0.97) | 0.75 (0.66 to 0.87) | no re-centring | no re-centring |
| 0.05%, ±20% | 0.87 (0.79 to 0.96) | 0.75 (0.65 to 0.87) | 0.84 (0.73 to 0.95) | 0.74 (0.65 to 0.86) |
| 0.05%, ±5% | 0.88 (0.81 to 0.96) | 0.72 (0.63 to 0.83) | 0.83 (0.74 to 0.93) | 0.69 (0.61 to 0.80) |
| 0.05%, ±1% | 0.89 (0.84 to 0.95) | 0.68 (0.61 to 0.75) | 0.80 (0.74 to 0.86) | 0.60 (0.54 to 0.68) |
| 0.30%, full range | 1.01 (0.96 to 1.08) | 1.01 (0.82 to 1.26) | no re-centring | no re-centring |

Narrow ranges are re-centred at a 5-minute mark when the pool price is outside the range. Costs are a swap of half the position plus gas, for a $100,000 position. In the 0.30% pool the protocol keeps 1/6 of the fees, and both intervals include 1.

### How the answer moves

| Full range, 0.05% pool | Before | After |
|---|---|---|
| LVR every block | 0.94 | 0.82 |
| every minute | 0.88 | 0.75 |
| every 5 minutes (main) | 0.89 | 0.75 |
| every hour | 0.93 | 0.80 |
| ETHUSDT prices instead of ETHUSDC | 0.89 | 0.75 |

- With the before window cut at 9 November 2025, because the proposal became public that month, `R_net` before is 0.86 and `G` is 1.16 (0.98 to 1.38).
- A delta-hedged LP who opened a full-range position with $100,000 made −$1.98 a day before the switch and −$2.65 a day after it, before hedging costs.

### Over time

![Rolling 28-day fees divided by LVR for the full range in the 0.05% pool, with the switch marked.](results/charts/rolling.svg)

The 28-day ratio moves a lot on both sides of the switch: from 0.66 to 1.17 before it and from 0.49 to 1.19 after it. So the average of either period hides long stretches above and below it. This chart is exploratory: it was added after the results and was not pre-registered.

All results: [results/tables.md](results/tables.md) and [results/results.json](results/results.json).

## Predictions

Eight predictions were written down and tagged (`git tag preregistration`) before this repo held any code: [docs/preregistration.md](docs/preregistration.md). **7 hit, 1 missed.**

| # | Prediction | Verdict | What we saw |
|---|---|---|---|
| P1 | After the switch, the whole interval of `R_net` is below 1 | hit | upper end 0.867 |
| P2 | `R_net` before is below 1 | hit | 0.890 |
| P3 | `G` is between 0.75 and 1.33 | hit | 1.122; its interval reaches 1.327 |
| P4 | The 0.30% pool has the higher gross ratio in both periods | hit | 1.01 against 0.89, then 1.21 against 1.00 |
| P5 | Before costs, every width is within 10% of full range | hit, only just | ±1% after the switch: 0.902 of full range against a limit of 0.90, interval 0.80 to 1.00 |
| P6 | Re-centring costs are 5–20% of LVR at ±1%, under 5% at ±5%, under 2% at ±20% | **miss** | ±20% before the switch: 2.94% |
| P7 | `R_net` is lower on high-volatility days than on low ones, in both periods | hit | 0.81 against 1.10, then 0.74 against 0.84 (these last two intervals overlap) |
| P8 | Reading prices 2 seconds earlier or later moves LVR by less than 3% | hit | at most 0.6% |

**Why P6 missed:** $1,638 of the $1,842 gas that the ±20% position paid before the switch fell on one day, 2025-02-03, in 3 re-centrings during a gas-price spike. The other parts of P6 held.

## Cautions

- **P1 and P2 are weak tests.** They leaned on published numbers for the same pool.
- **The after window was calmer.** By the before window's cut-offs it has 191 low- and 53 high-volatility days, against 117 and 117 before.
- **Dollar amounts for narrow ranges are not realistic.** We assume the position does not change the swaps. We flag a $100,000 position if it ever holds more than 5% of the pool's active liquidity. Flagged ranges before the switch: ±5%, ±1%. After it: ±20%, ±5%, ±1%, where ±1% peaks at 84%.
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
| C1 | Fee growth per day against the pool's own counters | 2,808 of 2,808 exactly equal |
| C1 | Fee growth inside real tick ranges | 120 of 120 exactly equal |
| C2 | Liquidity and tick after every swap | liquidity 4,674,070 and tick 4,674,070 of 4,674,070 equal |
| C3 | LVR code against the formula, simulated prices | 0.06% off, limit 0.5% |
| C4 | Fees − LVR against a separate hedged cash account, simulated prices | gap 6e-14 of LVR, limit 1e-09 |
| C5 | Events from a second node, random samples | 200 of 200 identical |
| C6 | Binance files against published checksums | 1,408 of 1,408 match; 128 ETHUSDC days have a stretch of over 60 seconds without a trade ([list](results/binance_gaps.csv)) |
| C7 | Measured LVR against the formula, real prices | +3.7% before, +0.1% after, limit 10% |
| C8 | Swap count against a published one | 534,377, published 534,377 |
| C9 | Median gap between pool and Binance price | 3.5 bp before, 2.9 bp after; at least 5.9 bp when shifted by 5 minutes |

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
