"""Tests for scope-aware loan analysis tables."""

from datetime import date

import pandas as pd
import pytest

from src.loan_analysis import (
    loan_breakdown,
    loan_segment_movement,
    loan_total,
    loan_treemap_rows,
)
from src.tables import to_tidy_tables

REPORT_DATE = date(2026, 11, 9)


@pytest.fixture
def loan_tables(reference_row: dict[str, object]) -> dict[str, pd.DataFrame]:
    return to_tidy_tables(pd.Series(reference_row))


@pytest.mark.parametrize("scope", ["All", "Conventional", "Islamic"])
@pytest.mark.parametrize("table_name", ["loan_nature", "loan_segment", "loan_division"])
def test_loan_breakdowns_reconcile_to_scope_total(
    loan_tables: dict[str, pd.DataFrame],
    scope: str,
    table_name: str,
) -> None:
    rows = loan_breakdown(
        loan_tables,
        table_name,
        REPORT_DATE,
        scope,
        top_level_only=table_name == "loan_segment",
    )

    assert rows.groupby("type")["value"].sum().sum() == pytest.approx(
        loan_total(loan_tables, REPORT_DATE, scope),
        abs=0.05,
    )
    if table_name in {"loan_nature", "loan_division"}:
        assert rows["metric"].eq("Unallocated / reconciliation").any()


def test_treemap_corporate_units_reconcile_to_corporate_parent(
    loan_tables: dict[str, pd.DataFrame],
) -> None:
    nodes = loan_treemap_rows(loan_tables, REPORT_DATE, "All")

    for segment_type in ("Conventional", "Islamic"):
        type_id = f"type:{segment_type}"
        corporate_id = f"type:{segment_type}|Corporate"
        segment_total = nodes.loc[nodes["parent_id"].eq(type_id), "amount"].sum()
        assert segment_total == pytest.approx(
            loan_tables["kpi_totals"].loc[
                loan_tables["kpi_totals"]["type"].eq(segment_type)
                & loan_tables["kpi_totals"]["metric"].eq("Loans"),
                "value",
            ].item()
        )
        corporate = nodes.loc[nodes["id"].eq(corporate_id), "amount"].item()
        units = nodes.loc[nodes["parent_id"].eq(corporate_id), "amount"].sum()
        assert units == pytest.approx(corporate)
    assert nodes.loc[nodes["id"].eq("scope:All"), "amount"].item() == pytest.approx(
        loan_total(loan_tables, REPORT_DATE, "All")
    )


def test_sme_and_agri_division_is_preserved_as_a_single_group(
    loan_tables: dict[str, pd.DataFrame],
) -> None:
    divisions = loan_breakdown(
        loan_tables,
        "loan_division",
        REPORT_DATE,
        "Conventional",
    )

    assert divisions["metric"].eq("SME and Agri Banking").sum() == 1


def test_segment_movement_uses_scope_share_when_percent_mode(
    reference_row: dict[str, object],
) -> None:
    previous = reference_row.copy()
    previous["transaction_date"] = date(2026, 11, 6)
    current = reference_row.copy()
    current["loan_unit_1_conv"] = 1_100
    tables = to_tidy_tables(pd.DataFrame([previous, current]))

    movement = loan_segment_movement(
        tables,
        REPORT_DATE,
        date(2026, 11, 6),
        "Conventional",
        "% of scope total",
    )
    corporate = movement.loc[movement["metric"].eq("Corporate"), "change"].item()

    assert corporate != 0
