"""Convert wide BI source rows into labelled tidy tables."""

from __future__ import annotations

from datetime import date
from typing import Any
import warnings

import pandas as pd

from config import AMOUNT_DIVISOR, RATIO_MODE, SCOPES, THRESHOLDS
from src.column_map import BANK_WIDE, COLUMN_MAP, COLUMN_NAMES

TABLE_NAME = "BI_MASTER_DATA"
DATE_COLUMN = "transaction_date"
TABLE_COLUMNS = COLUMN_NAMES
NON_FUNDED_SERVICES = (
    "Letter of credit",
    "Acceptance",
    "Bank guarantee",
    "Foreign export",
    "Local export",
)
NON_FUNDED_PERIODS = ("Last Day", "This Month", "This Year")
def _as_frame(data: pd.Series | pd.DataFrame) -> pd.DataFrame:
    if isinstance(data, pd.Series):
        frame = data.to_frame().T
    elif isinstance(data, pd.DataFrame):
        frame = data.copy()
    else:
        raise TypeError("Tidy conversion expects a pandas Series or DataFrame.")
    if DATE_COLUMN not in frame.columns:
        raise ValueError(f"Tidy conversion requires {DATE_COLUMN}.")
    frame[DATE_COLUMN] = pd.to_datetime(frame[DATE_COLUMN]).dt.normalize()
    return frame.reset_index(drop=True)


def _value(row: pd.Series, column: str) -> float:
    if column not in row.index:
        raise ValueError(f"Required source column is missing: {column}")
    value = pd.to_numeric(pd.Series([row[column]]), errors="raise").iloc[0]
    return float(value) if pd.notna(value) else 0.0


def _mapped_rows(
    frame: pd.DataFrame,
    block: str,
    *,
    divisor: float = 1,
    include_parent: bool = False,
    scope: str = "All",
) -> list[dict[str, Any]]:
    output: list[dict[str, Any]] = []
    type_mappings = COLUMN_MAP[block]
    for _, row in frame.iterrows():
        report_date = row[DATE_COLUMN]
        for segment_type, labels in type_mappings.items():
            if scope != "All" and segment_type != scope:
                continue
            for label, column in labels.items():
                if column is None:
                    continue
                if column not in row.index:
                    raise ValueError(
                        f"Required source column is missing for {block}: {column}"
                    )
                parent = "Corporate" if label.startswith("Unit ") else None
                output.append(
                    {
                        "report_date": report_date,
                        "type": (
                            None if segment_type == BANK_WIDE else segment_type
                        ),
                        "metric": label,
                        "value": _value(row, column) / divisor,
                        **({"parent": parent} if include_parent else {}),
                    }
                )
    return output


