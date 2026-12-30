"""Deposit distribution tests anchored to the Excel reference figures."""

from datetime import date

import pandas as pd
import pytest

from src.column_map import COLUMN_NAMES
from src.deposit_distribution import (
    build_maturity_distribution,
    build_nature_distribution,
    build_segment_distribution,
)
from src.deposit_pie import (
    MAIN_CATEGORIES,
    _slice_text,
    build_deposit_tree,
    build_maturity_tree,
    build_segment_tree,
)
from src.maturity import MATURITY_BUCKETS
from src.distribution_view import _export_table
from src.tables import to_tidy_tables

REPORT_DATE = date(2026, 11, 9)


def _tables() -> dict[str, pd.DataFrame]:
    row: dict[str, object] = dict.fromkeys(COLUMN_NAMES, 0)
    row.update(
        transaction_date=REPORT_DATE,
        conventional_deposit=11_444.46,
        isl_deposit=521.07,
        total_deposit=11_965.53,
        total_current_conv=2_675.62,
        total_savings_conv=473.40,
        total_snd_conv=451.91,
        conv_casa=3_600.93,
        conv_fdr=5_092.38,
        conv_scheme=2_011.78,
        conv_positive_deposit=7.38,
        conv_other_deposit=731.99,
        total_current_isl=16.54,
        total_savings_isl=13.97,
        total_snd_isl=70.85,
        isl_casa=101.36,
        isl_fdr=349.80,
        isl_scheme=37.50,
        isl_positive_deposit=None,
        isl_other_deposit=32.41,
        corporate_deposit_segment_conv=5_000,
        liability_wealth_segment_conv=2_000,
        treasury_segment_conv=1_000,
        agent_segment_conv=1_000,
        retail_segment_conv=2_000,
        other_segment_conv=444.46,
        corporate_deposit_segment_isl=300,
        retail_segment_isl=221.07,
        deposit_unit_1_conv=2_000,
        deposit_unit_1_isl=60,
    )
    for unit in range(2, 8):
        row[f"deposit_unit_{unit}_conv"] = 500
        row[f"deposit_unit_{unit}_isl"] = 40
    return to_tidy_tables(pd.DataFrame([row]))


def _row(table: pd.DataFrame, label: str) -> pd.Series:
    return table.loc[table["Particulars"].eq(label)].iloc[0]


def test_all_scope_matches_excel_reference() -> None:
    result = build_nature_distribution(_tables(), REPORT_DATE, "All")
    table = result.table

    assert table["Particulars"].tolist() == [
        "Current",
        "Savings",
        "SND",
        "Total CASA",
        "FDR",
        "Scheme",
        "Positive Balance (Loans & Credit Card)",
        "Other Deposit",
        "Total",
    ]
    current = _row(table, "Current")
    assert current["Conventional %"] == pytest.approx(74.30, abs=0.005)
    assert current["Islamic %"] == pytest.approx(16.32, abs=0.005)
    assert _row(table, "SND")["Islamic %"] == pytest.approx(69.90, abs=0.005)
    casa = _row(table, "Total CASA")
    assert casa["Conventional Amount"] == pytest.approx(3_600.93)
    assert casa["Conventional %"] == pytest.approx(30.09, abs=0.005)
    assert casa["Islamic %"] == pytest.approx(0.85, abs=0.005)
    assert _row(table, "FDR")["Conventional %"] == pytest.approx(42.56, abs=0.005)
    assert _row(table, "Scheme")["Conventional %"] == pytest.approx(16.81, abs=0.005)
    positive = _row(table, "Positive Balance (Loans & Credit Card)")
    assert positive["Islamic Amount"] == 0
    assert positive["Conventional %"] == pytest.approx(0.06, abs=0.005)
    total = _row(table, "Total")
    assert total["Conventional Amount"] == pytest.approx(11_444.46)
    assert total["Islamic Amount"] == pytest.approx(521.07)
    assert total["Consolidated Amount"] == pytest.approx(11_965.53)
    assert total["Conventional %"] == pytest.approx(95.65, abs=0.005)
    assert total["Islamic %"] == pytest.approx(4.35, abs=0.005)
    assert total["Consolidated %"] == pytest.approx(100)
    assert result.reconciled


