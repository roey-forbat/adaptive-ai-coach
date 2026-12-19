"""v3-7: the lighter option for each session is never more than the plan."""

from __future__ import annotations

from datetime import date

import pytest

from coach.if_tired import if_tired
from coach.program import DaySession

D = date(2026, 12, 20)


def s(kind: str, km: float | None = None) -> DaySession:
    return DaySession(D, kind, kind, "", km)  # type: ignore[arg-type]


def test_long_run_is_two_thirds() -> None:
    assert if_tired(s("long", 12)) == "If you're tired: run about 8 km easy instead of 12."
    assert "two-thirds" in (if_tired(s("long")) or "")


@pytest.mark.parametrize("kind", ["quality", "test", "easy", "strength", "cross"])
def test_every_training_day_has_an_easier_option(kind: str) -> None:
    text = if_tired(s(kind, 8))
    assert text and ("rest" in text or "skip" in text)


@pytest.mark.parametrize("kind", ["rest", "race", "none"])
def test_no_option_on_rest_or_race(kind: str) -> None:
    assert if_tired(s(kind)) is None
    assert if_tired(None) is None
