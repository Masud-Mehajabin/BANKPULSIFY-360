"""Tests for date comparison resolution without Streamlit rendering."""

from datetime import date

from src.filters import _resolve_comparison_date


def test_previous_day_skips_missing_calendar_days() -> None:
    available = [date(2026, 11, 6), date(2026, 11, 9)]

    assert _resolve_comparison_date(
        date(2026, 11, 9), "prev", available
    ) == date(2026, 11, 6)


def test_same_day_last_month_uses_latest_available_on_or_before_target() -> None:
    available = [date(2026, 10, 30), date(2026, 11, 30)]

    assert _resolve_comparison_date(
        date(2026, 11, 30), "last_month", available
    ) == date(2026, 10, 30)


def test_first_available_date_has_no_previous_comparison() -> None:
    first = date(2026, 1, 1)

    assert _resolve_comparison_date(first, "prev", [first]) is None
