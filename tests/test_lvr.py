import numpy as np
import pytest

from lp_lvr.lvr import Position, bounds, costs, fees, holdings, lvr, plan, price, tick_range
from lp_lvr.pool import sqrt_at


def s_of(P):
    return 1e6 / np.sqrt(np.asarray(P, float))


def test_units():
    """At 4,000 USDC per ETH a full-range position is half ETH, half USDC."""
    (p,) = plan([0, 1], s_of([4000, 4000]), [4000.0, 4000.0], None, 100_000, 10)
    x, y = holdings(s_of(4000), p.lower, p.upper, p.L)
    assert (x, y) == (pytest.approx(12.5, rel=1e-9), pytest.approx(50_000, rel=1e-9))
    assert price(s_of(4000)) == pytest.approx(4000)


def test_lvr_by_hand():
    """Full range, price 2,500 to 3,600: x = l / sqrt(P), y = l sqrt(P), so LVR = l (3600/50 - 3600/60 - (60 - 50))."""
    (p,) = plan([0, 300], s_of([2500, 3600]), [2500.0, 3600.0], None, 100_000, 10)
    size = 100_000 / (2 * 50)
    assert lvr([p], np.array([0, 300]), s_of([2500, 3600]), np.array([2500.0, 3600.0])) == pytest.approx([size * 2], rel=1e-9)


@pytest.mark.parametrize("width", [0.01, 0.05, 0.20])
def test_ranges_are_centred_rounded_outward_and_worth_the_stated_value(width):
    for P in (1500.0, 2987.65, 4800.0):
        lower, upper = tick_range(s_of(P), width, 10)
        a, b = bounds(lower, upper)
        assert lower % 10 == upper % 10 == 0
        assert price(a) >= P * (1 + width) > price(a) / 1.0011
        assert price(b) <= P / (1 + width) < price(b) * 1.0011
        (p,) = plan([0, 1], s_of([P, P]), [P * 1.001] * 2, width, 100_000, 10)
        x, y = holdings(s_of(P), p.lower, p.upper, p.L)
        assert x * P * 1.001 + y == pytest.approx(100_000)


def test_recentring_rule():
    """Leaves the range at mark 2, comes back in range of the new position, leaves again only at the last mark."""
    P = np.array([3000, 3020, 3100, 3110, 3090, 3300.0])
    t = np.arange(6) * 300
    a, b = plan(t, s_of(P), P, 0.01, 100_000, 10)
    assert (a.start, a.end, b.start, b.end) == (0, 600, 600, 1500)
    assert (a.lower, a.upper) == tick_range(s_of(3000), 0.01, 10) and (b.lower, b.upper) == tick_range(s_of(3100), 0.01, 10)


def test_recentring_belongs_to_the_old_position_and_long_intervals_are_split():
    P = np.array([3000, 3100, 3050, 3000.0])
    t = np.arange(4) * 300
    pos = plan(t, s_of(P), P, 0.01, 100_000, 10)
    each = lvr(pos, t, s_of(P), P)
    assert each[0] == pytest.approx(lvr([pos[0]], t[:2], s_of(P[:2]), P[:2])[0])
    coarse = np.array([0, 300, 900])  # a long interval cut at the re-centring at 300
    assert len(lvr(pos[:1] + [pos[1]._replace(end=900)], coarse, s_of(P[[0, 1, 3]]), P[[0, 1, 3]])) == 2
    with pytest.raises(ValueError):
        lvr(pos, np.array([0, 900]), s_of(P[[0, 3]]), P[[0, 3]])


def test_fee_share_of_a_step():
    lower, upper = 195000, 197000
    a, b = bounds(lower, upper)
    p = Position(0, 600, lower, upper, 1e18)
    mid = (a + b) / 2
    ts = np.array([0, 1, 300, 600, 601, 5, 5, 5, 5])
    token = np.array([1, 1, 1, 1, 1, 1, 0, 1, 1])
    start = np.array([a, a, a, a, a, a - (b - a), 1 / (1 / a + 1 / a - 1 / b), mid, a / 2])
    end = np.array([b, b, b, mid, b, b, b, mid, a / 2])
    got = fees([p], ts, token, np.minimum(start, end), np.maximum(start, end), np.ones(9), np.full(9, 2000.0))
    eth, usdc = 1e18 * 1e-18 * 2000, 1e18 * 1e-6
    # the opening block is before the position; the closing one is in; after it nothing; half inside; flash in and out
    assert got == pytest.approx([0, eth, eth, eth, 0, eth / 2, usdc / 2, eth, 0], rel=1e-6)


def test_fees_go_to_the_position_that_was_open():
    lower, upper = 195000, 197000
    a, b = bounds(lower, upper)
    ps = [Position(0, 300, lower, upper, 1e18), Position(300, 600, lower, upper, 3e18)]
    got = fees(ps, np.array([300, 301]), np.array([1, 1]), np.array([a, a]), np.array([b, b]), np.ones(2), np.ones(2))
    assert got == pytest.approx([1, 3])


def test_costs_by_hand():
    ps = [Position(0, 1, 0, 1, 1.0)] * 3
    # half of 100,000 at 0.05% is 25; 750,000 gas at (1 + 0.25) gwei is 0.0009375 ETH
    assert costs(ps, 100_000, [4000, 2000], [1e9, 1e9]) == pytest.approx([25 + 3.75, 25 + 1.875])
    with pytest.raises(ValueError):
        costs(ps, 100_000, [4000], [1e9])


def test_full_range_uses_the_widest_usable_ticks():
    assert tick_range(s_of(3000), None, 10) == (-887270, 887270)
    assert tick_range(s_of(3000), None, 60) == (-887220, 887220)
    assert sqrt_at(887270) > sqrt_at(887220)


def test_tiny_step_outside_the_range_earns_nothing():
    """The two prices differ but 1/price rounds to the same number."""
    near = 2.5e-5 * (1 + np.arange(100) * 2.0**-52)
    lo = next(v for v in near if 1 / v == 1 / np.nextafter(v, 1))
    p = Position(0, 10, 195000, 195010, 1e18)
    one = np.ones(1)
    got = fees([p], one, np.zeros(1, int), one * lo, one * np.nextafter(lo, 1), one, one)
    assert got.tolist() == [0.0]
