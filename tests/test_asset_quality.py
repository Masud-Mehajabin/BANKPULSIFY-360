"""Tests for scope-aware asset quality calculations."""

from datetime import date

import pandas as pd
import pytest

from src.asset_quality import classification_movement, npl_trend, quality_class_rows
from src.metrics import npl_ratio
from src.tables import to_tidy_tables

REFERENCE_DATE = date(2026, 11, 9)


def _quality_row(
    reference_row: dict[str, object],
    report_date: date,
    *,
    conv_ss: float,
    conv_df: float,
    conv_bl: float,
    isl_ss: float = 0,
    isl_df: float = 0,
    isl_bl: float = 0,
) -> dict[str, object]:
    row = reference_row.copy()
    row["transaction_date"] = report_date
    row["ss_conv"] = conv_ss
    row["df_conv"] = conv_df
    row["bl_conv"] = conv_bl
    row["ss_isl"] = isl_ss
    row["df_isl"] = isl_df
    row["bl_isl"] = isl_bl
    return row


@pytest.fixture
def reference_quality_tables(
    reference_row: dict[str, object],
) -> dict[str, pd.DataFrame]:
    row = _quality_row(
        reference_row,
        REFERENCE_DATE,
        conv_ss=500,
        conv_df=250,
        conv_bl=289.44,
        isl_ss=0.5,
        isl_df=0.2,
        isl_bl=0.006,
    )
    return to_tidy_tables(pd.Series(row))


@pytest.mark.parametrize(
    ("scope", "expected"),
    [
        ("Conventional", 0.1375),
        ("Islamic", 0.0018),
        ("All", 0.1308),
    ],
)
def test_reference_npl_values(
    reference_quality_tables: dict[str, pd.DataFrame],
    scope: str,
    expected: float,
) -> None:
    assert npl_ratio(reference_quality_tables, scope, REFERENCE_DATE).value == (
        pytest.approx(expected, abs=0.0001)
    )


def test_classification_rows_follow_requested_scope(
    reference_quality_tables: dict[str, pd.DataFrame],
) -> None:
    rows = quality_class_rows(reference_quality_tables, REFERENCE_DATE, "Islamic")

    assert set(rows["type"]) == {"Islamic"}
    assert rows.loc[rows["metric"].eq("Bad/loss"), "value"].item() == pytest.approx(
        0.006
    )


def test_npl_trend_includes_only_available_transaction_dates(
    reference_row: dict[str, object],
) -> None:
    dates = [date(2026, 11, 6), date(2026, 11, 9)]
    rows = [
        _quality_row(
            reference_row,
            dates[0],
            conv_ss=100,
            conv_df=50,
            conv_bl=50,
        ),
        _quality_row(
            reference_row,
            dates[1],
            conv_ss=500,
            conv_df=250,
            conv_bl=289.44,
        ),
    ]
    tables = to_tidy_tables(pd.DataFrame(rows))

    trend = npl_trend(tables, dates, "Conventional")

    assert pd.to_datetime(trend["report_date"]).dt.date.tolist() == dates
    assert trend["npl_ratio"].iloc[0] == pytest.approx(200 / 7_559.75)
    assert trend["npl_ratio"].iloc[1] == pytest.approx(0.1375, abs=0.0001)


def test_classification_movement_reports_net_sma_and_npl_changes(
    reference_row: dict[str, object],
) -> None:
    previous_date = date(2026, 11, 6)
    previous = _quality_row(
        reference_row,
        previous_date,
        conv_ss=100,
        conv_df=50,
        conv_bl=50,
    )
    current = _quality_row(
        reference_row,
        REFERENCE_DATE,
        conv_ss=200,
        conv_df=75,
        conv_bl=50,
    )
    previous["sma_conv"] = 300
    current["sma_conv"] = 250
    tables = to_tidy_tables(pd.DataFrame([previous, current]))

    movement = classification_movement(
        tables,
        REFERENCE_DATE,
        previous_date,
        "Conventional",
    ).set_index("metric")

    assert movement.loc["SMA", "change"] == pytest.approx(-50)
    assert movement.loc["NPL (SS + DF + BL)", "change"] == pytest.approx(125)
