"""Tests for scope-aware maturity and funding balance helpers."""

from datetime import date

import pandas as pd
import pytest

from src.maturity import funding_period_value, maturity_matrix
from src.metrics import bond_coverage, maturity_gap
from src.tables import to_tidy_tables

REPORT_DATE = date(2026, 11, 9)


@pytest.fixture
def maturity_tables(reference_row: dict[str, object]) -> dict[str, pd.DataFrame]:
    row = reference_row.copy()
    row.update(
        {
            "one_month_maturity_conv": 10,
            "three_moths_maturity_conv": 20,
            "six_moths_maturity_conv": 30,
            "twelve_moths_maturity_conv": 40,
            "twelve_months_above_conv": 50,
            "one_month_maturity_isl": 5,
            "three_moths_maturity_isl": 10,
            "six_moths_maturity_isl": 15,
            "twelve_moths_maturity_isl": 20,
            "twelve_months_above_isl": 25,
            "one_moths_maturity_lon_conv": 8,
            "three_moths_maturity_lon_conv": 16,
            "six_moths_maturity_lon_conv": 24,
            "twelve_moths_maturity_lon_conv": 32,
            "twelve_months_above_lon_conv": 40,
            "one_moths_maturity_lon_isl": 4,
            "three_moths_maturity_lon_isl": 8,
            "six_moths_maturity_lon_isl": 12,
            "twelve_moths_maturity_lon_isl": 16,
            "twelve_months_above_lon_isl": 20,
            "three_moths_maturity_bond_conv": 2,
            "six_moths_maturity_bond_conv": 3,
            "twelve_moths_maturity_bond_conv": 4,
            "twelve_months_above_bond_conv": 5,
            "three_moths_maturity_bond_isl": 1,
            "six_moths_maturity_bond_isl": 2,
            "twelve_moths_maturity_bond_isl": 3,
            "twelve_months_above_bond_isl": 4,
            "bond_conv": 120,
            "bond_last_date": 115,
            "bond_this_month": 110,
            "placement_share_last_date": 70,
            "placement_share_this_month": 60,
            "pref_share_last_month": 55,
            "borrowing_share_last_date": 35,
            "borrowing_share_this_month": 30,
        }
    )
    return to_tidy_tables(pd.Series(row))


def test_maturity_matrix_is_scope_filtered_and_preserves_bucket_order(
    maturity_tables: dict[str, pd.DataFrame],
) -> None:
    matrix = maturity_matrix(
        maturity_tables,
        "maturity_td",
        REPORT_DATE,
        "Conventional",
    )

    assert matrix.index.tolist() == ["0-1M", "2-3M", "4-6M", "7-12M", "Above 12M"]
    assert matrix.columns.tolist() == ["Conventional"]
    assert matrix["Conventional"].tolist() == [10, 20, 30, 40, 50]


def test_bond_matrix_omits_unavailable_one_month_bucket(
    maturity_tables: dict[str, pd.DataFrame],
) -> None:
    matrix = maturity_matrix(
        maturity_tables,
        "maturity_bond",
        REPORT_DATE,
        "All",
    )

    assert matrix.index.tolist() == ["2-3M", "4-6M", "7-12M", "Above 12M"]
    assert matrix.loc["2-3M", "Conventional"] == 2
    assert matrix.loc["2-3M", "Islamic"] == 1


def test_maturity_gap_and_bond_coverage_use_within_year_buckets(
    maturity_tables: dict[str, pd.DataFrame],
) -> None:
    gap = maturity_gap(maturity_tables, "All", REPORT_DATE)
    coverage = bond_coverage(maturity_tables, "All", REPORT_DATE)

    expected_gap = sum((8, 16, 24, 32, 4, 8, 12, 16)) - sum(
        (10, 20, 30, 40, 5, 10, 15, 20)
    )
    expected_coverage = sum((3, 5, 7)) / sum((10, 20, 30, 40, 5, 10, 15, 20))

    assert gap.value == pytest.approx(expected_gap)
    assert coverage.value == pytest.approx(expected_coverage)


def test_funding_period_helper_reports_missing_period_as_unavailable(
    maturity_tables: dict[str, pd.DataFrame],
) -> None:
    current = funding_period_value(
        maturity_tables,
        REPORT_DATE,
        "Government bond",
        "Current",
    )
    this_month_pref = funding_period_value(
        maturity_tables,
        REPORT_DATE,
        "Preference share",
        "This Month",
    )

    assert current == 120
    assert this_month_pref is None
