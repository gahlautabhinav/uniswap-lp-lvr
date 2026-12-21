import numpy as np
import pytest

from lp_lvr.data import value_at
from lp_lvr.lvr import bounds
from lp_lvr.measure import WIDTHS, liquidity_share, measure, realised_variance, times_for, window_positions
from lp_lvr.study import window

OPEN = window("before")[0]
NO_STEPS = {k: np.array([], dtype=t) for k, t in (("ts", int), ("token", int), ("start", float), ("end", float), ("kept", float), ("paid", float))}


def path(changes):
    """Price function from {seconds after the opening: price}."""
    t, p = np.array(sorted(changes)) + OPEN, np.array([changes[k] for k in sorted(changes)], float)
    return lambda times: value_at(times, t, p, p[0])


def s_of(P):
    return lambda t: 1e6 / np.sqrt(P(t))


def tokens(pos, P):
    top, bottom = (1e12 / b**2 for b in bounds(pos.lower, pos.upper))
    p, size = min(max(P, bottom), top), pos.L * 1e-12
    return size * (p**-0.5 - top**-0.5), size * (p**0.5 - bottom**0.5)


def by_hand(pos, P0, P1):
    (x0, y0), (x1, y1) = tokens(pos, P0), tokens(pos, P1)
    return x0 * (P1 - P0) - ((x1 * P1 + y1) - (x0 * P0 + y0))


def test_one_hour_interval_is_split_at_a_recentring():
    """3,000 until 05:07, then 3,100: out of the 1% range at the 05:10 mark. 3,080 from 05:31 on, 3,090 from 06:20 on."""
    P = path({0: 3000, 5 * 3600 + 420: 3100, 5 * 3600 + 1860: 3080, 6 * 3600 + 1200: 3090})
    pos = window_positions(OPEN, OPEN + 86400, s_of(P), P, 0.01, 10)
    mark = OPEN + 5 * 3600 + 600
    assert [(p.start, p.end) for p in pos] == [(OPEN, mark), (mark, OPEN + 86400)]
    t = times_for(3600, OPEN, OPEN + 86400, pos)
    assert len(t) == 26 and t[5:8].tolist() == [OPEN + 5 * 3600, mark, OPEN + 6 * 3600]
    got = measure(OPEN, OPEN + 86400, s_of(P), NO_STEPS, {"main": P}, pos, {mark: 10**9})
    want = by_hand(pos[0], 3000, 3100) + by_hand(pos[1], 3100, 3080) + by_hand(pos[1], 3080, 3090)
    assert got["lvr_1h"].tolist() == pytest.approx([want], rel=1e-6)
    # swap of 50,000 at 0.05%, and 750,000 gas at 1.25 gwei with ETH at 3,100
    assert (got["recentrings"][0], got["swap_cost"][0], got["gas_cost"][0]) == (1, 25, pytest.approx(750_000 * 1.25e-9 * 3100))


def test_moves_fees_and_costs_land_on_the_right_day():
    """A move in the block stamped 23:59:59 belongs to the ending day, one 12 seconds later to the next day."""
    for second, day in ((86400, 0), (86412, 1)):
        P = path({0: 3000, second: 3100})
        s = s_of(P)
        a, b = s(np.array([OPEN]))[0], s(np.array([OPEN + second]))[0]
        steps = {"ts": np.array([OPEN + second]), "token": np.array([0]), "start": np.array([a]), "end": np.array([b]),
                 "kept": np.array([3e-9]), "paid": np.array([4e-9])}
        pos = window_positions(OPEN, OPEN + 2 * 86400, s, P, 0.01, 10)
        mark = OPEN + (86400 if day == 0 else 86700)
        got = measure(OPEN, OPEN + 2 * 86400, s, steps, {"main": P}, pos, {mark: 0})
        for c in ("lvr_block", "lvr_1min", "lvr_5min", "lvr_1h", "fees_kept", "fees_paid", "recentrings", "gas_cost"):
            assert got[c][day] > 0 and got[c][1 - day] == 0, c
        assert got["fees_kept"][day] / got["fees_paid"][day] == pytest.approx(0.75)


def test_missed_slots_add_nothing_and_formula_is_close():
    rng = np.random.default_rng(1)
    r = np.where(np.arange(7200) % 25 == 0, 1e-3 * rng.standard_normal(7200), 0)
    P = path(dict(zip(range(0, 86400, 12), 3000 * np.exp(np.cumsum(r)))))
    pos = window_positions(OPEN, OPEN + 86400, s_of(P), P, None, 10)
    got = measure(OPEN, OPEN + 86400, s_of(P), NO_STEPS, {"main": P}, pos, {})
    assert got["lvr_block"][0] == pytest.approx(got["lvr_5min"][0], rel=1e-6)  # moves only on 5-minute marks
    assert got["formula_5min"][0] == pytest.approx(got["lvr_5min"][0], rel=1e-2)
    assert realised_variance(OPEN, OPEN + 86400, P)[0] == pytest.approx((r[1:] ** 2).sum())


def test_shifted_prices_keep_the_positions():
    P, Q = path({0: 3000, 600: 3010}), path({0: 3000, 600: 3012})
    pos = window_positions(OPEN, OPEN + 86400, s_of(P), P, None, 10)
    got = measure(OPEN, OPEN + 86400, s_of(P), NO_STEPS, {"main": P, "other": Q}, pos, {})
    (x0, y0), (x1, y1) = tokens(pos[0], 3000), tokens(pos[0], 3010)
    assert got["lvr_5min_other"][0] == pytest.approx(-((x1 - x0) * 3012 + y1 - y0), rel=1e-6)


def test_liquidity_share_counts_only_marks_in_range():
    P = path({0: 3000, 86400 - 290: 3100})  # out of range at the last mark only
    pos = window_positions(OPEN, OPEN + 86400, s_of(P), P, 0.01, 10)
    depth = lambda t: np.where(t == OPEN + 86400, 1e-9, np.where(t == OPEN, pos[0].L * 10, pos[0].L * 50))
    assert liquidity_share(OPEN, OPEN + 86400, s_of(P), depth, pos) == pytest.approx((0.02, 0.1))


def test_all_widths_are_measured():
    assert list(WIDTHS) == ["full", "20%", "5%", "1%"]
