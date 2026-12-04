"""Check the estimators on simulated panels where the true effect is known."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sbads as S  # noqa: E402

DATES = pd.date_range("2025-12-01", "2026-03-31")


def panel(effect=0.0, seed=0):
    """Four controls and one treated brand sharing a weekly cycle; effect is a share of baseline on day 0."""
    rng = np.random.default_rng(seed)
    week = 1 + 0.2 * np.sin(2 * np.pi * DATES.dayofweek / 7)
    cols = {}
    for name, level in [("t", 20), ("c1", 60), ("c2", 10), ("c3", 35), ("c4", 5)]:
        cols[name] = level * week * (1 + rng.normal(0, 0.03, len(DATES)))
    df = pd.DataFrame(cols, index=DATES)
    base = df.loc[S.pre_window(S.DAY0), "t"].mean()
    df.loc[S.DAY0, "t"] += effect * base
    return df


CONTROLS = ["c1", "c2", "c3", "c4"]


def test_no_effect_gives_zero():
    df = panel(0.0)
    for m in ("did", "synth"):
        assert abs(S.estimate(df, "t", CONTROLS, method=m)) < 0.08


def test_known_effect_is_recovered():
    df = panel(0.5)
    for m in ("did", "synth"):
        assert abs(S.estimate(df, "t", CONTROLS, method=m) - 0.5) < 0.08


def test_synth_weights_are_convex():
    df = panel(0.0)
    w = S.synth_weights(df, "t", CONTROLS, S.pre_window(S.DAY0))
    assert np.all(w >= -1e-9) and abs(w.sum() - 1) < 1e-6


def test_placebo_detects_large_effect_and_not_zero():
    assert S.placebo_test(panel(1.0), "t", CONTROLS)["p"] < 0.05
    assert S.placebo_test(panel(0.0), "t", CONTROLS)["p"] > 0.05


def test_did_matches_twfe_regression():
    """The 2x2 DiD equals the TWFE coefficient (Facure ch. 8) on the treated vs the mean of the controls."""
    df = panel(0.4, seed=3)
    pre, post = S.pre_window(S.DAY0), pd.DatetimeIndex([S.DAY0])
    n = S.normalize(df, pre)
    long = pd.DataFrame({
        "y": np.r_[n.loc[pre.append(post), "t"], n.loc[pre.append(post), CONTROLS].mean(axis=1)],
        "unit": ["t"] * (len(pre) + 1) + ["c"] * (len(pre) + 1),
        "date": list(pre.append(post)) * 2,
    })
    long["treat_post"] = ((long.unit == "t") & (long.date == S.DAY0)).astype(int)
    beta = smf.ols("y ~ treat_post + C(unit) + C(date)", data=long).fit().params["treat_post"]
    assert abs(beta - S.did_effect(df, "t", CONTROLS, pre, post)) < 1e-9
