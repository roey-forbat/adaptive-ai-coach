"""Training load (analytics.load): hand-computed values, unknown days, statuses. Synthetic."""

from __future__ import annotations

import math
from datetime import date, timedelta

import pandas as pd
import pytest

from coach.analytics.load import (
    MIN_ACWR_DAYS,
    MIN_HISTORY_DAYS,
    TAU_ATL,
    TAU_CTL,
    daily_loads,
    load_series,
    summarize,
)

D0 = date(2026, 10, 1)


def _acts(rows: list[tuple[date, float | None]]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"date": pd.Timestamp(d), "training_load": v} for d, v in rows],
        columns=["date", "training_load"],
    )


def _worn(days: list[date]) -> pd.DataFrame:
    return pd.DataFrame({"date": [pd.Timestamp(d) for d in days]})


def test_rest_day_is_zero_only_when_the_device_was_worn() -> None:
    acts = _acts([(D0, 50.0), (D0, 30.0)])  # two sessions the same day add up
    days = daily_loads(acts, _worn([D0, D0 + timedelta(1)]), D0, D0 + timedelta(2))
    assert days == [(D0, 80.0), (D0 + timedelta(1), 0.0), (D0 + timedelta(2), None)]


def test_a_session_without_garmin_load_makes_its_day_unknown() -> None:
    acts = _acts([(D0, 50.0), (D0, None)])
    assert daily_loads(acts, _worn([D0]), D0, D0) == [(D0, None)]


def test_ewma_matches_the_formula() -> None:
    series = load_series([(D0, 100.0), (D0 + timedelta(1), 100.0)])
    la, lc = 1 - math.exp(-1 / TAU_ATL), 1 - math.exp(-1 / TAU_CTL)
    atl1, ctl1 = 100 * la, 100 * lc
    assert series[0].atl == pytest.approx(atl1)
    assert series[0].ctl == pytest.approx(ctl1)
    assert series[0].tsb is None  # needs yesterday
    assert series[1].atl == pytest.approx(atl1 + la * (100 - atl1))
    assert series[1].tsb == pytest.approx(ctl1 - atl1)  # yesterday's CTL - ATL


def test_unknown_days_carry_values_over_instead_of_counting_as_rest() -> None:
    series = load_series([(D0, 100.0), (D0 + timedelta(1), None), (D0 + timedelta(2), 0.0)])
    assert series[1].atl == series[0].atl and series[1].load is None
    assert series[2].atl < series[1].atl  # a known rest day does lower it


def _steady(days: int, load: float = 60.0) -> list[tuple[date, float | None]]:
    return [(D0 + timedelta(i), load) for i in range(days)]


def test_status_needs_six_weeks_of_history() -> None:
    short = summarize(load_series(_steady(20)))
    assert short.status == "insufficient_baseline" and short.history_days == 20
    assert "6 weeks" in short.reasons[0]
    six_weeks = summarize(load_series(_steady(MIN_HISTORY_DAYS + 5)))
    assert six_weeks.status == "ok" and six_weeks.reasons == []
    assert six_weeks.acwr is None  # still settling: would read as a rise
    long = summarize(load_series(_steady(MIN_ACWR_DAYS + 60)))
    assert long.acwr == pytest.approx(1.0, abs=0.05)  # steady training: no change
    assert long.ctl_change_7d is not None


def test_status_is_incomplete_with_unknown_recent_days() -> None:
    days = _steady(80)
    days[-3] = (days[-3][0], None)
    s = summarize(load_series(days))
    assert s.status == "incomplete" and s.unknown_days_42 == 1
    assert "left out, not guessed" in s.reasons[0]


def test_nothing_recorded() -> None:
    assert summarize([]).status == "insufficient_baseline"
    assert summarize(load_series([(D0, None)])).status == "insufficient_baseline"
