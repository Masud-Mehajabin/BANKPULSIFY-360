"""Small lookups over tidy tables shared by the Investments, Non-funded, and Trends pages."""

from datetime import date

import pandas as pd

from config import SCOPES
from src.metrics import MetricDelta


def tidy_amount(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
    *,
    metric: str | None = None,
    segment_type: str | None = None,
    period: str | None = None,
    service: str | None = None,
) -> float | None:
    """Sum matching tidy rows for one date, or return None when no row exists.

    Rows with no segment type are treated as bank-wide when ``segment_type`` is None.
    """

    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = tables[table_name]
    selected = frame.loc[pd.to_datetime(frame["report_date"]).dt.date.eq(report_date)]
    if metric is not None:
        selected = selected.loc[selected["metric"].eq(metric)]
    if service is not None:
        selected = selected.loc[selected["service"].eq(service)]
    if period is not None:
        selected = selected.loc[selected["period"].eq(period)]
    if "type" in selected.columns:
        if segment_type is None:
            selected = selected.loc[selected["type"].isna()]
        else:
            selected = selected.loc[selected["type"].eq(segment_type)]
    if selected.empty:
        return None
    return float(pd.to_numeric(selected["value"], errors="raise").fillna(0).sum())


def scoped_total(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date,
    metric: str,
) -> float:
    """Return a deposit or loan total for the selected scope."""

    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    types = ("Conventional", "Islamic") if scope == "All" else (scope,)
    total = 0.0
    for segment_type in types:
        value = tidy_amount(
            tables,
            "kpi_totals",
            report_date,
            metric=metric,
            segment_type=segment_type,
        )
        total += value or 0.0
    return total


def amount_delta(current: float, previous: float | None) -> MetricDelta | None:
    """Format an absolute and percentage change against a previous amount."""

    if previous is None:
        return None
    absolute = current - previous
    percent = absolute / abs(previous) if previous else None
    formatted = f"{absolute:+,.2f} Crore"
    formatted += f" ({percent * 100:+,.2f}%)" if percent is not None else " (new)"
    return MetricDelta(absolute, percent, formatted)
