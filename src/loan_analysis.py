"""Scope-aware loan breakdowns for the Loans & Advances page."""

from datetime import date
from typing import Literal

import pandas as pd

from config import SCOPES, TOLERANCE

LOAN_TYPES = ("Conventional", "Islamic")
BREAKDOWN_TABLES = ("loan_nature", "loan_segment", "loan_division")
_RECONCILIATION_LABEL = "Unallocated / reconciliation"


def _scope_types(scope: str) -> tuple[str, ...]:
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    return LOAN_TYPES if scope == "All" else (scope,)


def _date_rows(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
) -> pd.DataFrame:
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
    selected = frame.loc[dates.eq(report_date)].copy()
    selected["value"] = pd.to_numeric(selected["value"], errors="raise").fillna(0)
    return selected


def loan_totals_by_type(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
) -> dict[str, float]:
    """Return loan totals for each type included in the requested scope."""

    _scope_types(scope)
    frame = _date_rows(tables, "kpi_totals", report_date)
    totals: dict[str, float] = {}
    for segment_type in _scope_types(scope):
        selected = frame.loc[
            frame["type"].eq(segment_type) & frame["metric"].eq("Loans"), "value"
        ]
        if selected.empty:
            raise ValueError(
                f"No {segment_type} loan total exists for {report_date}."
            )
        totals[segment_type] = float(selected.sum())
    return totals


def loan_total(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
) -> float:
    """Return the loan total for All, Conventional, or Islamic scope."""

    return sum(loan_totals_by_type(tables, report_date, scope).values())


def loan_breakdown(
    tables: dict[str, pd.DataFrame],
    table_name: Literal["loan_nature", "loan_segment", "loan_division"],
    report_date: date,
    scope: str,
    *,
    top_level_only: bool = False,
) -> pd.DataFrame:
    """Return a selected-date loan breakdown, balanced to each type's total."""

    if table_name not in BREAKDOWN_TABLES:
        raise ValueError(f"Unsupported loan breakdown table: {table_name!r}")
    frame = _date_rows(tables, table_name, report_date)
    if "parent" in frame and top_level_only:
        frame = frame.loc[frame["parent"].isna()]
    elif top_level_only:
        raise ValueError(f"Tidy table {table_name!r} has no parent column.")
    frame = frame.loc[frame["type"].isin(_scope_types(scope))].copy()
    output = []
    totals = loan_totals_by_type(tables, report_date, scope)
    for segment_type, total in totals.items():
        typed = frame.loc[frame["type"].eq(segment_type)].copy()
        allocated = float(typed["value"].sum())
        difference = total - allocated
        if abs(difference) > TOLERANCE:
            output.append(
                {
                    "report_date": pd.Timestamp(report_date),
                    "type": segment_type,
                    "metric": _RECONCILIATION_LABEL,
                    "parent": None,
                    "value": difference,
                }
            )
    if output:
        frame = pd.concat([frame, pd.DataFrame(output)], ignore_index=True)
    if "parent" not in frame:
        frame["parent"] = None
    return frame.reset_index(drop=True)


def loan_treemap_rows(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
) -> pd.DataFrame:
    """Build a balanced type → segment → Corporate unit hierarchy."""

    totals = loan_totals_by_type(tables, report_date, scope)
    segments = loan_breakdown(
        tables,
        "loan_segment",
        report_date,
        scope,
        top_level_only=True,
    )
    all_units = _date_rows(tables, "loan_segment", report_date)
    if "parent" not in all_units:
        raise ValueError("Tidy loan_segment table has no parent column.")
    units = all_units.loc[
        all_units["type"].isin(_scope_types(scope))
        & all_units["parent"].eq("Corporate")
    ]
    scope_total = sum(totals.values())
    root_id = "scope:All" if scope == "All" else f"type:{scope}"
    nodes: list[dict[str, object]] = []
    if scope == "All":
        nodes.append(
            {
                "id": root_id,
                "parent_id": "",
                "label": "All loans",
                "type": None,
                "amount": scope_total,
            }
        )
    for segment_type, total in totals.items():
        type_id = f"type:{segment_type}"
        nodes.append(
            {
                "id": type_id,
                "parent_id": root_id if scope == "All" else "",
                "label": segment_type,
                "type": segment_type,
                "amount": total,
            }
        )
        typed_segments = segments.loc[segments["type"].eq(segment_type)]
        for segment in typed_segments.itertuples(index=False):
            segment_id = f"{type_id}|{segment.metric}"
            nodes.append(
                {
                    "id": segment_id,
                    "parent_id": type_id,
                    "label": str(segment.metric),
                    "type": segment_type,
                    "amount": float(segment.value),
                }
            )
            if segment.metric == "Corporate":
                typed_units = units.loc[units["type"].eq(segment_type)]
                for unit in typed_units.itertuples(index=False):
                    nodes.append(
                        {
                            "id": f"{segment_id}|{unit.metric}",
                            "parent_id": segment_id,
                            "label": str(unit.metric),
                            "type": segment_type,
                            "amount": float(unit.value),
                        }
                    )
    result = pd.DataFrame(nodes)
    result["share"] = (
        result["amount"].astype(float).div(scope_total).mul(100)
        if scope_total
        else 0.0
    )
    return result


def loan_segment_movement(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    compare_date: date,
    scope: str,
    measure: Literal["Amount", "% of scope total"],
) -> pd.DataFrame:
    """Compare top-level segment balances or their shares between two dates."""

    current = loan_breakdown(
        tables, "loan_segment", report_date, scope, top_level_only=True
    )
    previous = loan_breakdown(
        tables, "loan_segment", compare_date, scope, top_level_only=True
    )
    current_totals = loan_totals_by_type(tables, report_date, scope)
    previous_totals = loan_totals_by_type(tables, compare_date, scope)
    changes = []
    for segment_type in _scope_types(scope):
        current_type = current.loc[current["type"].eq(segment_type)].set_index(
            "metric"
        )["value"]
        previous_type = previous.loc[previous["type"].eq(segment_type)].set_index(
            "metric"
        )["value"]
        for metric in sorted(set(current_type.index) | set(previous_type.index)):
            current_value = float(current_type.get(metric, 0))
            previous_value = float(previous_type.get(metric, 0))
            if measure == "% of scope total":
                current_total = sum(current_totals.values())
                previous_total = sum(previous_totals.values())
                current_value = (
                    current_value / current_total * 100 if current_total else 0
                )
                previous_value = (
                    previous_value / previous_total * 100 if previous_total else 0
                )
            changes.append(
                {
                    "type": segment_type,
                    "metric": metric,
                    "change": current_value - previous_value,
                }
            )
    return pd.DataFrame(changes)
