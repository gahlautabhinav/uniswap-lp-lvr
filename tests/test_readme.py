"""CI must notice a changed number."""
import json
import shutil
from pathlib import Path

import make_charts
import make_results
import numpy as np
import pandas as pd
import pytest
import readme

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture
def copy(tmp_path, monkeypatch):
    for d in ("results", "data/derived"):
        shutil.copytree(REPO / d, tmp_path / d)
    shutil.copy(REPO / "README.md", tmp_path)
    for mod in (make_charts, make_results, readme):
        monkeypatch.setattr(mod, "ROOT", tmp_path)
    monkeypatch.setattr("sys.argv", ["readme.py", "--check"])
    return tmp_path


def test_committed_files_agree(copy):
    make_results.main(["--check"])
    make_charts.main(["--check"])
    readme.main()


def test_changed_readme_number_is_noticed(copy):
    text = (copy / "README.md").read_text(encoding="utf-8")
    assert "0.749" in text
    (copy / "README.md").write_text(text.replace("0.749", "0.750", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="README"):
        readme.main()


def test_changed_result_is_noticed(copy):
    f = copy / "results/results.json"
    r = json.loads(f.read_text())
    r["main_result"]["G"]["value"] += 1e-6
    f.write_text(json.dumps(r))
    with pytest.raises(SystemExit, match="results.json"):
        make_results.main(["--check"])


def test_changed_daily_table_is_noticed(copy):
    f = copy / "data/derived/daily.csv"
    head, first, *rest = f.read_text().splitlines(keepends=True)
    cells = first.split(",")
    i = head.split(",").index("fees_kept")
    cells[i] = str(float(cells[i]) * 1.001)
    f.write_text(head + ",".join(cells) + "".join(rest))
    with pytest.raises(SystemExit, match="results.json"):
        make_results.main(["--check"])


def test_wording_is_tied_to_the_findings(copy):
    r = readme.load("results")
    assert readme.wording_fits(r)
    r["other_block_lengths"]["14 days"]["R_net_after_over_before"][1] = 0.99
    assert not readme.wording_fits(r)


def test_changed_chart_or_result_behind_it_is_noticed(copy):
    f = copy / "results/charts/ratio.svg"
    good = f.read_text(encoding="utf-8")
    f.write_text(good.replace("0.75", "0.95", 1), encoding="utf-8")
    with pytest.raises(SystemExit, match="ratio.svg"):
        make_charts.main(["--check"])
    f.write_text(good, encoding="utf-8")
    r = json.loads((copy / "results/results.json").read_text())
    r["windows"]["after"]["005 full"]["R_net"]["value"] += 0.01
    (copy / "results/results.json").write_text(json.dumps(r))
    with pytest.raises(SystemExit, match="ratio.svg"):
        make_charts.main(["--check"])


def test_rolling_ratio_is_sum_over_sum_inside_one_window():
    n = 30
    d = pd.DataFrame({"window": ["before"] * n + ["after"] * n, "pool": "005", "position": "full",
                      "day": [*pd.date_range("2025-03-01", periods=n).strftime("%Y-%m-%d"), *pd.date_range("2026-03-01", periods=n).strftime("%Y-%m-%d")],
                      "fees_kept": np.arange(2.0 * n), "lvr_5min": np.arange(2.0 * n) ** 2 + 1})
    days, v = make_charts.rolling(d)["after"]
    x = np.arange(n + 0.0, n + 28)  # the first point covers the first 28 days of its own window only
    assert len(v) == 3 and str(days[0]) == "2026-03-28" and v[0] == pytest.approx(x.sum() / (x**2 + 1).sum())
