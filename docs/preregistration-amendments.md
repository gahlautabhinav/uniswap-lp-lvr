# Amendments and settled choices

The pre-registration is frozen at the tag `preregistration`. Anything added or changed later is listed here with a date.

## 1. Choices the pre-registration left open (2026-12-21)

Written before any fee, volume or LVR total of the study period was computed. No rule, prediction or tolerance changes.

1. **Share of active liquidity.** Measured at every 5-minute mark at which the pool price is inside the position's range: the position's liquidity ÷ the pool's active liquidity after the last event stamped at or before the mark. The position is not added to the pool's liquidity. Median and maximum are taken per window. "Ever exceeds 5%" means the maximum over these marks.
2. **One-block interval.** Computed on every 12-second slot. A missed slot leaves the pool unchanged and adds exactly zero LVR, so this equals one interval per block.
3. **Shifted and ETHUSDT prices.** Positions (times, ranges and sizes) stay those of the main run. Only the prices that value LVR and fees change. "Read 2 seconds earlier" means the last trade before `t − 2`.
4. **Quiet seconds.** The price is the close of the last candle that contains a trade.
5. **Costs** belong to the day that contains the re-centring mark. A mark at 23:59:59 on day D belongs to day D.
6. **Position size.** Fees, LVR and the swap cost are proportional to size and gas is not. The $10,000 and $1,000,000 results are scaled from the $100,000 run.
7. **Bootstrap.** One set of day draws per window and block length is used for every quantity, drawn in the order before, after, from one generator with the fixed seed. The generator restarts from that seed for each block length and for the shorter before window. If blocks do not divide the window, the last one is cut short. The interval runs from the 2.5th to the 97.5th percentile, with linear interpolation. For volatility groups, whole windows are resampled and the group's days are taken from each draw; draws without any such day are left out and counted. If a window has no day in the lowest or highest group, P7 is a miss.
8. **Volatility groups.** Cut-offs are the linear-interpolation quantiles of the 350 before days. A day equal to a cut-off goes to the lower group.
9. **Shorter before window.** "Cut at 2025-11-09" means that 2025-11-09 is the last day kept (303 days). The positions are those of the main run.
10. **C7** is judged on the full-range position in the 0.05% pool. The formula is the sum over 5-minute intervals of `l·√P_start·r²/4`, where `r` is the Binance log return of the interval. The 0.30% pool is shown for information.
11. **C9** uses every 5-minute mark from the opening to the closing mark of each window, both included. "Shifted" means the Binance price for `t` ± 5 minutes or ± 1 hour is set against the pool price at `t`.
12. **Prediction limits** given as "between a and b" or "a–b" include both ends. "Under", "below", "less than" and "higher" are strict. "Within 10%" includes 10%.
13. **P6** uses swap cost plus gas at the main gas setting, divided by the LVR of the same position.
14. **Hedged LP.** `fees − LVR` per day is reported as the mean per day of a position opened with $100,000 (its liquidity is constant between re-centrings, so its value drifts), its interval, and the share of days above zero, before costs.
15. **Intervals for P5, P6 and P8.** Their ratios (R_net over full range, costs over LVR, LVR change) get intervals from the same 7-day draws.

## 2. Closer earlier work found after the results (2026-12-21)

The pre-registration says we did not find a study that applies one LVR and fee method on both sides of the switch. The repeated search before the README found one that comes close: Eric Falkenstein, "Uniswap LPs Losing More After Fee Switch" (19 August 2026), which tracks LP costs over fees for 22 pools and reports that the ratio rose in 2026. The README cites it and does not repeat the original statement. No result or prediction changes.

## 3. Exploratory chart added after the results (2026-12-21)

The README shows a rolling 28-day ratio of fees to LVR for the full range in the 0.05% pool. It was chosen after the results were seen, supports no prediction and is labelled exploratory.
