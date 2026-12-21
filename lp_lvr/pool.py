"""Uniswap v3 pool state in integers: tick prices, liquidity, and fee growth rebuilt from events.

The maths is from the whitepaper (Adams et al., 2021, sections 6.2 to 6.4). Rounding directions, the way a tick price is
built up, and the pauses at word edges are not in it: they follow the known behaviour of the deployed contract, so that
results can match the chain to the last unit. The code is our own and no contract source is included. Square-root prices
carry 96 fractional bits, fee growth per unit of liquidity carries 128 and wraps at 2**256.
"""
from decimal import Decimal, localcontext
from functools import lru_cache
from math import floor, log

MIN_TICK, MAX_TICK = -887272, 887272
Q96, Q128, WRAP = 1 << 96, 1 << 128, 1 << 256


def _factors():
    """1.0001 ** (-(2**i) / 2) for i = 0..19, with 128 fractional bits."""
    with localcontext() as c:
        c.prec = 120
        return [int((Decimal(Q128) * Decimal("1.0001") ** (-Decimal(1 << i) / 2)).to_integral_value()) for i in range(20)]


FACTORS = _factors()


@lru_cache(maxsize=None)
def sqrt_at(tick):
    """Square-root price of a tick, 1.0001 ** (tick / 2), in the pool's fixed-point rounding."""
    if not MIN_TICK <= tick <= MAX_TICK:
        raise ValueError(tick)
    r, n = Q128, abs(tick)
    for i, f in enumerate(FACTORS):
        if n >> i & 1:
            r = r * f >> 128
    if tick > 0:
        r = (WRAP - 1) // r
    return -(-r >> 32)


def tick_at(sqrt_price):
    """Largest tick whose price is at or below this one."""
    t = min(max(floor(2 * log(sqrt_price / Q96) / log(1.0001)), MIN_TICK), MAX_TICK)
    while sqrt_at(t) > sqrt_price:
        t -= 1
    while t < MAX_TICK and sqrt_at(t + 1) <= sqrt_price:
        t += 1
    return t


