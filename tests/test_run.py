"""analysis/run.py end to end, on synthetic exports written by the test (no real data).

The module's ROOT points to a temporary folder, so the repository's numbers.md and
app/data.js are never touched.
"""
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from statsmodels.stats.multitest import multipletests

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
import sbads as S  # noqa: E402

DATES = pd.date_range("2025-12-01", "2026-03-31")
LIFT = {"Rippling": 3.0, "Genspark": 3.0, "liquid iv": 3.0}  # day-0 lift; Base44 and Tecovas get none


def load_run(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("sb_run", REPO / "analysis" / "run.py")
    run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(run)
    for d in ("analysis", "app"):
        (tmp_path / d).mkdir(exist_ok=True)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    return run


def write_exports(raw, seed=0):
    """One Trends-like CSV per group: category line, blank line, 'Term: (Country)' header, daily rows."""
    rng = np.random.default_rng(seed)
    week = 1 + 0.2 * np.sin(2 * np.pi * DATES.dayofweek.to_numpy() / 7)
    raw.mkdir()
    for g in S.GROUPS:
        terms = list(g.treated + g.controls)
        cols = {}
        for i, t in enumerate(terms):
            s = (10 + 7 * i) * week * (1 + rng.normal(0, 0.05, len(DATES)))
            s[DATES.get_loc(S.DAY0)] *= 1 + LIFT.get(t, 0.0)
            cols[t] = np.round(s, 1)
        lines = ["Category: All categories", "", ",".join(["Day"] + [f"{t}: (United States)" for t in terms])]
        lines += [",".join([d.strftime("%Y-%m-%d"), *(str(cols[t][k]) for t in terms)]) for k, d in enumerate(DATES)]
        (raw / f"{g.name}.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_holm_matches_statsmodels_and_keeps_the_input_order():
    p = [0.03, 0.01, 0.2, 0.04, 0.012]
    assert S.holm(p) == pytest.approx(multipletests(p, method="holm")[1])
    assert S.holm([0.01, 0.02, 0.03]) == pytest.approx([0.03, 0.04, 0.04])  # Bonferroni: 0.03, 0.06, 0.09
    assert S.holm([0.6, 0.5]) == pytest.approx([1.0, 1.0])


def test_holm_with_five_brands_at_the_p_floor_gives_the_published_value():
    # numbers.md and the README: the five brands sit at p = 1/72 and each Holm-adjusted p is 0.069.
    assert [f"{v:.3f}" for v in S.holm([1 / 72] * 5)] == ["0.069"] * 5


def test_numbers_md_reports_holm_and_not_bonferroni(monkeypatch, tmp_path):
    run = load_run(monkeypatch, tmp_path)
    write_exports(tmp_path / "raw")
    monkeypatch.setattr(sys, "argv", ["run.py", "--raw", str(tmp_path / "raw")])
    run.main()
    md = (tmp_path / "analysis" / "numbers.md").read_text(encoding="utf-8")
    assert (tmp_path / "app" / "data.js").exists()

    data = S.load_all(tmp_path / "raw")
    p = np.array([S.placebo_test(data[g.name], t, g.controls)["p"] for g in S.GROUPS for t in g.treated])
    holm = multipletests(p, method="holm")[1]
    assert not np.allclose(holm, np.minimum(1, p * len(p)))  # these data tell Holm and Bonferroni apart

    line = next(row for row in md.splitlines() if "Holm-adjusted" in row)
    assert re.findall(r"\d\.\d{3}", line.split("p-values:")[1]) == [f"{v:.3f}" for v in holm]


def test_run_without_exports_stops_with_a_clear_message(monkeypatch, tmp_path):
    run = load_run(monkeypatch, tmp_path)
    (tmp_path / "raw").mkdir()
    monkeypatch.setattr(sys, "argv", ["run.py", "--raw", str(tmp_path / "raw")])
    with pytest.raises(SystemExit, match="No Google Trends export"):
        run.main()
    assert not (tmp_path / "analysis" / "numbers.md").exists()
