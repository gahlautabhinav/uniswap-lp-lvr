# Pre-registration

Written on 2026-12-20, before this repo held any code and before any fee or LVR figure was computed for the study period. It is frozen at the git tag `preregistration`. A missed target is reported as a miss. A rule that proves unworkable is changed only in a dated entry in `docs/preregistration-amendments.md`, and the README lists every amendment.

## 1. Question

Do the fees that Uniswap v3 liquidity providers (LPs) earn cover what they lose to arbitrageurs, and what changed when the protocol started keeping part of those fees?

- **LVR (loss-versus-rebalancing):** the LP's loss compared with a portfolio that holds the same amount of ETH at every moment but trades at the market price.
- **Ratio R = fees / LVR.** Above 1, fees cover the loss. `R_net` uses the fees LPs keep. `R_gross` uses all fees traders paid, before the protocol's cut.

## 2. What was known before this was written

This study is **not blind** to published work, and parts of that work overlap our study period.

| Source | What it shows | What we had seen |
|---|---|---|
| Fritsch & Canidio, arXiv 2404.05803 | Fees were about 80% of arbitrage losses in USDC/WETH 0.05%, 2022–2023 | Headline |
| Khaldoun, arXiv 2608.13340 | 0.30% pool, Jan 2023 – Jul 2026, fees at the full fee rate against realised variance: daily ratio median 1.18, mean 1.33. The text never mentions the protocol fee, although the sample crosses the switch | Full paper. Overlaps both our windows, pooled |
| Wang, arXiv 2607.08525 | Causal study of this same switch across 779 matched pools: no detectable change in active liquidity within 8 weeks, with wide intervals. Fee income failed its pre-trend test. LVR is not measured | Main text |
| `uniswap-lp-economics` (GitHub, 0xenriconagata) | USDC/WETH 0.05%, Jul – Sep 2026 (after the switch only), swap by swap against Binance: LP fees $1.06M short of LVR; $0.18M short before the protocol's cut, with an interval including zero; full-range fees/LVR of 0.73 in July | README and method pages. **Overlaps 3 months of our "after" window** |
| Revert Finance, 2026-07-24 | Open positions against holding: median net return +9.1% without the cut, +5.3% with it, in USDC/WETH 0.05% | Article summary. No LVR |
| Drossos et al. 2501.07828; Zeller et al. 2504.16542; Urusov et al. 2604.22069 | Range width, duration and real LP results, measured against holding or as raw profit | Full papers. No LVR, and none covers the switch |

**The gap we aim at:** the same LVR and fee method applied to about a year on each side of the switch, by range width. We did not find a study that does this. The search will be repeated before the README is written.

**Our own data before the tag:** `SetFeeProtocol` events; event counts in two 1,000-block samples outside the study windows; whether files and historical calls exist. No swap amounts, prices, fees or LVR were read for any study day. Tolerances were set using throwaway scripts on simulated prices only. While checking this document, a reviewer (an AI agent) also saw a few more published results in `uniswap-lp-economics`: the pool's liquidity on 30 June 2026 (used for the 6–8% share in section 5), a median pool-to-Binance gap of 3.757 bp, total volume and some strategy rows.

## 3. Pools, dates and the switch

| Pool | Role | Protocol's cut after the switch |
|---|---|---|
| USDC/WETH 0.05% `0x88e6A0c2dDD26FEEb64F039a2c41296FcB3f5640` | Main study | 1/4 of fees |
| USDC/WETH 0.30% `0x8ad599c3A0ff1De082011EFDDc58f1908eb6e6D8` | Comparison, full range only | 1/6 of fees |

- **Switch:** block 24106471 (2025-12-27 20:51:59 UTC), one `SetFeeProtocol` event per pool, 0 → 4 and 0 → 6 for both tokens, transaction `0x4e65a8e3027011e36d0e027785191b3dea11f09cd8eb4eddaccb1050a70aebc9`.
- **No other change in the study period:** a scan of every block from 21,300,000 (2024-11-30) to 26,670,076 (2026-12-20) found no other `SetFeeProtocol` event in either pool, and the setting read 0 at block 21,300,000. Older blocks were not fully scanned; they do not affect the study.
- **Before:** 2025-01-11 to 2025-12-26 UTC, 350 days.
- **After:** 2025-12-29 to 2026-12-13 UTC, 350 days.
- **Left out:** 27 and 28 December 2025, the switch day and the next day. Both windows are exactly 50 weeks, so weekdays are balanced.

