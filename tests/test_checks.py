"""The checks must be able to fail."""
import check_engines
import numpy as np
import pytest
import replay


def test_c4_passes_and_catches_wrong_lvr(monkeypatch):
    right = check_engines.lvr
    assert check_engines.c4("5%", days=20)["pass"]
    for wrong in (lambda *a: -right(*a), lambda *a: 1.000001 * right(*a),
                  lambda pos, t, s, P: right(pos, t, s, np.concatenate((P[:1], P[:-1])))):
        monkeypatch.setattr(check_engines, "lvr", wrong)
        assert not check_engines.c4("5%", days=20)["pass"]


@pytest.mark.parametrize("bad", [float("nan"), 1.00001, 0])
def test_compare_finds_one_bad_value_anywhere(bad):
    good = [("a", 1, 1), ("b", 5, 5)]
    assert replay.compare(good)["pass"]
    for i in range(3):
        r = replay.compare(good[:i] + [("x", bad, 1)] + good[i:])
        assert not r["pass"] and r["outside_limit"] == ["x"]
    assert not replay.compare([("a", 1, 0)])["pass"]
