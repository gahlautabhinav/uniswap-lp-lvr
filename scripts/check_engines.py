"""C3 and C4 of the pre-registration, on simulated prices only.

C4 takes the positions from the code under test, so it cannot see a wrong size, a wrong range or a late re-centring.
Those are covered by hand-worked cases in tests/test_lvr.py.
"""
import json
from concurrent.futures import ProcessPoolExecutor
from math import sqrt
from pathlib import Path

import numpy as np

from lp_lvr.lvr import bounds, costs, fees, lvr, plan
from lp_lvr.simulate import FEE, YEAR, arbitraged_pool, market

ROOT = Path(__file__).resolve().parents[1]
SEED, VOL, VALUE = 20251227, 0.65, 100_000
WIDTHS = {"full range": None, "20%": 0.20, "5%": 0.05, "1%": 0.01}


def c3(paths=40, n=27_000, dt=300):
    """Full range, pool price equal to the market price, against L sigma^2 sqrt(P) / 4 per unit of time."""
    rng, ours, theory = np.random.default_rng(SEED), 0.0, 0.0
    t = np.arange(n + 1) * dt
    for _ in range(paths):
        P = market(rng, n, dt, VOL)
        s = 1e6 / np.sqrt(P)
        pos = plan(t, s, P, None, VALUE, 10)
        ours += lvr(pos, t, s, P).sum()
        theory += (pos[0].L * 1e-12 * VOL**2 * np.sqrt(P[:-1]) / 4).sum() * dt / YEAR
    err = float(ours / theory - 1)
    return {"intervals": paths * n, "relative_error": err, "sampling_error": sqrt(2 / (paths * n)), "pass": bool(abs(err) <= 0.005)}


def hedged_cash(positions, t, s, P, steps, step_P):
    """Cash left by an LP who shorts the ETH in the position and resets the short at each time in t.

    Written apart from lp_lvr.lvr on purpose: plain loops, prices instead of ticks' s, fees from the tokens that flow in.
    """
    index = {int(v): i for i, v in enumerate(t)}
    cash = short = fee_cash = 0.0
    k, (when, _, before, after, _) = 0, steps
    when, before, after, step_P, S, M = (v.tolist() for v in (when, before, after, step_P, s, P))
    for p in positions:
        s_low, s_high = bounds(p.lower, p.upper)
        root_top, root_bottom, size = 1e6 / s_low, 1e6 / s_high, p.L * 1e-12

        def tokens(pool_s):
            r = min(max(1e6 / pool_s, root_bottom), root_top)
            return size * (1 / r - 1 / root_top), size * (r - root_bottom)

        i, last = index[p.start], index[p.end]
        eth, usdc = tokens(S[i])
        cash += -(eth * M[i] + usdc) + (eth - short) * M[i]
        short = eth
        while i < last:
            i += 1
            while k < len(when) and when[k] <= t[i]:
                e0, u0 = tokens(before[k])
                e1, u1 = tokens(after[k])
                fee_cash += FEE / (1 - FEE) * (max(e1 - e0, 0.0) * step_P[k] + max(u1 - u0, 0.0))
                k += 1
            eth, usdc = tokens(S[i])
            cash += (eth - short) * M[i]
            short = eth
        cash += eth * M[i] + usdc
    return cash - short * M[i] + fee_cash


def c4(name, blocks_per_mark=25, days=350):
    n = days * 7200
    P = market(np.random.default_rng(SEED + 1), n, 12, VOL)
    s, steps = arbitraged_pool(P)
    steps[0] = steps[0] * 12
    t = np.arange(0, n + 1, blocks_per_mark) * 12
    step_P, s, P = P[steps[0] // 12], s[t // 12], P[t // 12]
    pos = plan(t, s, P, WIDTHS[name], VALUE, 10)
    loss = lvr(pos, t, s, P).sum()
    ours = fees(pos, *steps, step_P).sum() - loss
    err = abs(ours - hedged_cash(pos, t, s, P, steps, step_P)) / abs(loss)
    moves = np.searchsorted(t, [p.start for p in pos[1:]])
    spent = costs(pos, VALUE, P[moves], np.full(len(moves), 1e9)).sum()
    return {"positions_opened": len(pos), "gap_over_lvr": err, "simulated_cost_over_lvr_at_1_gwei": round(spent / loss, 4),
            "simulated_fees_over_lvr": round(ours / loss + 1, 4), "pass": bool(loss > 0 and err <= 1e-9)}


def main():
    with ProcessPoolExecutor(3) as ex:
        a, b = ex.submit(c3), {w: ex.submit(c4, w) for w in WIDTHS}
        out = {"note": "simulated prices only", "C3_full_range_formula": a.result(), "C4_hedged_cash": {w: f.result() for w, f in b.items()}}
    (ROOT / "results/engine_checks.json").write_text(json.dumps(out, indent=2) + "\n", newline="\n")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
