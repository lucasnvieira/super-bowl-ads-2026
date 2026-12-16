"""Synthetic control weights, effects and placebo p-values on panels with a known answer.

The treated brand is built as an exact convex mix of the controls (in shares of the
baseline), so the true weights and the true lift are known.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sbads as S  # noqa: E402

DATES = pd.date_range("2025-12-01", "2026-03-31")
PRE = S.pre_window(S.DAY0)
CONTROLS = ["c1", "c2", "c3", "c4"]


def mix_panel(weights, lift=0.0, noise=0.0, seed=0):
    """Controls with different paths; treated = 20 x (sum of w_j x control_j / its baseline), plus a lift on day 0."""
    rng = np.random.default_rng(seed)
    t = np.arange(len(DATES))
    week = 1 + 0.2 * np.sin(2 * np.pi * DATES.dayofweek / 7)
    df = pd.DataFrame(index=DATES)
    for j, level in enumerate([60, 10, 35, 5]):
        wave = 1 + 0.3 * np.sin(2 * np.pi * t / (9 + 4 * j) + j)
        df[f"c{j + 1}"] = level * week * wave * (1 + rng.normal(0, 0.05, len(DATES)))
    shares = df[CONTROLS] / df.loc[PRE, CONTROLS].mean()
    df["t"] = 20 * (shares.to_numpy() @ np.asarray(weights)) * (1 + rng.normal(0, noise, len(DATES)))
    df.loc[S.DAY0, "t"] += lift * df.loc[PRE, "t"].mean()
    return df


TRUE_W = np.array([0.6, 0.0, 0.3, 0.1])


def test_weights_recover_a_known_mix():
    w = S.synth_weights(mix_panel(TRUE_W), "t", CONTROLS, PRE)
    assert np.all(w >= -1e-9) and abs(w.sum() - 1) < 1e-6
    assert np.abs(w - TRUE_W).max() < 0.01


def test_weights_do_not_depend_on_control_order():
    df = mix_panel(TRUE_W, noise=0.05, seed=4)
    w = S.synth_weights(df, "t", CONTROLS, PRE)
    w_rev = S.synth_weights(df, "t", CONTROLS[::-1], PRE)[::-1]
    assert np.abs(w - w_rev).max() < 0.03


@pytest.mark.parametrize("horizon, expected", [(1, 0.8), (7, 0.8 / 7)])
def test_synth_effect_recovers_lift(horizon, expected):
    df = mix_panel(TRUE_W, lift=0.8)
    assert abs(S.estimate(df, "t", CONTROLS, horizon=horizon, method="synth") - expected) < 0.01


def test_synthetic_control_matches_treated_on_average_before_day0():
    # Every series has a pre-period mean of 1 and the weights sum to 1, so the average pre gap is zero.
    # Weights that do not sum to 1 (for example after rounding) would shift the whole synthetic curve.
    df = mix_panel(TRUE_W, noise=0.1, seed=2)
    w = S.synth_weights(df, "t", CONTROLS, PRE)
    n = S.normalize(df[["t", *CONTROLS]], PRE)
    gap = n.loc[PRE, "t"] - n.loc[PRE, CONTROLS].to_numpy() @ w
    assert abs(gap.mean()) < 1e-6


def test_did_and_synth_agree_when_the_true_mix_is_uniform():
    df = mix_panel(np.full(4, 0.25), lift=0.5)
    did = S.estimate(df, "t", CONTROLS, method="did")
    synth = S.estimate(df, "t", CONTROLS, method="synth")
    assert abs(did - 0.5) < 0.01 and abs(synth - 0.5) < 0.01


@pytest.mark.parametrize("method", ["did", "synth"])
def test_placebo_p_value_floor_is_one_over_n_plus_one(method):
    r = S.placebo_test(mix_panel(TRUE_W, lift=5.0, noise=0.05, seed=1), "t", CONTROLS, method=method)
    assert r["n_placebos"] == 71
    assert r["p"] == pytest.approx(1 / 72)
    assert r["effect"] > r["placebo_p95"]


@pytest.mark.parametrize("method", ["did", "synth"])
def test_placebo_p_value_counts_the_real_date(method):
    r = S.placebo_test(mix_panel(TRUE_W, noise=0.05, seed=3), "t", CONTROLS, method=method)
    assert r["p"] == pytest.approx((1 + np.sum(r["placebos"] >= r["effect"])) / (1 + r["n_placebos"]))
    assert 1 / 72 <= r["p"] <= 1


def test_placebo_test_is_one_sided():
    # A drop in searches is not evidence of a lift.
    r = S.placebo_test(mix_panel(TRUE_W, lift=-0.9, noise=0.05, seed=1), "t", CONTROLS)
    assert r["p"] > 0.95


@pytest.mark.parametrize("method", ["did", "synth"])
def test_dynamics_day0_matches_the_main_estimate(method):
    df = mix_panel(TRUE_W, lift=0.8, noise=0.05, seed=5)
    dyn = S.dynamics(df, "t", CONTROLS, method=method)
    assert list(dyn.index) == list(range(-14, 15))
    assert dyn[0] == pytest.approx(S.estimate(df, "t", CONTROLS, method=method))


def test_synth_weights_fail_loudly_when_the_optimizer_does_not_converge(monkeypatch):
    class Failed:
        success = False
        message = "Iteration limit reached"

    monkeypatch.setattr(S, "minimize", lambda *a, **k: Failed())
    with pytest.raises(RuntimeError, match="did not converge"):
        S.synth_weights(mix_panel(TRUE_W), "t", CONTROLS, PRE)


def test_normalize_rejects_a_series_with_zero_baseline():
    df = mix_panel(TRUE_W)
    df.loc[PRE, "c2"] = 0.0
    with pytest.raises(ValueError, match="positive baseline for c2"):
        S.normalize(df, PRE)


@pytest.mark.parametrize("method", ["did", "synth"])
def test_placebo_test_rejects_a_missing_value_on_day0(method):
    # A cell that does not parse becomes NaN; a NaN effect must not come out as the smallest possible p.
    df = mix_panel(TRUE_W, noise=0.05, seed=3)
    df.loc[S.DAY0, "t"] = np.nan
    with pytest.raises(ValueError, match="Missing values"):
        S.placebo_test(df, "t", CONTROLS, method=method)


def test_placebo_test_rejects_a_missing_value_on_a_placebo_date():
    # A NaN placebo would count as smaller than the real effect and leave the 95th percentile as NaN.
    df = mix_panel(TRUE_W, noise=0.05, seed=3)
    df.loc["2026-03-31", "t"] = np.nan
    with pytest.raises(ValueError, match="Missing values"):
        S.placebo_test(df, "t", CONTROLS)
