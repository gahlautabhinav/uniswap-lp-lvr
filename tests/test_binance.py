import zipfile

import pytest

from lp_lvr.binance import gaps, read_day
from lp_lvr.study import AFTER, BEFORE, day_end, days


def make(tmp_path, rows, unit):
    f = tmp_path / "d.zip"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("d.csv", "".join(f"{t * unit},1,1,1,{c},0,0,0,{n},0,0,0\n" for t, c, n in rows))
    return f


@pytest.mark.parametrize("unit", [1_000, 1_000_000])
def test_read_day_units_and_gaps(tmp_path, unit):
    start = 86400 * 20000
    rows = [(start + i, 2000 + i, i % 2) for i in range(86400) if not 100 <= i < 170]
    df = read_day(make(tmp_path, rows, unit))
    assert df["t"].iloc[0] == start and df["close"].iloc[5] == 2005
    g = gaps(df, start)
    assert g["missing_seconds"] == g["longest_missing"] == 70
    assert g["longest_without_trades"] == 71  # second 170 has no trade either
    with pytest.raises(ValueError):
        gaps(df, start + 1)


def test_windows():
    assert len(days(*BEFORE)) == len(days(*AFTER)) == 350
    assert all(day_end(d) % 12 == 11 for d in days(BEFORE[0], AFTER[1]))
