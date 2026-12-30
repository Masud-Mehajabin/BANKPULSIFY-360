"""Excel-style Nature-wise and Business Segment-wise deposit distribution.

Percentage method (taken from the Excel reference):
* Current, Savings and SND are a share of their own banking type's Total CASA.
* Corporate units are a share of their own banking type's Corporate deposits.
* Every other row (Total CASA, FDR, Scheme, Positive Balance, Other, segments
  and Total) is a share of the in-scope total deposit, i.e. Conventional +
  Islamic for "All", or the single banking type for a scoped view.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from config import TOLERANCE
from src.maturity import MATURITY_BUCKETS

TYPE_ORDER = ("Conventional", "Islamic")
VIEW_NATURE = "Nature-wise Deposit Distribution"
VIEW_SEGMENT = "Business Segment-wise Deposit Distribution"
VIEW_MATURITY = "Maturity Buckets: Time Deposit"
CASA_PARTS = ("Current", "Savings", "SND")
CORPORATE_UNITS = (
    ("Unit 1", "Unit 1"),
    ("Unit 2", "Unit 2"),
    ("Unit 3", "Unit 3"),
    ("Unit 4", "Unit 4"),
    ("Unit 5", "Unit 5 (PPP)"),
    ("Unit 6", "Unit 6"),
    ("Unit 7", "Unit 7 (Cash Management)"),
)
NATURE_LABELS = {
    "CASA": "Total CASA",
    "Positive Balance": "Positive Balance (Loans & Credit Card)",
    "Other": "Other Deposit",
}
TABLE_COLUMNS = (
    "Particulars",
    "Kind",
    "Conventional Amount",
    "Conventional %",
    "Islamic Amount",
    "Islamic %",
    "Consolidated Amount",
    "Consolidated %",
)


@dataclass(frozen=True)
class ReconciliationCheck:
    """One comparison between a computed figure and its source total."""

    name: str
    expected: float
    actual: float

    @property
    def difference(self) -> float:
        return self.actual - self.expected

    @property
    def ok(self) -> bool:
        return abs(self.difference) <= TOLERANCE


@dataclass(frozen=True)
class Distribution:
    """Table rows, the percentage denominator and reconciliation results."""

    table: pd.DataFrame
    total: float
    checks: tuple[ReconciliationCheck, ...]

    @property
    def reconciled(self) -> bool:
        return all(check.ok for check in self.checks)


def scope_types(scope: str) -> tuple[str, ...]:
    if scope == "All":
        return TYPE_ORDER
    if scope in TYPE_ORDER:
        return (scope,)
    raise ValueError(f"Unsupported scope: {scope}")


def _on_date(frame: pd.DataFrame, report_date: date) -> pd.DataFrame:
    dates = pd.to_datetime(frame["report_date"], errors="raise").dt.date
    return frame.loc[dates.eq(report_date)]


def _amount(frame: pd.DataFrame, segment_type: str, metric: str) -> float:
    values = frame.loc[
        frame["type"].eq(segment_type) & frame["metric"].eq(metric), "value"
    ]
    if values.empty:
        raise ValueError(f"No {segment_type} {metric!r} value was found.")
    return float(pd.to_numeric(values, errors="raise").fillna(0).sum())


def _percent(part: float, base: float) -> float:
    return part / base * 100 if base else 0.0


def scope_deposit_total(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> float:
    """Return the existing Total Deposit figure for the scope."""

    frame = _on_date(tables["kpi_totals"], report_date)
    values = frame.loc[
        frame["type"].isin(scope_types(scope)) & frame["metric"].eq("Deposits"), "value"
    ]
    if values.empty:
        raise ValueError(f"No {scope} deposit total exists for {report_date}.")
    return float(pd.to_numeric(values, errors="raise").fillna(0).sum())


def _row(
    label: str,
    kind: str,
    amounts: dict[str, float],
    bases: dict[str, float],
) -> dict[str, object]:
    consolidated = sum(amounts.values())
    return {
        "Particulars": label,
        "Kind": kind,
        "Conventional Amount": amounts["Conventional"],
        "Conventional %": _percent(amounts["Conventional"], bases["Conventional"]),
        "Islamic Amount": amounts["Islamic"],
        "Islamic %": _percent(amounts["Islamic"], bases["Islamic"]),
        "Consolidated Amount": consolidated,
        "Consolidated %": _percent(consolidated, sum(bases.values())),
    }


def build_nature_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the Nature-wise Deposit Distribution for the selected scope."""

    types = scope_types(scope)
    frame = _on_date(tables["deposit_nature"], report_date)

    def amounts(metric: str) -> dict[str, float]:
        return {
            segment_type: _amount(frame, segment_type, metric)
            if segment_type in types
            else 0.0
            for segment_type in TYPE_ORDER
        }

    parts = {metric: amounts(metric) for metric in CASA_PARTS}
    source_casa = amounts("CASA")
    casa = {
        segment_type: sum(parts[metric][segment_type] for metric in CASA_PARTS)
        for segment_type in TYPE_ORDER
    }
    others = {
        metric: amounts(metric)
        for metric in ("FDR", "Scheme", "Positive Balance", "Other")
    }
    totals = {
        segment_type: casa[segment_type]
        + sum(others[metric][segment_type] for metric in others)
        for segment_type in TYPE_ORDER
    }
    denominator = sum(totals.values())
    whole = {segment_type: denominator for segment_type in TYPE_ORDER}

    rows = [_row(metric, "part", parts[metric], casa) for metric in CASA_PARTS]
    rows.append(_row(NATURE_LABELS["CASA"], "subtotal", casa, whole))
    rows.extend(
        _row(NATURE_LABELS.get(metric, metric), "item", others[metric], whole)
        for metric in others
    )
    rows.append(_row("Total", "total", totals, whole))
    for row in rows:
        if row["Kind"] != "part":
            row["Consolidated %"] = _percent(row["Consolidated Amount"], denominator)

    checks = tuple(
        [
            ReconciliationCheck(
                f"{segment_type} Current + Savings + SND equals CASA",
                source_casa[segment_type],
                casa[segment_type],
            )
            for segment_type in types
        ]
        + [
            ReconciliationCheck(
                "Nature-wise total equals Total Deposit",
                scope_deposit_total(tables, report_date, scope),
                denominator,
            )
        ]
    )
    return Distribution(pd.DataFrame(rows, columns=TABLE_COLUMNS), denominator, checks)


