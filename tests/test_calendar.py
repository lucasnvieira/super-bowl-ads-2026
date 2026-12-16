"""Study calendar: game day, pre window, event block and placebo dates.

Off-by-one errors here change the baseline and the placebo set without any error,
so the windows quoted in the README and in numbers.md are pinned down.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import sbads as S  # noqa: E402

# Same range as the Google Trends exports: Dec 1, 2025 to Mar 31, 2026 (121 days).
DATES = pd.date_range("2025-12-01", "2026-03-31")
FRAME = pd.DataFrame({"x": 1.0}, index=DATES)


def in_event_block(days):
    return (days >= S.EVENT_BLOCK[0]) & (days <= S.EVENT_BLOCK[1])


def test_game_day_is_sunday_and_day0_is_the_next_day():
    assert len(DATES) == 121
    assert S.GAME_DAY.day_name() == "Sunday"
    assert S.DAY0 - S.GAME_DAY == pd.Timedelta(days=1)
    assert S.EVENT_BLOCK[1] - S.EVENT_BLOCK[0] == pd.Timedelta(days=14)


def test_main_pre_window_is_jan4_to_feb7_without_game_day():
    pre = S.pre_window(S.DAY0)
    assert len(pre) == S.PRE_DAYS == 35
    assert pre[0] == pd.Timestamp("2026-01-04")
    assert pre[-1] == pd.Timestamp("2026-02-07")
    assert S.GAME_DAY not in pre
    assert list(pre) == list(pd.date_range("2026-01-04", "2026-02-07"))


@pytest.mark.parametrize("day0", ["2026-01-20", "2026-02-07", "2026-02-23", "2026-03-01", "2026-03-31"])
@pytest.mark.parametrize("n", [21, 35, 56])
def test_pre_window_has_n_days_before_day0_outside_event_block(day0, n):
    day0 = pd.Timestamp(day0)
    pre = S.pre_window(day0, n=n)
    assert len(pre) == n
    assert pre.is_unique and pre.is_monotonic_increasing
    assert (pre < day0).all()
    assert not in_event_block(pre).any()


def test_pre_window_after_event_block_jumps_over_it():
    pre = S.pre_window(pd.Timestamp("2026-03-01"))
    assert pre[-1] == pd.Timestamp("2026-02-28")
    assert pd.Timestamp("2026-02-23") in pre
    assert pd.Timestamp("2026-02-07") in pre  # resumes right before the game day
    assert pre[0] == pd.Timestamp("2026-01-10")


def test_pre_window_without_exclusion_is_contiguous():
    pre = S.pre_window(pd.Timestamp("2026-03-01"), n=10, exclude=None)
    assert list(pre) == list(pd.date_range("2026-02-19", "2026-02-28"))


def test_placebo_counts_match_the_published_ones():
    # numbers.md and the report: 71 placebo dates for day 0 and 59 seven-day windows.
    assert len(S.placebo_dates(FRAME, 1)) == 71
    assert len(S.placebo_dates(FRAME, 7)) == 59


def test_placebo_dates_bounds():
    dates = S.placebo_dates(FRAME, 1)
    assert dates[0] == pd.Timestamp("2026-01-05")  # first day with 35 baseline days in the data
    assert dates[-1] == pd.Timestamp("2026-03-31")
    assert pd.Timestamp("2026-02-07") in dates and pd.Timestamp("2026-02-23") in dates
    for d in (S.GAME_DAY, S.DAY0, S.EVENT_BLOCK[1]):
        assert d not in dates
    week = S.placebo_dates(FRAME, 7)
    assert week[0] == pd.Timestamp("2026-01-05") and week[-1] == pd.Timestamp("2026-03-25")
    assert pd.Timestamp("2026-02-01") in week and pd.Timestamp("2026-02-02") not in week


@pytest.mark.parametrize("horizon", [1, 7])
def test_placebo_windows_stay_outside_event_block_and_inside_data(horizon):
    for d in S.placebo_dates(FRAME, horizon):
        post = pd.date_range(d, periods=horizon)
        assert not in_event_block(post).any()
        assert post[-1] <= DATES[-1]
        pre = S.pre_window(d)
        assert pre[0] >= DATES[0]
        assert not in_event_block(pre).any()


def test_shorter_pre_window_allows_earlier_placebos():
    dates = S.placebo_dates(FRAME, 1, pre_days=21)
    assert dates[0] == pd.Timestamp("2025-12-22")
    assert len(dates) == 71 + 14
