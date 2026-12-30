"""Tests that the generated sample and SQL DDL match the maintained column map."""

import pandas as pd

from config import PROJECT_ROOT
from src.column_map import COLUMN_MAP, COLUMN_NAMES, COLUMN_LABELS
from src.tables import DATE_COLUMN


def test_sample_has_exact_schema_and_thirty_weekday_rows() -> None:
    sample_path = PROJECT_ROOT / "data" / "sample" / "bi_master_data_sample.csv"
    frame = pd.read_csv(sample_path, parse_dates=[DATE_COLUMN])

    assert tuple(frame.columns) == COLUMN_NAMES
    assert len(frame) == 30
    assert frame[DATE_COLUMN].is_unique
    assert frame[DATE_COLUMN].dt.weekday.lt(5).all()


def test_sql_ddl_and_column_labels_include_all_exact_names() -> None:
    ddl = (PROJECT_ROOT / "docs" / "BI_MASTER_DATA.sql").read_text(
        encoding="utf-8"
    )

    assert all(column in ddl for column in COLUMN_NAMES)
    assert set(COLUMN_LABELS) == set(COLUMN_NAMES)
    assert COLUMN_LABELS["three_moths_maturity_conv"] == (
        "Three Months Maturity Conventional"
    )
    assert "loan_mircro_and_small_conv" in COLUMN_NAMES
    mapped_columns = {
        column
        for blocks in COLUMN_MAP.values()
        for labels in blocks.values()
        for column in labels.values()
        if column is not None
    }
    assert mapped_columns <= set(COLUMN_NAMES)
