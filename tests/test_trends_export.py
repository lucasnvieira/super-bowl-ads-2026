"""Reading the hand-made Google Trends exports, on small synthetic files (no real data).

The exports are downloaded by hand, so the reader has to cope with the header line,
the 'Term: (Country)' columns, '<1' values, any UI language and any file name.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sbads as S  # noqa: E402

ROWS = [("2025-12-02", "12", "<1"), ("2025-12-01", "<1", "7"), ("2025-12-03", "100", "3")]


def write_export(path, terms, rows, category="Category: All categories", day="Day", country="United States"):
    """Same layout as a Trends 'Interest over time' CSV: category line, blank line, header, rows."""
    lines = [category, "", ",".join([day] + [f"{t}: ({country})" for t in terms])]
    lines += [",".join(r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def group_rows(terms, days=5):
    dates = pd.date_range("2025-12-01", periods=days)
    return [(d.strftime("%Y-%m-%d"), *[str(10 + i + j) for j in range(len(terms))]) for i, d in enumerate(dates)]


def test_reads_terms_dates_and_less_than_one(tmp_path):
    p = tmp_path / "multiTimeline.csv"
    write_export(p, ["Rippling", "Gusto"], ROWS)
    df = S.read_trends_csv(p)
    assert list(df.columns) == ["Rippling", "Gusto"]
    assert df.index.name == "date"
    assert list(df.index) == list(pd.date_range("2025-12-01", "2025-12-03"))  # sorted by date
    assert df.loc["2025-12-01", "Rippling"] == 0.5  # '<1' becomes 0.5
    assert df.loc["2025-12-02", "Gusto"] == 0.5
    assert df.loc["2025-12-03", "Rippling"] == 100
    assert all(np.issubdtype(t, np.number) for t in df.dtypes)


def test_reads_export_from_portuguese_interface(tmp_path):
    p = tmp_path / "hidratacao.csv"
    write_export(p, ["liquid iv", "LMNT"], ROWS, category="Categoria: Todas as categorias", day="Dia", country="Estados Unidos")
    df = S.read_trends_csv(p)
    assert list(df.columns) == ["liquid iv", "LMNT"]
    assert df.index[0] == pd.Timestamp("2025-12-01")
    assert df["liquid iv"].tolist() == [0.5, 12, 100]


def test_load_all_finds_each_group_by_its_terms_whatever_the_file_name(tmp_path):
    for i, g in enumerate(S.GROUPS):
        terms = list(g.treated + g.controls)
        terms = [t.upper() for t in terms] if i % 2 else terms  # case must not matter
        write_export(tmp_path / f"export ({i}).csv", terms[::-1], group_rows(terms))
    data = S.load_all(tmp_path)
    assert set(data) == {g.name for g in S.GROUPS}
    for g in S.GROUPS:
        assert sorted(data[g.name].columns) == sorted(g.treated + g.controls)  # names as written in GROUPS
        assert len(data[g.name]) == 5


def test_load_all_ignores_exports_with_other_terms(tmp_path):
    # The hydration group searches "liquid iv"; an export with "Liquid I.V." (with periods) must not be taken for it.
    old = ["Liquid I.V.", "LMNT", "Pedialyte", "Nuun", "Electrolit"]
    write_export(tmp_path / "old.csv", old, group_rows(old))
    four = ["Rippling", "Gusto", "Deel", "Paychex"]  # one term short of the HR group
    write_export(tmp_path / "short.csv", four, group_rows(four))
    assert S.load_all(tmp_path) == {}


def test_load_all_on_empty_folder(tmp_path):
    assert S.load_all(tmp_path) == {}


@pytest.mark.parametrize("term, shown", [("liquid iv", "Liquid I.V."), ("Rippling", "Rippling")])
def test_label(term, shown):
    assert S.label(term) == shown
