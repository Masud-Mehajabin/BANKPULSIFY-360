"""Conventional and Islamic scope helpers."""

import pandas as pd

from config import SCOPES
from src.column_map import COLUMN_MAP
_SCOPE_TOTAL_COLUMNS = {
    "deposit": {
        "All": "total_deposit",
        "Conventional": "conventional_deposit",
        "Islamic": "isl_deposit",
    },
    "advanced": {
        "All": "total_advanced",
        "Conventional": "conventional_advanced",
        "Islamic": "isl_advanced",
    },
}


def apply_scope(df: pd.DataFrame, scope: str) -> pd.DataFrame:
    """Keep the date and source columns for the selected banking type."""

    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope {scope!r}; expected one of {SCOPES}.")
    if scope == "All":
        return df.copy()

    allowed = {
        column
        for groups in COLUMN_MAP.values()
        for column in groups.get(scope, {}).values()
        if column is not None
    }
    columns = [column for column in df.columns if column == "transaction_date" or column in allowed]
    return df.loc[:, columns].copy()


def scope_total(
    df: pd.DataFrame,
    scope: str,
    metric: str = "deposit",
) -> pd.Series:
    """Return per-row deposits or advances for the selected scope, nulls as zero."""

    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope {scope!r}; expected one of {SCOPES}.")
    if metric not in _SCOPE_TOTAL_COLUMNS:
        raise ValueError(
            f"Unsupported total metric {metric!r}; expected one of "
            f"{tuple(_SCOPE_TOTAL_COLUMNS)}."
        )

    types = ("Conventional", "Islamic") if scope == "All" else (scope,)
    columns = [_SCOPE_TOTAL_COLUMNS[metric][segment_type] for segment_type in types]
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(f"Required total columns are missing: {', '.join(missing)}")
    return df[columns].apply(pd.to_numeric, errors="raise").fillna(0).sum(axis=1)