def test_pie_tree_uses_available_nature_breakdowns() -> None:
    distribution = build_nature_distribution(_tables(), REPORT_DATE, "All")
    root = build_deposit_tree(distribution, "All")

    assert tuple(node.name for node in root.children) == MAIN_CATEGORIES
    assert sum(node.amount for node in root.children) == pytest.approx(root.amount)
    casa, fdr, scheme, positive, other = root.children
    assert [node.name for node in casa.children] == ["Current", "Savings", "SND"]
    assert sum(node.amount for node in casa.children) == pytest.approx(casa.amount)
    for node in (casa.children[0], fdr, scheme, positive, other):
        assert [child.name for child in node.children] == ["Conventional", "Islamic"]
        assert sum(child.amount for child in node.children) == pytest.approx(node.amount)
        assert not node.children[0].children

    scoped = build_deposit_tree(
        build_nature_distribution(_tables(), REPORT_DATE, "Islamic"), "Islamic"
    )
    assert not scoped.children[1].children
    assert not scoped.children[0].children[0].children


def test_pie_slice_details_match_existing_scope_percentages() -> None:
    distribution = build_nature_distribution(_tables(), REPORT_DATE, "All")
    casa = build_deposit_tree(distribution, "All").children[0]
    savings = casa.children[1]
    row = _row(distribution.table, "Savings")

    text = _slice_text(savings)
    assert f"{row['Consolidated Amount']:,.2f} Cr" in text
    assert f"Conv: 473.40 Cr · {row['Conventional %']:.2f}%" in text
    assert f"Isl: 13.97 Cr · {row['Islamic %']:.2f}%" in text

    scoped = build_deposit_tree(
        build_nature_distribution(_tables(), REPORT_DATE, "Islamic"), "Islamic"
    )
    assert "Conv:" not in _slice_text(scoped.children[0].children[1])


@pytest.mark.parametrize(
    ("scope", "expected_total"), [("Conventional", 11_444.46), ("Islamic", 521.07)]
)
def test_single_scope_uses_only_that_banking_type(
    scope: str, expected_total: float
) -> None:
    result = build_nature_distribution(_tables(), REPORT_DATE, scope)
    total = _row(result.table, "Total")
    other = "Islamic" if scope == "Conventional" else "Conventional"

    assert total[f"{scope} Amount"] == pytest.approx(expected_total)
    assert total[f"{scope} %"] == pytest.approx(100)
    assert total[f"{other} Amount"] == 0
    assert total["Consolidated Amount"] == pytest.approx(expected_total)
    assert result.reconciled


def test_segments_reconcile_and_use_mapped_names() -> None:
    result = build_segment_distribution(_tables(), REPORT_DATE, "All")
    table = result.table

    assert table["Particulars"].tolist() == [
        "Corporate",
        "Unit 1", "Unit 2", "Unit 3", "Unit 4",
        "Unit 5 (PPP)", "Unit 6", "Unit 7 (Cash Management)",
        "Liability and Wealth",
        "Treasury",
        "Agent Banking",
        "Retail",
        "Other",
        "Total",
    ]
    total = _row(table, "Total")
    assert total["Consolidated Amount"] == pytest.approx(11_965.53)
    assert total["Conventional %"] == pytest.approx(95.65, abs=0.005)
    assert total["Consolidated %"] == pytest.approx(100)
    unit = _row(table, "Unit 1")
    assert unit["Conventional Amount"] == 2_000
    assert unit["Islamic Amount"] == 60
    assert unit["Conventional %"] == pytest.approx(40)
    assert unit["Islamic %"] == pytest.approx(20)
    assert unit["Consolidated %"] == pytest.approx(2_060 / 5_300 * 100)
    assert _export_table(result, "All")["Particulars"].tolist() == table["Particulars"].tolist()
    assert result.reconciled


@pytest.mark.parametrize("scope", ["All", "Conventional", "Islamic"])
def test_segment_pie_corporate_units_use_source_and_scope(scope: str) -> None:
    distribution = build_segment_distribution(_tables(), REPORT_DATE, scope)
    root = build_segment_tree(distribution, scope)
    assert len(root.children) == 6
    corporate = root.children[0]
    assert corporate.name == "Corporate"
    assert [unit.name for unit in corporate.children] == [
        "Unit 1", "Unit 2", "Unit 3", "Unit 4",
        "Unit 5 (PPP)", "Unit 6", "Unit 7 (Cash Management)",
    ]
    assert sum(unit.amount for unit in corporate.children) == pytest.approx(corporate.amount)
    assert corporate.children[0].amount == pytest.approx(
        _row(distribution.table, "Unit 1")["Consolidated Amount"]
    )
    assert len(corporate.children[0].children) == (2 if scope == "All" else 0)