def _build_kpi_totals(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    result = pd.DataFrame(
        _mapped_rows(frame, "kpi_totals", divisor=AMOUNT_DIVISOR, scope=scope)
    )
    if scope == "All":
        for typed_metric, total_metric in (
            ("Deposits", "Total deposits"), ("Loans", "Total loans")
        ):
            totals = result.loc[result["metric"].eq(typed_metric)].groupby(
                "report_date"
            )["value"].sum()
            mask = result["metric"].eq(total_metric)
            result.loc[mask, "value"] = result.loc[mask, "report_date"].map(totals)
    return result


def _build_deposit_nature(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(
        _mapped_rows(frame, "deposit_nature", divisor=AMOUNT_DIVISOR, scope=scope)
    )


def _build_deposit_segment(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(
        _mapped_rows(
            frame,
            "deposit_segment",
            divisor=AMOUNT_DIVISOR,
            include_parent=True,
            scope=scope,
        )
    )


def _build_loan_nature(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(_mapped_rows(frame, "loan_nature", divisor=AMOUNT_DIVISOR, scope=scope))


def _build_loan_segment(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    rows = _mapped_rows(
        frame,
        "loan_segment",
        divisor=AMOUNT_DIVISOR,
        include_parent=True,
        scope=scope,
    )
    for _, row in frame.iterrows():
        for segment_type, suffix, total_column in (
            ("Conventional", "conv", "conventional_advanced"),
            ("Islamic", "isl", "isl_advanced"),
        ):
            if scope != "All" and segment_type != scope:
                continue
            corporate = sum(
                _value(row, f"loan_unit_{unit}_{suffix}")
                for unit in range(1, 8)
            )
            rows.append(
                {
                    "report_date": row[DATE_COLUMN],
                    "type": segment_type,
                    "metric": "Corporate",
                    "parent": None,
                    "value": corporate / AMOUNT_DIVISOR,
                }
            )
            noncorporate_columns = [
                column
                for column in COLUMN_MAP["loan_segment"][segment_type].values()
                if column is not None and not column.startswith("loan_unit_")
            ]
            total = _value(row, total_column)
            allocated = corporate + sum(
                _value(row, column) for column in noncorporate_columns
            )
            rows.append(
                {
                    "report_date": row[DATE_COLUMN],
                    "type": segment_type,
                    "metric": "Other",
                    "parent": None,
                    "value": (total - allocated) / AMOUNT_DIVISOR,
                }
            )
    return pd.DataFrame(rows)


def _build_loan_division(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(_mapped_rows(frame, "loan_division", divisor=AMOUNT_DIVISOR, scope=scope))


def _build_loan_class(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(_mapped_rows(frame, "loan_class", divisor=AMOUNT_DIVISOR, scope=scope))


def _build_maturity(
    frame: pd.DataFrame,
    block: str,
    scope: str,
) -> pd.DataFrame:
    return pd.DataFrame(_mapped_rows(frame, block, divisor=AMOUNT_DIVISOR, scope=scope))


def _build_ratios(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    divisor = 100 if RATIO_MODE == "percent" else 1
    rows: list[dict[str, Any]] = []
    warnings_found: set[str] = set()
    for _, row in frame.iterrows():
        for segment_type, labels in COLUMN_MAP["ratios"].items():
            if scope != "All" and segment_type != scope:
                continue
            for label, column in labels.items():
                value = _value(row, column)
                if 0 < abs(value) < THRESHOLDS["ratio_fraction_warning"]:
                    warnings_found.add(column)
                rows.append(
                    {
                        "report_date": row[DATE_COLUMN],
                        "type": segment_type,
                        "metric": label,
                        "value": value / divisor,
                    }
                )
    if warnings_found:
        warnings.warn(
            "Ratio source value(s) below 1.5 may already be fractions: "
            + ", ".join(sorted(warnings_found)),
            UserWarning,
            stacklevel=2,
        )
    return pd.DataFrame(rows)


def _funding_period(label: str) -> tuple[str, str]:
    metric, period = label.split(" | ", maxsplit=1)
    return metric, period


def _build_funding(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    rows = _mapped_rows(frame, "funding", divisor=AMOUNT_DIVISOR, scope=scope)
    for row in rows:
        row["metric"], row["period"] = _funding_period(row.pop("metric"))
    return pd.DataFrame(rows, columns=["report_date", "type", "metric", "value", "period"])


def _build_nonfunded(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    rows = _mapped_rows(frame, "nonfunded", divisor=AMOUNT_DIVISOR, scope=scope)
    tidy_rows: list[dict[str, Any]] = []
    totals: dict[tuple[date, str], float] = {}
    for row in rows:
        service, period = row.pop("metric").split(" | ", maxsplit=1)
        row["service"] = service
        row["period"] = period
        tidy_rows.append(row)
        key = (pd.Timestamp(row["report_date"]).date(), period)
        totals[key] = totals.get(key, 0) + row["value"]
    for report_date, period in totals:
        tidy_rows.append(
            {
                "report_date": pd.Timestamp(report_date),
                "type": None,
                "service": "Total",
                "period": period,
                "value": totals[(report_date, period)],
            }
        )
    return pd.DataFrame(tidy_rows, columns=["report_date", "type", "service", "period", "value"])


def _build_cards(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    return pd.DataFrame(
        _mapped_rows(frame, "cards", divisor=AMOUNT_DIVISOR, scope=scope),
        columns=["report_date", "type", "metric", "value"],
    )


def to_tidy_tables(
    data: pd.Series | pd.DataFrame,
    scope: str = "All",
) -> dict[str, pd.DataFrame]:
    """Convert one wide row or multiple rows into all requested tidy tables."""

    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    frame = _as_frame(data)
    return {
        "kpi_totals": _build_kpi_totals(frame, scope),
        "deposit_nature": _build_deposit_nature(frame, scope),
        "deposit_segment": _build_deposit_segment(frame, scope),
        "loan_nature": _build_loan_nature(frame, scope),
        "loan_segment": _build_loan_segment(frame, scope),
        "loan_division": _build_loan_division(frame, scope),
        "loan_class": _build_loan_class(frame, scope),
        "maturity_td": _build_maturity(frame, "maturity_td", scope),
        "maturity_loan": _build_maturity(frame, "maturity_loan", scope),
        "maturity_bond": _build_maturity(frame, "maturity_bond", scope),
        "ratios": _build_ratios(frame, scope),
        "funding": _build_funding(frame, scope),
        "nonfunded": _build_nonfunded(frame, scope),
        "cards": _build_cards(frame, scope),
    }


def print_tidy_tables(data: pd.Series | pd.DataFrame) -> None:
    """Print every tidy table for an interactive repository inspection."""

    for name, frame in to_tidy_tables(data).items():
        print(f"\n{name}")
        print(frame.to_string(index=False))
