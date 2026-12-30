"""Tests for reference totals and tidy BI table output."""

import pandas as pd
import pytest

from src.tables import print_tidy_tables, to_tidy_tables
from src.repository import _scope_columns
from src.tidy_lookup import tidy_amount
from src.validator import validate_data


def test_reference_row_produces_every_tidy_table(reference_row) -> None:
    row = pd.Series(reference_row)
    tables = to_tidy_tables(row)

    assert set(tables) == {
        "kpi_totals",
        "deposit_nature",
        "deposit_segment",
        "loan_nature",
        "loan_segment",
        "loan_division",
        "loan_class",
        "maturity_td",
        "maturity_loan",
        "maturity_bond",
        "ratios",
        "funding",
        "nonfunded",
        "cards",
    }

    kpis = tables["kpi_totals"].set_index(["type", "metric"])["value"]
    assert kpis.loc["Conventional", "Deposits"] == 11_444.46
    assert kpis.loc["Islamic", "Deposits"] == 521.07
    assert kpis.loc["Conventional", "Loans"] == 7_559.75
    assert kpis.loc["Islamic", "Loans"] == 392.85

    this_year_total = tables["nonfunded"].loc[
        (tables["nonfunded"]["service"] == "Total")
        & (tables["nonfunded"]["period"] == "This Year"),
        "value",
    ].item()
    assert this_year_total == 10_261.87

    conventional_corporate = tables["loan_segment"].loc[
        (tables["loan_segment"]["type"] == "Conventional")
        & (tables["loan_segment"]["metric"] == "Corporate"),
        "value",
    ].item()
    assert conventional_corporate == 2_800
    conventional_other = tables["loan_segment"].loc[
        (tables["loan_segment"]["type"] == "Conventional")
        & (tables["loan_segment"]["metric"] == "Other"),
        "value",
    ].item()
    assert conventional_other == 2_209.75

    conventional_adr = tables["ratios"].loc[
        (tables["ratios"]["type"] == "Conventional")
        & (tables["ratios"]["metric"] == "ADR"),
        "value",
    ].item()
    assert conventional_adr == pytest.approx(0.0947)
    assert tables["maturity_bond"]["metric"].eq("0-1M").sum() == 0


def test_null_columns_are_recorded_and_tidy_values_are_zero(reference_row) -> None:
    frame = pd.DataFrame([reference_row])
    report = validate_data(frame)
    tables = to_tidy_tables(frame)

    assert report.null_columns == ("conv_casa",)
    casa = tables["deposit_nature"].loc[
        (tables["deposit_nature"]["type"] == "Conventional")
        & (tables["deposit_nature"]["metric"] == "CASA"),
        "value",
    ].item()
    assert casa == 0


@pytest.mark.parametrize("scope", ["Conventional", "Islamic"])
def test_scoped_conversion_contains_only_selected_data(reference_row, scope: str) -> None:
    row = pd.Series(reference_row).loc[list(_scope_columns(scope))]
    tables = to_tidy_tables(row, scope)
    for name in ("kpi_totals", "deposit_nature", "loan_segment", "ratios"):
        assert set(tables[name]["type"]) == {scope}
    for name in ("funding", "cards", "nonfunded"):
        assert tables[name].empty
    report = validate_data(row, scope=scope)
    other = "Islamic" if scope == "Conventional" else "Conventional"
    assert not any(other in check.name for check in report.checks)
    assert "credit_card_total" not in report.null_counts
    if scope == "Conventional":
        casa = tables["deposit_nature"].loc[
            tables["deposit_nature"]["metric"].eq("CASA"), "value"
        ].item()
        assert casa == 0


def test_all_kpi_totals_are_the_sum_of_both_types(reference_row) -> None:
    reference_row["total_deposit"] = 1
    reference_row["total_advanced"] = 2
    totals = to_tidy_tables(pd.Series(reference_row))["kpi_totals"]
    assert totals.loc[totals["metric"].eq("Total deposits"), "value"].item() == pytest.approx(11965.53)
    assert totals.loc[totals["metric"].eq("Total loans"), "value"].item() == pytest.approx(7952.60)


def test_fraction_like_ratios_emit_a_warning(reference_row) -> None:
    reference_row["adr_conv"] = 0.947

    with pytest.warns(UserWarning, match="adr_conv"):
        to_tidy_tables(pd.Series(reference_row))


def test_print_tidy_tables_prints_each_requested_table(reference_row, capsys) -> None:
    print_tidy_tables(pd.Series(reference_row))

    output = capsys.readouterr().out
    assert "kpi_totals" in output
    assert "nonfunded" in output
    assert "cards" in output
    assert "10,261.87" not in output
    assert "10261.87" in output


def test_nonfunded_this_year_total_matches_reference_and_missing_period_is_none(
    reference_row,
) -> None:
    tables = to_tidy_tables(pd.Series(reference_row))
    report_date = pd.Timestamp(tables["nonfunded"]["report_date"].iloc[0]).date()

    total = tidy_amount(
        tables, "nonfunded", report_date, service="Total", period="This Year"
    )

    assert total == pytest.approx(10261.87, abs=0.05)
    assert (
        tidy_amount(tables, "nonfunded", report_date, service="Total", period="Last Month")
        is None
    )
