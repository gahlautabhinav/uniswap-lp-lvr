import pytest

from lp_lvr.checksums import json_digest, record


def test_record_never_overwrites_a_different_file(tmp_path):
    f = tmp_path / "sums.csv"
    record(f, "a\nb\n")
    record(f, "a\nb\n")
    with pytest.raises(SystemExit):
        record(f, "a\nc\n")
    assert f.read_bytes() == b"a\nb\n"


def test_json_digest_sees_values_not_layout(tmp_path):
    a, b, c = (tmp_path / n for n in "abc")
    a.write_text('{"x": 1, "y": [2]}')
    b.write_text('{"y":[2],\n"x":1}')
    c.write_text('{"x": 1, "y": [3]}')
    assert json_digest(a) == json_digest(b) != json_digest(c)
