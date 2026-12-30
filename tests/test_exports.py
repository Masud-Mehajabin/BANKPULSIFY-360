"""Tests for the Excel export workbook."""

from io import BytesIO

import pandas as pd

from src.exports import build_workbook


def test_workbook_has_one_sheet_per_table_and_keeps_rows() -> None:
    frames = {
        "Funding balances": pd.DataFrame({"metric": ["Government bond"], "value": [1.5]}),
        "Credit cards": pd.DataFrame({"metric": ["Total"], "value": [90.0]}),
    }

    workbook = pd.read_excel(BytesIO(build_workbook(frames)), sheet_name=None)

    assert list(workbook) == ["Funding balances", "Credit cards"]
    assert workbook["Credit cards"].to_dict("records") == [{"metric": "Total", "value": 90.0}]


def test_long_sheet_names_are_truncated_to_excel_limit() -> None:
    long_name = "A" * 40
    workbook = pd.read_excel(
        BytesIO(build_workbook({long_name: pd.DataFrame({"x": [1]})})), sheet_name=None
    )

    assert list(workbook) == ["A" * 31]