## 4. Data

- **Pool events:** every `Swap`, `Mint`, `Burn`, `Flash` and `SetFeeProtocol` event. Mints and burns are needed to know the liquidity inside swaps that cross ticks; flash loans also pay fees.
- **Starting state:** price, liquidity and all initialised ticks, read from the chain at the last block stamped at or before 2025-01-10 23:59:59 UTC, the first mark of the before window.
- **Block timestamps** come with the events. **Base fees** are read for the blocks where a position re-centres.
- **Prices:** Binance ETHUSDC one-second candles. ETHUSDT is a sensitivity check.
- **Time:** Ethereum slots start at seconds that leave remainder 11 when divided by 12, so the mark "one second before each five minutes" is always a slot start. The price for a block or mark at second `t` is the last Binance trade before `t` (the close of the candle that opened at `t − 1`).
  - **Pool state at mark `t`:** the state after the last block with timestamp ≤ `t`. A swap in the block stamped `t` belongs to the interval ending at `t`. If that slot was missed, the previous block's state holds.
  - **Day D** is every interval ending after 23:59:59 UTC on day D − 1 and up to 23:59:59 on day D. This is the same as the UTC day of the block timestamps.
  - **Gaps:** seconds without trades carry the last price forward, and so do missing rows. Days with gaps stay in the results and are listed.
- **Raw data is not committed.** The repo holds fetch scripts, checksums and derived daily tables.

## 5. Definitions

Prices are USDC per ETH. `x` and `y` are the position's ETH and USDC, `P` is the Binance price.

- **LVR over one interval:** `x_start × (P_end − P_start) − [(x_end·P_end + y_end) − (x_start·P_start + y_start)]`, where the holdings come from the pool's own price and exclude fees. Positive means a loss.
- **Main interval:** 5 minutes (25 slots). Sensitivities: 1 block, 1 minute, 1 hour.
  - Reason for 5 minutes: timing errors are small there, while there are still enough intervals per day. The error is one-sided:
    - if our Binance price is `d` seconds **earlier** than the information already in the pool's price, LVR is understated by up to about `2d / interval`. Two seconds costs up to 33% at one block, 7% at one minute and 1.3% at five minutes;
    - if our Binance price is **later** than the pool's information, the expected error is about zero.
  - Simulated prices confirm both directions. These sizes assume a pool that follows the market exactly. A real pool only moves once the gap exceeds its fee, which makes the error smaller.
- **Fees** are counted swap by swap, only for the part of each swap inside the position's range, and valued in USDC at the Binance price of that block. They are treated as cashed out at once.
- **No double counting:** LVR is measured **before** fees. Arbitrageurs' fees appear only in fees. So `fees − LVR` is the profit of an LP who hedges ETH at each interval, before hedging costs.
- **The position does not change the swaps.** Its fees are its liquidity × the fee growth per unit of liquidity, with no dilution. Adding the position to the pool would shrink its fees and its LVR by about the same share, so `R` is little affected, but dollar amounts are overstated.
  - The median and maximum share of active liquidity are reported for every position. A result whose share ever exceeds 5% carries a flag saying its dollar amounts are not realistic at that size. Flagged results still count.
  - We expect the flag on ±1% at $100,000 (about 6–8%), and $1,000,000 at ±1% is not realistic at all.

## 6. Positions

| Position | Range | Re-centring |
|---|---|---|
| Full range (main) | all prices | never |
| ±20%, ±5%, ±1% | C/(1+w) to C·(1+w), where C is the **pool** price at the mark, rounded outward to usable ticks | at a 5-minute mark when the pool price is outside the range |

- **Life of a position:** it opens at the first mark of each window and closes at the last. Liquidity stays constant between re-centrings.
- **Re-centring:** closes the old position and opens a new one worth $100,000, valued at the Binance price. Sensitivities: $10,000 and $1,000,000.
  - The interval that ends at the re-centring mark uses the old position at both ends. The new position starts with the next interval.
  - Re-centring always happens on 5-minute marks, also when LVR uses another interval. A 1-hour interval is split at a re-centring.
