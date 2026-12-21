from decimal import Decimal, localcontext

import pytest
from hypothesis import given, settings, strategies as st

from lp_lvr.pool import MAX_TICK, MIN_TICK, Q96, Q128, WRAP, Pool, amount_in, growth_inside, sqrt_at, tick_at

ticks = st.integers(MIN_TICK, MAX_TICK)


def test_published_price_limits():
    assert sqrt_at(MIN_TICK) == 4295128739
    assert sqrt_at(MAX_TICK) == 1461446703485210103287273052203988822378723970342
    assert sqrt_at(0) == Q96


@given(ticks)
def test_tick_price_matches_the_definition(t):
    with localcontext() as c:
        c.prec = 80
        exact = Decimal("1.0001") ** (Decimal(t) / 2) * Q96
        # 20 roundings of a 128-bit ratio that shrinks to 1.0001 ** (-|t| / 2), then one rounding to 96 bits
        ratio_error = 40 * Decimal("1.0001") ** (Decimal(abs(t)) / 2) / Q128
        assert abs(Decimal(sqrt_at(t)) - exact) <= 1 + exact * ratio_error


@given(ticks)
def test_tick_at_is_the_inverse(t):
    p = sqrt_at(t)
    assert tick_at(p) == t
    if t > MIN_TICK:
        assert tick_at(p - 1) == t - 1


def make(liquidity=10**18, cut=0, ranges=((-600, 600),)):
    p = Pool({"sqrt_price_x96": Q96, "tick": 0, "liquidity": 0, "fee_protocol": cut, "fee_growth_global": [5, 7],
              "ticks": {}}, 10, 500)
    for lo, hi in ranges:
        p.add(lo, hi, liquidity)
    return p


def trade(p, end):
    """A swap to `end` that pays exactly the fee on each step, found by walking all stops, word edges included."""
    down = end < p.price
    q, token, total = p, 0 if down else 1, 0
    price, liq = q.price, q.liquidity
    net = {**dict.fromkeys((0, -2560) if down else (-10, 2550), 0), **{t: v[1] for t, v in q.ticks.items()}}
    stops = sorted((t for t in net if (t <= p.tick if down else t > p.tick)), reverse=down)
    for t in [*stops, None]:
        s = end if t is None or (sqrt_at(t) < end if down else sqrt_at(t) > end) else sqrt_at(t)
        used = amount_in(token, price, s, liq)
        total += used + -(-used * 500 // 999_500)
        price = s
        if s == end:
            break
        liq += -net[t] if down else net[t]
    return (total, -1) if down else (-1, total)


def test_one_crossing_by_hand():
    """Twice the liquidity between ticks -100 and 100. Going up to tick 200 pays on both parts at their own depth."""
    p = make(ranges=((-600, 600), (-100, 100)))
    end = sqrt_at(200)
    steps = p.swap(*trade(p, end), end)
    assert p.liquidity == 10**18 and p.tick == 200
    assert [s[0] for s in steps] == [1, 1]
    want = 500 / 999_500 * (end - Q96) / Q96  # per unit of liquidity, depth cancels out
    assert (p.growth[1] - 7) / Q128 == pytest.approx(want, rel=1e-9)
    assert p.growth[0] == 5


def test_stopping_exactly_on_a_tick():
    p = make(ranges=((-600, 600), (-100, 100)))
    for end, tick, liquidity in ((-100, -101, 10**18), (0, 0, 2 * 10**18), (100, 100, 10**18)):
        p.swap(*trade(p, sqrt_at(end)), sqrt_at(end))  # crossed going down, back in, crossed going up
        assert (p.tick, p.liquidity) == (tick, liquidity)


@pytest.mark.parametrize("cut,kept", [(0, 1), (4 + (4 << 4), 3 / 4), (6 + (6 << 4), 5 / 6)])
def test_protocol_cut(cut, kept):
    p = make(cut=cut)
    end = sqrt_at(-50) + 12345
    ((_, _, _, net, gross),) = p.swap(*trade(p, end), end)
    assert net / gross == pytest.approx(kept, rel=1e-9)
    assert p.flash(10**9, 0)[0][3] / Q128 == pytest.approx(kept * 1e-9, rel=1e-8)


def test_impossible_swaps_are_refused():
    p = make()
    with pytest.raises(ValueError):
        p.swap(1, -1, sqrt_at(-50))  # far too little input
    p = make()
    with pytest.raises(ValueError):
        p.swap(10**15, -1, sqrt_at(50))  # paying USDC cannot raise the price


@settings(max_examples=150, deadline=None)
@given(st.lists(st.tuples(st.sampled_from(["swap", "mint", "burn"]), st.integers(-55, 55), st.integers(1, 20),
                          st.integers(0, 10**20)), max_size=25))
def test_book_stays_consistent(ops):
    """Liquidity always equals the sum below the tick, and growth in neighbouring ranges adds up to the whole."""
    p = make()
    open_ = []
    for kind, a, width, extra in ops:
        if kind == "swap":
            end = min(sqrt_at(a * 10) + extra, sqrt_at(599))
            if end != p.price:
                p.swap(*trade(p, end), end)
        elif kind == "mint":
            hi = min(a + width, 60)
            p.add(a * 10, hi * 10, extra + 1)
            open_.append((a * 10, hi * 10, extra + 1))
        elif open_:
            lo, hi, n = open_.pop()
            p.add(lo, hi, -n)
        assert p.liquidity == sum(v[1] for t, v in p.ticks.items() if t <= p.tick)
        assert set(p.ticks) == {(w * 256 + b) * 10 for w, m in p.words.items() for b in range(256) if m >> b & 1}
    ts = sorted(p.ticks)
    parts = [growth_inside(p.tick, p.growth, lo, hi, p.ticks[lo][2:], p.ticks[hi][2:]) for lo, hi in zip(ts, ts[1:])]
    whole = growth_inside(p.tick, p.growth, ts[0], ts[-1], p.ticks[ts[0]][2:], p.ticks[ts[-1]][2:])
    assert [sum(x[k] for x in parts) % WRAP for k in (0, 1)] == whole
