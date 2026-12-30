"""Helpers for scope-aware maturity ladders and bank-wide funding balances."""

from datetime import date
from typing import Literal

import pandas as pd

from config import SCOPES

MATURITY_BUCKETS = ("0-1M", "2-3M", "4-6M", "7-12M", "Above 12M")
MATURITY_TABLES = ("maturity_td", "maturity_loan", "maturity_bond")
_TYPES = ("Conventional", "Islamic")
FundingPeriod = Literal["Current", "Last Day", "This Month", "Last Month"]


def _scope_types(scope: str) -> tuple[str, ...]:
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    return _TYPES if scope == "All" else (scope,)


def maturity_rows(
    tables: dict[str, pd.DataFrame],
    table_name: Literal["maturity_td", "maturity_loan", "maturity_bond"],
    report_date: date,
    scope: str,
) -> pd.DataFrame:
    """Return bucket balances for the selected date and scope."""

    if table_name not in MATURITY_TABLES:
        raise ValueError(f"Unsupported maturity table: {table_name!r}")
    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = tables[table_name]
    required = {"report_date", "type", "metric", "value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"Tidy table {table_name!r} is missing: " + ", ".join(sorted(missing))
        )
    dates = pd.to_datetime(frame["report_date"], errors="raise").dt.date
    selected = frame.loc[
        dates.eq(report_date)
        & frame["type"].isin(_scope_types(scope))
        & frame["metric"].isin(MATURITY_BUCKETS)
    ].copy()
    selected["value"] = pd.to_numeric(selected["value"], errors="raise").fillna(0)
    selected["metric"] = pd.Categorical(
        selected["metric"],
        categories=MATURITY_BUCKETS,
        ordered=True,
    )
    return selected.sort_values(["metric", "type"]).reset_index(drop=True)


def maturity_matrix(
    tables: dict[str, pd.DataFrame],
    table_name: Literal["maturity_td", "maturity_loan", "maturity_bond"],
    report_date: date,
    scope: str,
) -> pd.DataFrame:
    """Return all maturity buckets x selected types, filling source NULLs with 0."""

    types = _scope_types(scope)
    rows = maturity_rows(tables, table_name, report_date, scope)
    matrix = (
        rows.pivot_table(
            index="metric",
            columns="type",
            values="value",
            aggfunc="sum",
            observed=False,
        )
        .reindex(index=MATURITY_BUCKETS, columns=types, fill_value=0)
        .fillna(0)
    )
    if table_name == "maturity_bond":
        matrix = matrix.drop(index="0-1M")
    matrix.index.name = "bucket"
    return matrix


def funding_period_value(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    metric: str,
    period: FundingPeriod,
) -> float | None:
    """Return a bank-wide funding balance for an available source period."""

    if "funding" not in tables:
        raise ValueError("Required tidy table is missing: funding")
    frame = tables["funding"]
    required = {"report_date", "type", "metric", "period", "value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            "Tidy table 'funding' is missing: " + ", ".join(sorted(missing))
        )
    dates = pd.to_datetime(frame["report_date"], errors="raise").dt.date
    selected = frame.loc[
        dates.eq(report_date)
        & frame["type"].isna()
        & frame["metric"].eq(metric)
        & frame["period"].eq(period),
        "value",
    ]
    if selected.empty:
        return None
    return float(pd.to_numeric(selected, errors="raise").fillna(0).sum())