- **Cost of each re-centring:**
  - a swap of half the value ($50,000) at the pool's 0.05% fee, ignoring price impact;
  - gas of 750,000 units × (base fee of the last block at or before the mark + 0.25 gwei) × the ETH price. About 617,000 units is the mint, burn and collect measured by `uniswap-lp-economics`; the rest is our allowance for the swap. Sensitivities: half and double.
- The first opening and the last closing are free for every position.
- **Results after costs** are `(fees − costs) / LVR`.

## 7. Main result and statistics

**One main result:** the change in `R_net` for a full-range position in the 0.05% pool, after ÷ before, using 5-minute LVR. Each `R` is the sum of fees over the window divided by the sum of LVR.

It splits exactly (up to integer rounding) into two parts:

`R_net after ÷ R_net before = 0.75 × G`

- **0.75** is the mechanical part: a quarter of fees gone with trading unchanged. This is arithmetic, not a finding.
- **G = R_gross after ÷ R_gross before** is everything else: volatility, volume, competing pools, liquidity.

**How G will be read** (95% interval):

| Interval for G | Statement |
|---|---|
| entirely above 1 | other changes offset part of the cut |
| entirely below 1 | other changes made it worse |
| includes 1 | we cannot tell |

**Interval method:** block bootstrap over days, 7-day blocks, circular, 10,000 draws, percentile interval, fixed seed 20251227, before and after resampled separately. Each draw picks days, takes the fees and the LVR of those same days, and recomputes `R` and `G` from the sums. Sensitivities: 1-, 14- and 28-day blocks. We expect an interval on G of about ±10–15%, so smaller changes would not be detected. This is a **rough guess**, not a calculation: the daily ratios published in arXiv 2608.13340 (mean 1.33, standard deviation 0.74, 0.30% pool) would give about ±8% if days were independent, and we widened that because they are not.

**Secondary, all labelled as such:**
- `R_net` and `R_gross` in each window, for both pools;
- results by width, before and after costs;
- results by volatility: a day's volatility is its sum of squared 5-minute Binance log returns. Days are split into three groups at the 1/3 and 2/3 quantiles of the **before** window, and the same cut-offs are used after;
- other intervals; Binance prices read 2 seconds earlier, and 2, 4 and 12 seconds later; ETHUSDT prices;
- the before window cut at 2025-11-09, because the proposal became public in November 2025;
- `fees − LVR` per day for the hedged LP.

**No causal claim.** Only the 0.75 can be attributed to the switch.

## 8. Correctness checks

A failure in C1–C5 or C9 stops the study until it is explained. An unexplained failure is reported and the affected results are not published.

