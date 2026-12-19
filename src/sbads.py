"""Estimators for the Super Bowl LX ads study.

Every brand group is a small panel: one advertiser (treated) and 3 or 4 brands of the
same category that did not advertise (controls), one Google Trends value per day.

Two textbook estimators, both following Facure, *Causal Inference in Python*
(ch. 8 Difference-in-Differences and ch. 9 Synthetic Control):

* did_effect: canonical 2x2 difference-in-differences, run date by date
  ("effect dynamics over time", ch. 8).
* synth_effect: canonical synthetic control, non-negative weights that sum to 1 (ch. 9).

Both work on each series divided by its own pre-period mean, so every brand starts
at 1.0 (100% of its baseline). The identifying assumption is therefore parallel trends
in proportional terms, not in Trends points (parallel trends is not scale invariant,
ch. 8). The README discusses why.

Inference uses placebos in time: the same estimator is applied to dates without a
Super Bowl and the real estimate is ranked against that distribution. With one
treated unit per group, clustered standard errors and the unit block bootstrap do not
work (ch. 8, "Inference"; ch. 9, "Inference").
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize

GAME_DAY = pd.Timestamp("2026-02-08")  # Super Bowl LX, Sunday, kickoff 6:30 p.m. ET
DAY0 = pd.Timestamp("2026-02-09")  # first Trends day that holds the game (fixed a priori, see README)
PRE_DAYS = 35  # five full weeks before day 0
EVENT_BLOCK = (GAME_DAY, pd.Timestamp("2026-02-22"))  # game day to two weeks after: never used as a placebo or placebo baseline


@dataclass(frozen=True)
class Group:
    name: str
    treated: tuple[str, ...]
    controls: tuple[str, ...]


GROUPS = [
    Group("hr", ("Rippling",), ("Gusto", "Deel", "Paychex", "Justworks")),
    Group("ai", ("Base44", "Genspark"), ("Lovable", "Replit", "Perplexity")),
    Group("boots", ("Tecovas",), ("Ariat", "Boot Barn", "Lucchese", "Justin Boots")),
    Group("hydration", ("liquid iv",), ("LMNT", "Pedialyte", "Nuun", "Electrolit")),
]


LABELS = {"liquid iv": "Liquid I.V."}  # search term -> brand name shown in the report


def label(term: str) -> str:
    return LABELS.get(term, term)


def read_trends_csv(path: Path) -> pd.DataFrame:
    """Read one Google Trends 'Interest over time' export (any UI language).

    The file starts with a category line and a blank line; the header holds
    'Term: (Country)'. Values '<1' become 0.5.
    """
    df = pd.read_csv(path, skiprows=2)
    df = df.rename(columns={df.columns[0]: "date"})
    df["date"] = pd.to_datetime(df["date"])
    df.columns = ["date"] + [c.split(":")[0].strip() for c in df.columns[1:]]
    for c in df.columns[1:]:
        values = df[c].astype(str).str.strip().replace("<1", "0.5")
        df[c] = pd.to_numeric(values, errors="coerce")
    return df.set_index("date").sort_index()


def load_all(raw_dir: Path) -> dict[str, pd.DataFrame]:
    """Map each group to its export by the terms in the header, whatever the file name."""
    frames = [read_trends_csv(p) for p in sorted(raw_dir.glob("*.csv"))]
    out = {}
    for g in GROUPS:
        terms = {t.lower() for t in g.treated + g.controls}
        for f in frames:
            if {c.lower() for c in f.columns} == terms:
                f.columns = [next(t for t in g.treated + g.controls if t.lower() == c.lower()) for c in f.columns]
                out[g.name] = f
    return out


def pre_window(day0: pd.Timestamp, n: int = PRE_DAYS, exclude=EVENT_BLOCK) -> pd.DatetimeIndex:
    """The n days before day0, skipping days inside the event block (used by placebos)."""
    days, d = [], day0 - pd.Timedelta(days=1)
    while len(days) < n:
        if not (exclude and exclude[0] <= d <= exclude[1]):
            days.append(d)
        d -= pd.Timedelta(days=1)
    return pd.DatetimeIndex(sorted(days))


def normalize(df: pd.DataFrame, pre: pd.DatetimeIndex) -> pd.DataFrame:
    """Each series divided by its mean over the pre window (1.0 = baseline)."""
    baseline = df.loc[pre].mean()
    invalid = baseline[(baseline <= 0) | ~np.isfinite(baseline)]
    if not invalid.empty:
        raise ValueError(f"Expected a positive baseline for {', '.join(invalid.index)}")
    return df / baseline


def did_effect(df: pd.DataFrame, treated: str, controls, pre, post) -> float:
    """2x2 DiD in proportional terms: (treated post - pre) - (controls post - pre).

    Equivalent to the TWFE regression y ~ treated:post + C(unit) + C(date) with one
    treated unit and the controls averaged (checked in tests/test_estimators.py).
    """
    n = normalize(df[[treated, *controls]], pre)
    ctrl = n[list(controls)].mean(axis=1)
    return float((n.loc[post, treated].mean() - 1.0) - (ctrl.loc[post].mean() - 1.0))


def synth_weights(df: pd.DataFrame, treated: str, controls, pre) -> np.ndarray:
    """Canonical synthetic control: argmin ||y_pre - Y_pre w||^2, w >= 0, sum(w) = 1."""
    n = normalize(df[[treated, *controls]], pre)
    y, Y = n.loc[pre, treated].to_numpy(), n.loc[pre, list(controls)].to_numpy()
    k = Y.shape[1]
    res = minimize(
        lambda w: np.sum((y - Y @ w) ** 2),
        np.full(k, 1 / k),
        bounds=[(0, 1)] * k,
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
        method="SLSQP",
    )
    if not res.success:
        raise RuntimeError(f"Synthetic control did not converge for {treated}: {res.message}")
    return res.x


def synth_effect(df: pd.DataFrame, treated: str, controls, pre, post) -> float:
    """Treated minus its synthetic control over the post days, in share of baseline."""
    w = synth_weights(df, treated, controls, pre)
    n = normalize(df[[treated, *controls]], pre)
    synth = n[list(controls)].to_numpy() @ w
    gap = n[treated].to_numpy() - synth
    return float(pd.Series(gap, index=n.index).loc[post].mean())


ESTIMATORS = {"did": did_effect, "synth": synth_effect}


def estimate(df, treated, controls, day0=DAY0, horizon=1, method="did", pre_days=PRE_DAYS) -> float:
    pre = pre_window(day0, n=pre_days)
    post = pd.date_range(day0, periods=horizon)
    return ESTIMATORS[method](df, treated, controls, pre, post)


def placebo_dates(df: pd.DataFrame, horizon: int = 1, pre_days: int = PRE_DAYS) -> list[pd.Timestamp]:
    """Fake day-0 dates: the whole post window outside the event block and a full pre window in the data."""
    out = []
    for d in df.index:
        post = pd.date_range(d, periods=horizon)
        if post[-1] > df.index[-1] or (post[-1] >= EVENT_BLOCK[0] and post[0] <= EVENT_BLOCK[1]):
            continue
        if pre_window(d, n=pre_days)[0] < df.index[0]:
            continue
        out.append(d)
    return out


def placebo_test(df, treated, controls, horizon=1, method="did", pre_days=PRE_DAYS) -> dict:
    """Rank the real estimate among placebo-in-time estimates (one-sided: is the lift unusually large?)."""
    real = estimate(df, treated, controls, horizon=horizon, method=method, pre_days=pre_days)
    dates = placebo_dates(df, horizon, pre_days)
    if not dates:
        raise ValueError(f"No placebo dates available for the {horizon}-day horizon")
    fakes = np.array([
        estimate(df, treated, controls, day0=d, horizon=horizon, method=method, pre_days=pre_days)
        for d in dates
    ])
    # A NaN compares as False: a NaN effect would get the smallest p and a NaN placebo would count as below it.
    if not np.isfinite(real) or not np.isfinite(fakes).all():
        raise ValueError(f"Missing values in the {method} estimates for {treated} ({horizon}-day horizon): check the export")
    p = (1 + np.sum(fakes >= real)) / (1 + len(fakes))
    return {"effect": real, "p": float(p), "n_placebos": int(len(fakes)), "placebo_p95": float(np.percentile(fakes, 95)), "placebos": fakes}


def holm(pvalues) -> np.ndarray:
    """Holm step-down adjusted p-values, in the input order: sorted p_i times (k - i), running max, capped at 1."""
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p, kind="stable")
    out = np.empty(len(p))
    out[order] = np.minimum(1.0, np.maximum.accumulate((len(p) - np.arange(len(p))) * p[order]))
    return out


def dynamics(df, treated, controls, days=range(-14, 15), method="did") -> pd.Series:
    """Effect on each day relative to day 0, always against the same pre window (event-study view)."""
    pre = pre_window(DAY0)
    out = {}
    for k in days:
        d = DAY0 + pd.Timedelta(days=k)
        if d in df.index:
            out[k] = ESTIMATORS[method](df, treated, controls, pre, pd.DatetimeIndex([d]))
    return pd.Series(out)