def test_corporate_unit_mismatch_is_flagged_without_changing_values() -> None:
    tables = _tables()
    segments = tables["deposit_segment"]
    segments.loc[
        segments["metric"].eq("Unit 1") & segments["type"].eq("Islamic"), "value"
    ] += 5
    result = build_segment_distribution(tables, REPORT_DATE, "All")

    assert not result.reconciled
    assert _row(result.table, "Unit 1")["Islamic Amount"] == 65
    assert any("Islamic Corporate equals Units 1-7" in check.name and not check.ok
               for check in result.checks)


def test_segment_mismatch_is_flagged() -> None:
    tables = _tables()
    segments = tables["deposit_segment"]
    segments.loc[segments["metric"].eq("Treasury"), "value"] += 50

    assert not build_segment_distribution(tables, REPORT_DATE, "Conventional").reconciled


def test_scoped_distribution_export_excludes_other_banking_type() -> None:
    distribution = build_nature_distribution(_tables(), REPORT_DATE, "Islamic")
    frame = _export_table(distribution, "Islamic")
    assert frame.columns.tolist() == ["Particulars", "Islamic Amount", "Islamic %"]


def test_zero_total_gives_zero_percentages() -> None:
    row: dict[str, object] = dict.fromkeys(COLUMN_NAMES, 0)
    row["transaction_date"] = REPORT_DATE
    tables = to_tidy_tables(pd.DataFrame([row]))

    result = build_nature_distribution(tables, REPORT_DATE, "All")

    assert result.table["Consolidated %"].eq(0).all()


def test_time_deposit_maturity_scopes_and_reconciliation() -> None:
    tables = _tables()
    frame = tables["maturity_td"]
    frame.loc[frame["type"].eq("Conventional") & frame["metric"].eq("0-1M"), "value"] = 7104.16
    frame.loc[frame["type"].eq("Islamic") & frame["metric"].eq("2-3M"), "value"] = 387.30

    all_scope = build_maturity_distribution(tables, REPORT_DATE, "All")
    islamic = build_maturity_distribution(tables, REPORT_DATE, "Islamic")
    assert all_scope.table["Particulars"].tolist() == [*MATURITY_BUCKETS, "Total"]
    assert all_scope.reconciled and islamic.reconciled
    assert all_scope.total == pytest.approx(7491.46)
    assert _row(all_scope.table, "0-1M")["Consolidated %"] == pytest.approx(7104.16 / 7491.46 * 100)
    assert islamic.total == pytest.approx(387.30)
    assert _row(islamic.table, "2-3M")["Conventional Amount"] == 0
    assert _row(islamic.table, "2-3M")["Consolidated %"] == pytest.approx(100)

    frame.loc[frame["type"].eq("Islamic"), "value"] = 0
    mismatch = build_maturity_distribution(tables, REPORT_DATE, "Islamic")
    assert not mismatch.reconciled
    assert mismatch.table["Consolidated %"].eq(0).all()


@pytest.mark.parametrize("scope", ["All", "Conventional", "Islamic"])
def test_maturity_pie_uses_bucket_values_and_banking_types(scope: str) -> None:
    tables = _tables()
    frame = tables["maturity_td"]
    frame.loc[frame["type"].eq("Conventional") & frame["metric"].eq("0-1M"), "value"] = 600
    frame.loc[frame["type"].eq("Islamic") & frame["metric"].eq("0-1M"), "value"] = 100
    frame.loc[frame["type"].eq("Islamic") & frame["metric"].eq("2-3M"), "value"] = 50
    distribution = build_maturity_distribution(tables, REPORT_DATE, scope)
    root = build_maturity_tree(distribution, scope)

    assert [node.name for node in root.children] == list(MATURITY_BUCKETS)
    assert sum(node.amount for node in root.children) == pytest.approx(distribution.total)
    bucket = root.children[0]
    row = _row(distribution.table, "0-1M")
    assert bucket.amount == pytest.approx(row["Consolidated Amount"])
    assert bucket.details[0][2] == pytest.approx(row[f"{bucket.details[0][0]} %"])
    assert len(bucket.children) == (2 if scope == "All" else 0)
    if scope == "All":
        assert [node.amount for node in bucket.children] == [600, 100]