| # | Check | Pass |
|---|---|---|
| C1 | Fee growth per unit of liquidity **added during each UTC day**, rebuilt from swaps, against the same day's increase in the pool's `feeGrowthGlobal0X128` and `feeGrowthGlobal1X128`, for both pools and both tokens. Daily increases are compared, not running totals, so a bad day cannot hide | every day's increase within 1 part in 1,000,000. 27 and 28 December are included, which tests the switch itself. The number of exact matches is also reported. The same limit applies to the tick-range test below |
| C2 | Liquidity and tick after every swap, against the values in the `Swap` event. Liquidity is carried forward from the starting state through mints, burns and tick crossings and is never reset from an event. The tick follows the pool's rule when a swap stops exactly on a tick | 100% equal |
| C3 | LVR code on simulated prices, **full range only**, against `L·σ²·√P/4` (which is σ²/8 of the position's value), at least 1,000,000 five-minute intervals | within 0.5% (the sampling error is about 0.14%) |
| C4 | `fees − LVR` against a separate calculation that follows the hedged portfolio's cash, for full range and for ±1%, ±5% and ±20% | gap within 1 part in 1,000,000,000 **of total LVR** |
| C5 | Event data from a second node, 200 random 100-block samples | 100% identical |
| C6 | Binance files: checksums, missing seconds | all checksums match; days with a gap over 60 seconds are listed |
| C7 | Real data: 5-minute LVR against the formula, with realised variance from 5-minute Binance returns (the sum of squared 5-minute log returns) | within 10% in each window. A miss is reported, not a stop |
| C8 | Number of swaps in the 0.05% pool, 2026-07-01 to 2026-09-30 inclusive, against the 534,377 published by `uniswap-lp-economics` | equal. A difference is explained, not a stop |
| C9 | Clock and units, 0.05% pool: the median over all 5-minute marks of a window of the absolute log gap between the pool price and the Binance price, at the correct time and with the Binance price shifted | in each window, the median at the correct time is smaller than with a shift of 5 minutes in either direction, and under a quarter of the median with a shift of 1 hour in either direction |

**C1, fees inside tick ranges (0.05% pool).** The pool-wide test would miss a wrong fee split for narrow ranges, so fee growth inside real tick ranges is also compared with the chain (`feeGrowthOutside` at both ends of the range). The ranges are picked by this rule, which uses only the pool tick at the start of each period and `Mint`/`Burn` events, never fees:
- each window is cut into ten periods of 35 days;
- at the start of each period, with pool tick `c`, and for each w in 1%, 5% and 20%, the targets are `c − ln(1+w)/ln(1.0001)` and `c + ln(1+w)/ln(1.0001)`;
- the lower end is the tick nearest the lower target, and the upper end the tick nearest the upper target, among ticks that stay initialised for the whole period, with lower ≤ `c` < upper. Ties go to the lower tick;
- the increase in fee growth inside the range over the period is compared, for both tokens: 60 ranges, 120 comparisons. If the chain shows no increase, ours must be zero.

**C3 is full range only** because a narrow position loses less than the formula in intervals that end outside its range: a correct ±1% position comes out about 1.8% low on simulated prices.

**C9 uses the 0.05% pool only, and whole-window medians, not daily ones.** On the 0.30% pool, correct code would fail both parts: its wider fee band keeps the pool price about 16 bp from Binance anyway, against about 4 bp for the 0.05% pool (simulated). Both pools use the same block timestamps and the same Binance clock, so the 0.05% pool covers both.

## 9. Predictions

Full range and 5-minute LVR unless stated. "Miss" means the stated condition is false.

- A prediction with several parts is a hit only if **every part holds, in both windows**. P1 is about the after window, P2 about the before window, and P3 about the change between them.
- **P1** is judged on its 95% interval.
- **P2 to P8** are judged on point estimates. The 95% interval is reported next to each one that has an interval.
- **P3** also gets a statement on whether the 95% interval for G stays inside 0.75 to 1.33.

| # | Prediction | Best guess |
|---|---|---|
| P1 | After the switch, fees do not cover LVR in the 0.05% pool: the whole 95% interval of `R_net` is below 1 | 0.68 |
| P2 | Fees did not cover LVR before the switch either: `R_net` before is below 1 (point estimate) | 0.90 |
| P3 | The cut itself is the larger part of the change: G is between 0.75 and 1.33 | 1.0 |
| P4 | The 0.30% pool has a higher `R_gross` than the 0.05% pool in both windows | about 1.1 against 0.9 |
| P5 | Before costs, width barely matters: `R_net` for ±1%, ±5% and ±20% is within 10% of full range in each window (relative to the full-range ratio) | within 5% |
| P6 | Re-centring costs at $100,000 are 5–20% of LVR for ±1%, under 5% for ±5% and under 2% for ±20% | 10%, 2%, 0.5% |
| P7 | `R_net` is lower in the highest-volatility third of days than in the lowest (groups as defined in section 7; sum of fees ÷ sum of LVR), in both windows | |
| P8 | Reading the Binance price 2 seconds earlier or 2 seconds later changes 5-minute LVR by less than 3%, in each window | about −1.3% when read earlier, about 0 when read later (upper bound, no fee band; with a 5 bp band the simulation gave about −0.5%) |

P1 and P2 lean on the published numbers in section 2, so they are weak tests. P6 comes from simulated prices at 65% volatility.

## 10. Limits stated in advance

- These are standard positions, not the returns of real LPs.
- Two pools, one token pair, one chain.
- Binance is a reference, not "the" price, and ETHUSDC is thinner than ETHUSDT.
- Before and after differ in much more than the switch.
- Hedging costs are not included.