def build_segment_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the Business Segment-wise Deposit Distribution for the scope."""

    types = scope_types(scope)
    source = _on_date(tables["deposit_segment"], report_date)
    source = source.loc[source["type"].isin(types)]
    frame = source.loc[source["parent"].isna()]
    labels = list(dict.fromkeys(frame["metric"]))
    if not labels:
        raise ValueError(f"No business segment deposits exist for {report_date}.")
    if "Corporate" not in labels:
        raise ValueError(f"No Corporate deposit segment exists for {report_date}.")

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
    whole = {segment_type: denominator for segment_type in TYPE_ORDER}

    units = source.loc[source["parent"].eq("Corporate")]
    unit_amounts = {
        label: {
            segment_type: _amount(units, segment_type, metric)
            if segment_type in types
            else 0.0
            for segment_type in TYPE_ORDER
        }
        for metric, label in CORPORATE_UNITS
    }
    rows = []
    for label in labels:
        rows.append(
            _row(label, "subtotal" if label == "Corporate" else "item", by_label[label], whole)
        )
        if label == "Corporate":
            rows.extend(
                _row(unit_label, "unit", amounts, by_label["Corporate"])
                for unit_label, amounts in unit_amounts.items()
            )
    rows.append(_row("Total", "total", totals, whole))
    for row in rows:
        if row["Kind"] != "unit":
            row["Consolidated %"] = _percent(row["Consolidated Amount"], denominator)
    checks = (
        ReconciliationCheck(
            "Segment total equals Total Deposit",
            scope_deposit_total(tables, report_date, scope),
            denominator,
        ),
        *(
            ReconciliationCheck(
                f"{segment_type} Corporate equals Units 1-7",
                by_label["Corporate"][segment_type],
                sum(amounts[segment_type] for amounts in unit_amounts.values()),
            )
            for segment_type in types
        ),
    )
    return Distribution(pd.DataFrame(rows, columns=TABLE_COLUMNS), denominator, checks)


def build_maturity_distribution(
    tables: dict[str, pd.DataFrame], report_date: date, scope: str
) -> Distribution:
    """Build the time-deposit maturity distribution for the selected scope."""

    types = scope_types(scope)
    frame = _on_date(tables["maturity_td"], report_date)
    by_label = {
        label: {
            segment_type: _amount(frame, segment_type, label)
            if segment_type in types else 0.0
            for segment_type in TYPE_ORDER
        }
        for label in MATURITY_BUCKETS
    }
    totals = {
        segment_type: sum(by_label[label][segment_type] for label in MATURITY_BUCKETS)
        for segment_type in TYPE_ORDER
    }
    denominator = sum(totals.values())
    whole = dict.fromkeys(TYPE_ORDER, denominator)

    def row(label: str, kind: str, amounts: dict[str, float]) -> dict[str, object]:
        result = _row(label, kind, amounts, whole)
        result["Consolidated %"] = _percent(sum(amounts.values()), denominator)
        return result

    rows = [row(label, "item", by_label[label]) for label in MATURITY_BUCKETS]
    rows.append(row("Total", "total", totals))
    nature = _on_date(tables["deposit_nature"], report_date)
    reference = sum(
        _amount(nature, segment_type, metric)
        for segment_type in types
        for metric in ("FDR", "Scheme")
    )
    checks = (
        ReconciliationCheck("Maturity total equals FDR + Scheme", reference, denominator),
    )
    return Distribution(pd.DataFrame(rows, columns=TABLE_COLUMNS), denominator, checks)
