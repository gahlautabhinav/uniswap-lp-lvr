"""Fixed study constants. They mirror docs/preregistration.md."""
from datetime import date, datetime, timedelta, timezone

POOLS = {
    "005": "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640",  # USDC/WETH 0.05%
    "030": "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8",  # USDC/WETH 0.30%
}
TICK_SPACING = {"005": 10, "030": 60}
FEES = {"005": 500, "030": 3000}  # millionths

BEFORE = (date(2025, 1, 11), date(2025, 12, 26))
AFTER = (date(2025, 12, 29), date(2026, 12, 13))


def days(first, last):
    return [first + timedelta(i) for i in range((last - first).days + 1)]


def day_end(d):
    """Unix time of 23:59:59 UTC on day d: always an Ethereum slot start (11 mod 12)."""
    return int(datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=timezone.utc).timestamp())


def window(name):
    """Opening and closing mark: the last slot of the day before the window and of its last day."""
    first, last = {"before": BEFORE, "after": AFTER}[name]
    return day_end(first - timedelta(1)), day_end(last)
