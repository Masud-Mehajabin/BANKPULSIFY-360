"""Scope-aware loan distribution views.

Every row is a share of the in-scope total loans (Conventional + Islamic for
"All", or the single banking type for a scoped view), mirroring the deposit
distribution so both pages read the same way.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from src.deposit_distribution import (
    TABLE_COLUMNS,
    TYPE_ORDER,
    Distribution,
    ReconciliationCheck,
    _amount,
    _on_date,
    _row,
    scope_types,
)
from src.loan_analysis import loan_total

VIEW_LOAN_NATURE = "Nature Wise Loans & Advances"
VIEW_LOAN_SEGMENT = "Business Segment Wise Loans & Advances"
VIEW_LOAN_DIVISION = "Division Wise Loans & Advances"
VIEW_LOAN_CLASS = "Loan Classification (Total Outstanding)"
VIEW_LOAN_MATURITY = "Maturity Buckets: Loans & Advances"


def _loan_row(
    label: str,
    kind: str,
    amounts: dict[str, float],
    denominator: float,
) -> dict[str, object]:
    row = _row(label, kind, amounts, dict.fromkeys(TYPE_ORDER, denominator))
    row["Consolidated %"] = (
        row["Consolidated Amount"] / denominator * 100 if denominator else 0.0
    )
    return row


def _build(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
    scope: str,
    *,
    top_level_only: bool,
    first: str | None = None,
) -> Distribution:
    types = scope_types(scope)
    frame = _on_date(tables[table_name], report_date)
    if top_level_only:
        frame = frame.loc[frame["parent"].isna()]
    frame = frame.loc[frame["type"].isin(types)]
    labels = list(dict.fromkeys(frame["metric"]))
    if not labels:
        raise ValueError(f"No {table_name} loans exist for {report_date}.")
    if first in labels:
        labels.remove(first)
        labels.insert(0, first)

    by_label = {
        label: {
            segment_type: _amount(frame, segment_type, label)
            if segment_type in types
            else 0.0
            for segment_type in TYPE_ORDER
        }
        for label in labels
    }
    totals = {
        segment_type: sum(by_label[label][segment_type] for label in labels)
        for segment_type in TYPE_ORDER
    }
    denominator = sum(totals.values())

    rows = [_loan_row(label, "item", by_label[label], denominator) for label in labels]
    rows.append(_loan_row("Total", "total", totals, denominator))
    checks = (
        ReconciliationCheck(
            "Distribution total equals Total Loans",
            loan_total(tables, report_date, scope),
            denominator,
        ),
    )
    return Distribution(pd.DataFrame(rows, columns=TABLE_COLUMNS), denominator, checks)


def build_loan_nature_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the Nature Wise Loans & Advances distribution for the scope."""

    return _build(tables, "loan_nature", report_date, scope, top_level_only=False)


def build_loan_segment_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the Business Segment Wise Loans & Advances distribution."""

    return _build(
        tables,
        "loan_segment",
        report_date,
        scope,
        top_level_only=True,
        first="Corporate",
    )


def build_loan_division_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the division distribution including the reported SME group."""

    return _build(tables, "loan_division", report_date, scope, top_level_only=False)


def build_loan_class_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the outstanding loan classification distribution."""

    return _build(tables, "loan_class", report_date, scope, top_level_only=False)


def build_loan_maturity_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the loan maturity bucket distribution."""

    return _build(tables, "maturity_loan", report_date, scope, top_level_only=False)