def ceil_div(a, b):
    return -(-a // b)


def amount_in(token, a, b, liquidity):
    """Input needed to move the price between a and b, before the fee, rounded up."""
    lo, hi = (a, b) if a < b else (b, a)
    if token == 0:
        return ceil_div(ceil_div(liquidity * Q96 * (hi - lo), hi), lo)
    return ceil_div(liquidity * (hi - lo), Q96)


class Pool:
    def __init__(self, snap, spacing, fee):
        """snap: one pool of snapshot.json. fee: in millionths (500 is 0.05%)."""
        self.spacing, self.fee = spacing, fee
        self.price, self.tick, self.liquidity = int(snap["sqrt_price_x96"]), snap["tick"], int(snap["liquidity"])
        self.cut = [snap["fee_protocol"] % 16, snap["fee_protocol"] >> 4]  # protocol keeps 1/cut, 0 means nothing
        self.growth = [int(g) for g in snap["fee_growth_global"]]
        self.ticks = {}  # tick: [gross liquidity, net liquidity, growth outside 0, growth outside 1]
        self.words = {}  # 256 usable ticks per word, one bit each, as in the pool: swaps also pause at word edges
        for t, v in snap["ticks"].items():
            self.ticks[int(t)] = [int(x) for x in v]
            self._flip(int(t))

    def _flip(self, t):
        w, b = divmod(t // self.spacing, 256)
        self.words[w] = self.words.get(w, 0) ^ (1 << b)

    def _next(self, down):
        """Next stop of a swap: an initialised tick, or the edge of the current word."""
        c = self.tick // self.spacing + (not down)
        w, b = divmod(c, 256)
        if down:
            m = self.words.get(w, 0) & ((2 << b) - 1)
            t = (w * 256 + (m.bit_length() - 1 if m else 0)) * self.spacing
        else:
            m = self.words.get(w, 0) >> b
            t = (c + ((m & -m).bit_length() - 1 if m else 255 - b)) * self.spacing
        return min(max(t, MIN_TICK), MAX_TICK), bool(m)

    def _earn(self, token, fee):
        """Add a fee to the growth counter. Returns the growth LPs keep and the growth before the protocol's cut."""
        if not self.liquidity:
            return 0, 0
        kept = fee - (fee // self.cut[token] if self.cut[token] else 0)
        net = kept * Q128 // self.liquidity
        self.growth[token] = (self.growth[token] + net) % WRAP
        return net, fee * Q128 // self.liquidity

    def swap(self, amount0, amount1, end):
        """Replay one swap from its event: signed pool amounts and the price it ended at.

        Returns the steps (token paid in, price from, price to, growth kept by LPs, growth before the cut).
        Every step that reaches its stop pays the fee on its own input. The last step pays what is left of the total
        input, which holds for swaps with a fixed input and with a fixed output alike.
        """
        down = amount0 > 0
        token = 0 if down else 1
        left = amount0 if down else amount1
        if left < 0 or (end > self.price if down else end < self.price):
            raise ValueError("price moved against the swap")
        steps = []
        while left or self.price != end:
            stop, crosses = self._next(down)
            target = sqrt_at(stop)
            reached = end <= target if down else end >= target
            start, self.price = self.price, target if reached else end
            used = amount_in(token, start, self.price, self.liquidity)
            fee = ceil_div(used * self.fee, 1_000_000 - self.fee) if reached else left - used
            left -= used + fee
            if left < 0 or fee < 0:
                raise ValueError("swap input does not cover the price move")
            net, gross = self._earn(token, fee)
            if fee:
                steps.append((token, start, self.price, net, gross))
            if reached:
                if crosses:
                    v = self.ticks[stop]
                    v[2], v[3] = (self.growth[0] - v[2]) % WRAP, (self.growth[1] - v[3]) % WRAP
                    self.liquidity += -v[1] if down else v[1]
                self.tick = stop - 1 if down else stop
            elif self.price != start:
                self.tick = tick_at(self.price)
        return steps

    def flash(self, paid0, paid1):
        out = []
        for token, paid in ((0, paid0), (1, paid1)):
            if paid:
                out.append((token, self.price, self.price, *self._earn(token, paid)))
        return out

    def add(self, lower, upper, amount):
        """Mint (positive amount) or burn (negative)."""
        if not amount:
            return
        for t, net in ((lower, amount), (upper, -amount)):
            if t not in self.ticks:
                self.ticks[t] = [0, 0, *(self.growth if t <= self.tick else (0, 0))]
                self._flip(t)
            v = self.ticks[t]
            v[0] += amount
            v[1] += net
            if v[0] < 0:
                raise ValueError(f"negative liquidity at tick {t}")
            if v[0] == 0:
                del self.ticks[t]
                self._flip(t)
        if lower <= self.tick < upper:
            self.liquidity += amount

    def apply(self, event, x):
        """Apply one decoded event. Swaps and flash loans return their fee steps."""
        if event == "Swap":
            return self.swap(x["amount0"], x["amount1"], x["sqrt_price_x96"])
        if event == "Flash":
            return self.flash(x["paid0"], x["paid1"])
        if event == "SetFeeProtocol":
            self.cut = [x["new0"], x["new1"]]
        else:
            self.add(x["lower"], x["upper"], x["amount"] if event == "Mint" else -x["amount"])
        return []


def growth_inside(tick, growth, lower, upper, out_lower, out_upper):
    """Fee growth inside a tick range, for both tokens, from the growth outside its two ends."""
    res = []
    for k in (0, 1):
        below = out_lower[k] if tick >= lower else growth[k] - out_lower[k]
        above = out_upper[k] if tick < upper else growth[k] - out_upper[k]
        res.append((growth[k] - below - above) % WRAP)
    return res
