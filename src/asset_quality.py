"""Scope-aware asset quality calculations from tidy loan tables."""

from datetime import date
from typing import Literal

import pandas as pd

from config import SCOPES

QUALITY_TYPES = ("Conventional", "Islamic")
CLASS_ORDER = ("Standard", "Special mention", "Substandard", "Doubtful", "Bad/loss")
NPL_CLASSES = ("Substandard", "Doubtful", "Bad/loss")
SMA_LABEL = "Special mention"
_SCOPE_TYPES = {
    "All": QUALITY_TYPES,
    "Conventional": ("Conventional",),
    "Islamic": ("Islamic",),
}


def _validate_scope(scope: str) -> tuple[str, ...]:
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    return _SCOPE_TYPES[scope]


def _date_rows(
    tables: dict[str, pd.DataFrame],
    table_name: Literal["loan_class", "kpi_totals"],
    report_date: date,
) -> pd.DataFrame:
    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = tables[table_name]
    required = {"report_date", "type", "value"}
    required.add("metric")
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"Tidy table {table_name!r} is missing: " + ", ".join(sorted(missing))
        )
    dates = pd.to_datetime(frame["report_date"], errors="raise").dt.date
    selected = frame.loc[dates.eq(report_date)].copy()
    selected["value"] = pd.to_numeric(selected["value"], errors="raise").fillna(0)
    return selected


def quality_class_rows(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
) -> pd.DataFrame:
    """Return loan-classification amounts for the selected date and scope."""

    types = _validate_scope(scope)
    rows = _date_rows(tables, "loan_class", report_date)
    rows = rows.loc[rows["type"].isin(types)].copy()
    rows["metric"] = pd.Categorical(
        rows["metric"],
        categories=CLASS_ORDER,
        ordered=True,
    )
    return rows.sort_values(["type", "metric"]).reset_index(drop=True)


def _loan_total_by_type(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    segment_type: str,
) -> float:
    totals = _date_rows(tables, "kpi_totals", report_date)
    values = totals.loc[
        totals["type"].eq(segment_type) & totals["metric"].eq("Loans"), "value"
    ]
    if values.empty:
        raise ValueError(f"No {segment_type} loan total exists for {report_date}.")
    return float(values.sum())


def npl_trend(
    tables: dict[str, pd.DataFrame],
    available_dates: list[date],
    scope: str,
) -> pd.DataFrame:
    """Compute NPL ratios over the supplied existing transaction dates only."""

    types = _validate_scope(scope)
    class_frame = tables.get("loan_class")
    if class_frame is None:
        raise ValueError("Required tidy table is missing: loan_class")
    class_dates = pd.to_datetime(class_frame["report_date"], errors="raise").dt.date
    rows = []
    for report_date in sorted(set(available_dates)):
        selected = class_frame.loc[
            class_dates.eq(report_date)
            & class_frame["type"].isin(types)
            & class_frame["metric"].isin(NPL_CLASSES)
        ]
        if selected.empty:
            continue
        npl_amount = float(
            pd.to_numeric(selected["value"], errors="raise").fillna(0).sum()
        )
        total_loans = sum(
            _loan_total_by_type(tables, report_date, segment_type)
            for segment_type in types
        )
        rows.append(
            {
                "report_date": pd.Timestamp(report_date),
                "npl_ratio": npl_amount / total_loans if total_loans else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=["report_date", "npl_ratio"])


def classification_movement(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    compare_date: date,
    scope: str,
) -> pd.DataFrame:
    """Return SMA and aggregate NPL balance changes between two snapshots."""

    current = quality_class_rows(tables, report_date, scope)
    previous = quality_class_rows(tables, compare_date, scope)
    changes = []
    for label, metrics in (
        ("SMA", (SMA_LABEL,)),
        ("NPL (SS + DF + BL)", NPL_CLASSES),
    ):
        current_amount = float(
            current.loc[current["metric"].isin(metrics), "value"].sum()
        )
        previous_amount = float(
            previous.loc[previous["metric"].isin(metrics), "value"].sum()
        )
        changes.append(
            {
                "metric": label,
                "current": current_amount,
                "previous": previous_amount,
                "change": current_amount - previous_amount,
            }
        )
    return pd.DataFrame(changes)
