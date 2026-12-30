"""Loan distribution tests."""

from datetime import date

import pandas as pd
import pytest

from src.column_map import COLUMN_NAMES
from src.loan_distribution import (
    build_loan_class_distribution,
    build_loan_division_distribution,
    build_loan_maturity_distribution,
    build_loan_nature_distribution,
    build_loan_segment_distribution,
)
from src.tables import to_tidy_tables

REPORT_DATE = date(2026, 11, 9)


def _tables() -> dict[str, pd.DataFrame]:
    row: dict[str, object] = dict.fromkeys(COLUMN_NAMES, 0)
    row.update(
        transaction_date=REPORT_DATE,
        conventional_advanced=1_000,
        isl_advanced=100,
        continuous_loan_conv=400,
        demand_loan_conv=300,
        fixed_term_loan_conv=200,
        short_term_agri_conv=50,
        staff_loan_conv=50,
        continuous_loan_isl=60,
        fixed_term_loan_isl=40,
        loan_retail_conv=300,
        loan_treasury_conv=100,
        loan_unit_1_conv=500,
        loan_retail_isl=100,
    )
    return to_tidy_tables(pd.DataFrame([row]))


def _row(table: pd.DataFrame, label: str) -> pd.Series:
    return table.loc[table["Particulars"].eq(label)].iloc[0]


def test_nature_distribution_reconciles_with_total_loans() -> None:
    result = build_loan_nature_distribution(_tables(), REPORT_DATE, "All")

    assert result.table["Particulars"].tolist() == [
        "Continuous",
        "Demand",
        "Fixed term",
        "Short-term agriculture",
        "Staff",
        "Total",
    ]
    total = _row(result.table, "Total")
    assert total["Consolidated Amount"] == pytest.approx(1_100)
    assert _row(result.table, "Continuous")["Consolidated %"] == pytest.approx(
        460 / 1_100 * 100
    )
    assert result.reconciled


def test_segment_distribution_lists_corporate_first_and_scopes() -> None:
    result = build_loan_segment_distribution(_tables(), REPORT_DATE, "Islamic")

    assert result.table["Particulars"].iloc[0] == "Corporate"
    assert _row(result.table, "Total")["Consolidated Amount"] == pytest.approx(100)
    assert _row(result.table, "Total")["Conventional Amount"] == 0
    assert result.reconciled


def test_nature_mismatch_is_flagged() -> None:
    tables = _tables()
    nature = tables["loan_nature"]
    nature.loc[nature["metric"].eq("Staff"), "value"] += 5

    assert not build_loan_nature_distribution(tables, REPORT_DATE, "All").reconciled


def test_division_includes_reported_sme_group_in_total() -> None:
    tables = _tables()
    division = tables["loan_division"]
    division.loc[
        division["type"].eq("Conventional") & division["metric"].eq("Corporate"),
        "value",
    ] = 800
    division.loc[
        division["type"].eq("Islamic") & division["metric"].eq("Corporate"),
        "value",
    ] = 0
    division.loc[
        division["type"].eq("Conventional") & division["metric"].eq("SME and Agri Banking"),
        "value",
    ] = 200
    division.loc[
        division["type"].eq("Islamic") & division["metric"].eq("SME and Agri Banking"),
        "value",
    ] = 100
    result = build_loan_division_distribution(tables, REPORT_DATE, "All")

    assert _row(result.table, "SME and Agri Banking")["Consolidated Amount"] == 300
    assert _row(result.table, "SME and Agri Banking")["Kind"] == "item"
    assert result.total == 1100
    assert result.reconciled


@pytest.mark.parametrize(
    ("builder", "table", "label"),
    [
        (build_loan_class_distribution, "loan_class", "Standard"),
        (build_loan_maturity_distribution, "maturity_loan", "0-1M"),
    ],
)
def test_new_distributions_scope_percentages_and_reconciliation(
    builder, table: str, label: str
) -> None:
    tables = _tables()
    frame = tables[table]
    frame.loc[frame["type"].eq("Conventional") & frame["metric"].eq(label), "value"] = 1000
    frame.loc[frame["type"].eq("Islamic") & frame["metric"].eq(label), "value"] = 100

    all_scope = builder(tables, REPORT_DATE, "All")
    islamic = builder(tables, REPORT_DATE, "Islamic")
    assert all_scope.reconciled and islamic.reconciled
    assert _row(all_scope.table, label)["Conventional %"] == pytest.approx(1000 / 1100 * 100)
    assert _row(all_scope.table, label)["Consolidated %"] == pytest.approx(100)
    assert islamic.total == 100
    assert _row(islamic.table, label)["Conventional Amount"] == 0

    frame.loc[frame["type"].eq("Islamic") & frame["metric"].eq(label), "value"] = 0
    mismatch = builder(tables, REPORT_DATE, "Islamic")
    assert not mismatch.reconciled
    assert mismatch.table["Consolidated %"].eq(0).all()
