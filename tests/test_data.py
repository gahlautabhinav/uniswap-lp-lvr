from datetime import date

import numpy as np
import pandas as pd
import pytest

from lp_lvr.data import day_index, last_prices, on_grid, value_at
from lp_lvr.study import AFTER, BEFORE, day_end, window

D1, D2 = date(2025, 3, 1), date(2025, 3, 2)
MIDNIGHT = day_end(D1) + 1  # 00:00:00 on 2 March


def candles(rows):
    return pd.DataFrame(rows, columns=["t", "close", "trades"])


FILES = {D1: candles([(MIDNIGHT - 86400, 100.0, 1), (MIDNIGHT - 10, 101.0, 2), (MIDNIGHT - 9, 999.0, 0), (MIDNIGHT - 1, 102.0, 1)]),
         D2: candles([(MIDNIGHT + 5, 103.0, 1), (MIDNIGHT + 11, 104.0, 1)])}


def test_price_is_the_last_trade_before_t():
    """A candle that opens at second u holds trades from u up to u + 1, so it is known at u + 1 and not at u."""
    want = {MIDNIGHT - 86399: 100, MIDNIGHT - 10: 100, MIDNIGHT - 9: 101, MIDNIGHT - 8: 101,  # a quiet second carries on
            MIDNIGHT - 1: 101,  # the mark 23:59:59 does not see the candle that opens then
            MIDNIGHT: 102, MIDNIGHT + 1: 102, MIDNIGHT + 5: 102, MIDNIGHT + 6: 103, MIDNIGHT + 11: 103, MIDNIGHT + 12: 104, MIDNIGHT + 86400: 104}
    assert last_prices(np.array(list(want)), [D1, D2], FILES.get).tolist() == list(want.values())


def test_times_may_come_in_any_order_and_early_ones_are_refused():
    assert last_prices(np.array([MIDNIGHT + 6, MIDNIGHT - 9]), [D1, D2], FILES.get).tolist() == [103, 101]
    with pytest.raises(ValueError):
        last_prices(np.array([MIDNIGHT - 86400]), [D1, D2], FILES.get)


def test_day_boundaries():
    opening = day_end(D1)  # 23:59:59 on 1 March
    # the first slot of 2 March, its last slot, and the first slot of 3 March
    assert day_index([opening + 12, opening + 86400, opening + 86412], opening).tolist() == [0, 0, 1]


def test_windows_are_350_whole_days_on_slots():
    for name, (first, last) in (("before", BEFORE), ("after", AFTER)):
        a, b = window(name)
        assert (b - a) == 350 * 86400 and a % 12 == b % 12 == 11
        assert pd.Timestamp(a, unit="s").strftime("%H:%M:%S") == "23:59:59"
        assert pd.Timestamp(a + 12, unit="s").date() == first and pd.Timestamp(b, unit="s").date() == last


def test_state_includes_the_block_stamped_at_the_time():
    when, value = np.array([100, 112, 112, 136]), np.array([1.0, 2.0, 3.0, 4.0])
    assert value_at(np.array([99, 100, 111, 112, 135, 136, 999]), when, value, 0.5).tolist() == [0.5, 1, 1, 3, 3, 4, 4]


def test_grid_refuses_other_times():
    at = on_grid(11, np.array([1.0, 2.0]))
    assert at(np.array([23, 11])).tolist() == [2, 1]
    for bad in (12, 35, -1):
        with pytest.raises(ValueError):
            at(np.array([bad]))
