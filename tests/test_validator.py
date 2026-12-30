"""Tests for selected-date reconciliation and source-quality checks."""

from datetime import date

import pandas as pd
import pytest

from src.validator import validate_data


def _check(report, name: str):
    return next(check for check in report.checks if check.name == name)


def test_validation_runs_reconciliations_independent_of_scope(reference_row) -> None:
    reference = date(2026, 11, 9)
    frame = pd.DataFrame([reference_row])
    report = validate_data(
        frame,
        reference,
        history=frame,
        available_dates=[reference],
        as_of=reference,
    )

    assert _check(
        report, "Total deposits equal Conventional + Islamic"
    ).status == "OK"
    assert _check(
        report, "Total loans equal Conventional + Islamic"
    ).status == "OK"
    assert _check(
        report, "Conventional corporate loans equal Units 1-7"
    ).status == "OK"
    assert _check(
        report, "Conventional stored ADR matches loans / deposits"
    ).status == "WARN"
    assert _check(report, "Source NULL columns").details == "conv_casa"
    assert _check(report, "Missing dates in last 30 calendar days").status == "INFO"
    assert report.selected_date == reference
    assert report.null_columns == ("conv_casa",)


def test_accounting_checks_use_the_configured_tolerance(reference_row) -> None:
    reference_row["total_deposit"] += 0.049
    report = validate_data(
        pd.Series(reference_row),
        tolerance=0.05,
        as_of=date(2026, 11, 9),
    )

    assert _check(
        report, "Total deposits equal Conventional + Islamic"
    ).status == "OK"

    reference_row["total_deposit"] += 0.01
    report = validate_data(
        pd.Series(reference_row),
        tolerance=0.05,
        as_of=date(2026, 11, 9),
    )
    assert _check(
        report, "Total deposits equal Conventional + Islamic"
    ).status == "FAIL"


def test_negative_values_and_stale_dates_are_warned(reference_row) -> None:
    reference = date(2026, 11, 9)
    reference_row["conv_fdr"] = -1
    report = validate_data(
        pd.Series(reference_row),
        history=pd.DataFrame([reference_row]),
        available_dates=[reference],
        as_of=date(2026, 11, 12),
    )

    negative = _check(report, "Negative source values")
    assert negative.status == "WARN"
    assert "conv_fdr" in negative.details
    freshness = _check(report, "Latest reporting date freshness")
    assert freshness.status == "WARN"
    assert freshness.diff == 3


def test_selected_date_is_required_when_not_present(reference_row) -> None:
    frame = pd.DataFrame([reference_row])

    with pytest.raises(ValueError, match="No data row found"):
        validate_data(frame, date(2026, 11, 8))
