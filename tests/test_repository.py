"""Tests for the file source and Oracle schema validation."""

from datetime import date

import pandas as pd
import pytest

from src import repository
from src.column_map import COLUMN_NAMES
from src.repository import FileSource, SchemaValidationError
from src.tables import DATE_COLUMN


def test_file_source_exposes_ordered_dates_and_ranges() -> None:
    source = FileSource()
    dates = source.list_dates()

    assert dates == sorted(dates, reverse=True)
    assert source.latest_date() == dates[0]
    assert source.get_row(dates[0])[DATE_COLUMN].date() == dates[0]
    assert source.get_range(dates[-1], dates[0])[DATE_COLUMN].dt.date.tolist() == (
        dates[::-1]
    )
    assert source.previous_date(dates[0]) == dates[1]


def test_file_source_comparison_dates_fall_back_to_available_days() -> None:
    source = FileSource()

    assert source.month_start_date(date(2026, 11, 9)) == date(2026, 11, 2)
    assert source.same_day_last_month(date(2026, 11, 9)) == date(2026, 10, 9)
    assert source.year_start_date(date(2026, 11, 9)) == date(2026, 9, 29)


def test_file_source_rejects_reversed_range() -> None:
    with pytest.raises(ValueError, match="on or before"):
        FileSource().get_range(date(2026, 11, 9), date(2026, 11, 6))


def test_oracle_schema_error_names_missing_columns(monkeypatch) -> None:
    expected = set(COLUMN_NAMES)
    expected.remove("conv_casa")

    monkeypatch.setattr(
        repository,
        "_query_frame",
        lambda *args, **kwargs: pd.DataFrame(
            {"column_name": sorted(expected)}
        ),
    )

    with pytest.raises(SchemaValidationError, match="conv_casa"):
        repository._validate_oracle_schema.__wrapped__("user", "password", "dsn")


@pytest.mark.parametrize(
    ("scope", "included", "excluded"),
    [
        ("Conventional", "conventional_deposit", "isl_deposit"),
        ("Islamic", "isl_deposit", "conventional_deposit"),
    ],
)
def test_source_retrieval_projects_only_selected_type(
    scope: str, included: str, excluded: str, monkeypatch
) -> None:
    source = FileSource()
    report_date = source.latest_date()
    row = source.get_row(report_date, scope)
    history = source.get_range(report_date, report_date, scope)
    assert included in row and excluded not in row
    assert "credit_card_total" not in row
    assert list(row.index) == list(history.columns)

    queries = []
    monkeypatch.setattr(repository, "_validate_oracle_schema", lambda *_: None)

    def fake_query(query, binds, user, password, dsn, columns):
        queries.append((query, columns))
        return pd.DataFrame([{column: report_date if column == DATE_COLUMN else 1 for column in columns}])

    monkeypatch.setattr(repository, "_query_frame", fake_query)
    result = repository._oracle_get_row.__wrapped__(report_date, "user", "password", "dsn", scope)
    assert included in result and excluded not in result
    assert "credit_card_total" not in result
    assert excluded not in queries[0][0]
    assert "credit_card_total" not in queries[0][0]
    range_result = repository._oracle_get_range.__wrapped__(
        report_date, report_date, "user", "password", "dsn", scope
    )
    assert excluded not in range_result
    assert excluded not in queries[1][0]
    assert "credit_card_total" not in queries[1][0]


def test_invalid_scope_is_rejected_at_source() -> None:
    with pytest.raises(ValueError, match="Unsupported scope"):
        repository._scope_columns("Other")


@pytest.mark.parametrize("scope", ["Conventional", "Islamic", "All"])
def test_get_data_preserves_selected_scope(scope: str, monkeypatch) -> None:
    source = FileSource()
    monkeypatch.setattr(repository, "get_source", lambda: source)

    data = repository.get_data(scope)

    assert tuple(data.columns) == repository._scope_columns(scope)
    assert len(data) == len(source.list_dates())
