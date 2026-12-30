"""Reconciliation, freshness, and source data-quality checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

import pandas as pd

from config import RATIO_MODE, SCOPES, TOLERANCE, THRESHOLDS
from src.column_map import COLUMN_MAP
from src.tables import DATE_COLUMN, to_tidy_tables

CheckStatus = Literal["OK", "WARN", "FAIL", "INFO"]

_SEGMENT_TOTALS = {
    "Conventional": ("conventional_deposit", "conventional_advanced", "conv"),
    "Islamic": ("isl_deposit", "isl_advanced", "isl"),
}
_DEPOSIT_BLOCKS = ("deposit_nature", "deposit_segment")
_LOAN_BLOCKS = (
    "loan_nature",
    "loan_segment",
    "loan_division",
    "loan_class",
    "maturity_loan",
)
_NONFUNDED_COLUMNS = {
    "Last Day": (
        "lc_last_date",
        "acceptance_last_date",
        "bg_last_date",
        "export_foreign_last_date",
        "export_local_last_date",
    ),
    "This Month": (
        "lc_this_month",
        "acceptance_this_month",
        "bg_this_month",
        "export_foreign_this_month",
        "export_local_this_month",
    ),
    "This Year": (
        "lc_ytd",
        "acceptance_ytd",
        "bg_ytd",
        "export_foreign_ytd",
        "export_local_ytd",
    ),
}


@dataclass(frozen=True)
class ValidationCheck:
    """One measurable check and its observed reconciliation result."""

    name: str
    expected: object
    actual: object
    diff: object
    status: CheckStatus
    details: str = ""


@dataclass(frozen=True)
class ValidationReport:
    """Selected-date checks and source null counts."""

    row_count: int
    null_counts: dict[str, int]
    checks: tuple[ValidationCheck, ...]
    selected_date: date

    @property
    def null_columns(self) -> tuple[str, ...]:
        """Return source column names containing NULL values."""

        return tuple(
            name for name, count in self.null_counts.items() if count > 0
        )

    @property
    def status(self) -> CheckStatus:
        """Aggregate check status using FAIL, WARN, INFO, then OK priority."""

        if any(check.status == "FAIL" for check in self.checks):
            return "FAIL"
        if any(check.status == "WARN" for check in self.checks):
            return "WARN"
        if any(check.status == "INFO" for check in self.checks):
            return "INFO"
        return "OK"


def _row_frame(data: pd.Series | pd.DataFrame) -> pd.DataFrame:
    if isinstance(data, pd.Series):
        frame = data.to_frame().T
    else:
        frame = data.copy()
    if DATE_COLUMN not in frame.columns:
        raise ValueError(f"Required column is missing: {DATE_COLUMN}")
    frame[DATE_COLUMN] = pd.to_datetime(frame[DATE_COLUMN]).dt.normalize()
    if frame[DATE_COLUMN].isna().any():
        raise ValueError(f"{DATE_COLUMN} contains null values.")
    return frame


def _number(row: pd.Series, column: str) -> float:
    if column not in row.index:
        raise ValueError(f"Required validation column is missing: {column}")
    value = pd.to_numeric(pd.Series([row[column]]), errors="raise").iloc[0]
    return 0.0 if pd.isna(value) else float(value)


def _check(
    name: str,
    expected: float,
    actual: float,
    *,
    tolerance: float,
    status_on_mismatch: CheckStatus = "FAIL",
    details: str = "",
) -> ValidationCheck:
    difference = actual - expected
    status: CheckStatus = (
        "OK"
        if abs(difference) <= tolerance
        else status_on_mismatch
    )
    return ValidationCheck(
        name=name,
        expected=expected,
        actual=actual,
        diff=difference,
        status=status,
        details=details,
    )


def _tidy_value(
    tables: dict[str, pd.DataFrame],
    block: str,
    segment_type: str,
    metric: str,
) -> float:
    frame = tables[block]
    match = frame.loc[
        (frame["type"] == segment_type) & (frame["metric"] == metric),
        "value",
    ]
    return float(match.sum())


def _table_amount_sum(
    tables: dict[str, pd.DataFrame],
    block: str,
    segment_type: str,
) -> float:
    frame = tables[block]
    selected = frame.loc[frame["type"] == segment_type]
    if "parent" in selected:
        selected = selected.loc[selected["parent"].isna()]
    if block == "deposit_nature":
        selected = selected.loc[selected["metric"] != "CASA"]
    if block == "loan_division":
        selected = selected.loc[selected["metric"] != "SME and Agri Banking"]
    return float(selected["value"].sum())


def _add_type_table_checks(
    checks: list[ValidationCheck],
    tables: dict[str, pd.DataFrame],
    block: str,
    segment_type: str,
    row: pd.Series,
    *,
    tolerance: float,
) -> None:
    deposit_column, loan_column, _ = _SEGMENT_TOTALS[segment_type]
    total_column = deposit_column if block.startswith("deposit_") else loan_column
    expected = _number(row, total_column)
    actual = _table_amount_sum(tables, block, segment_type)
    checks.append(
        _check(
            f"{segment_type} {block.replace('_', ' ')} reconciles to total",
            expected,
            actual,
            tolerance=tolerance,
        )
    )


def _ratio_as_fraction(value: float) -> float:
    return value / 100 if RATIO_MODE == "percent" else value


def _append_reconciliation_checks(
    checks: list[ValidationCheck],
    row: pd.Series,
    tables: dict[str, pd.DataFrame],
    *,
    tolerance: float,
    scope: str,
) -> None:
    if scope == "All":
        total_deposit = _number(row, "total_deposit")
        deposit_components = _number(row, "conventional_deposit") + _number(
            row, "isl_deposit"
        )
        checks.append(
            _check(
                "Total deposits equal Conventional + Islamic",
                deposit_components,
                total_deposit,
                tolerance=tolerance,
            )
        )

        total_advanced = _number(row, "total_advanced")
        loan_components = _number(row, "conventional_advanced") + _number(
            row, "isl_advanced"
        )
        checks.append(
            _check(
                "Total loans equal Conventional + Islamic",
                loan_components,
                total_advanced,
                tolerance=tolerance,
            )
        )
    for segment_type, (deposit_column, loan_column, suffix) in _SEGMENT_TOTALS.items():
        if scope != "All" and segment_type != scope:
            continue
        expected_deposits = _number(row, deposit_column)
        expected_loans = _number(row, loan_column)
        for block in _DEPOSIT_BLOCKS:
            _add_type_table_checks(
                checks,
                tables,
                block,
                segment_type,
                row,
                tolerance=tolerance,
            )

        casa = _number(row, f"{suffix}_casa")
        casa_components = sum(
            _number(row, f"total_{account}_{suffix}")
            for account in ("current", "savings", "snd")
        )
        checks.append(
            _check(
                f"{segment_type} CASA equals Current + Savings + SND",
                casa_components,
                casa,
                tolerance=tolerance,
            )
        )

        deposit_units = sum(
            _number(row, f"deposit_unit_{unit}_{suffix}")
            for unit in range(1, 8)
        )
        corporate_deposit = _number(row, f"corporate_deposit_segment_{suffix}")
        checks.append(
            _check(
                f"{segment_type} corporate deposits equal Units 1-7",
                deposit_units,
                corporate_deposit,
                tolerance=tolerance,
            )
        )

        loan_units = sum(
            _number(row, f"loan_unit_{unit}_{suffix}")
            for unit in range(1, 8)
        )
        checks.append(
            _check(
                f"{segment_type} corporate loans equal Units 1-7",
                loan_units,
                _tidy_value(tables, "loan_segment", segment_type, "Corporate"),
                tolerance=tolerance,
            )
        )

        for block in _LOAN_BLOCKS:
            _add_type_table_checks(
                checks,
                tables,
                block,
                segment_type,
                row,
                tolerance=tolerance,
            )

        td_expected = _number(row, f"{suffix}_fdr") + _number(
            row, f"{suffix}_scheme"
        )
        td_actual = _table_amount_sum(tables, "maturity_td", segment_type)
        checks.append(
            _check(
                f"{segment_type} time-deposit buckets reconcile to FDR + Scheme",
                td_expected,
                td_actual,
                tolerance=tolerance,
                details="The time-deposit maturity columns represent FDR + Scheme.",
            )
        )

        ratio_values = {
            metric: _number(row, column)
            for metric, column in COLUMN_MAP["ratios"][segment_type].items()
        }
        fraction_like = {
            metric: value
            for metric, value in ratio_values.items()
            if 0 < abs(value) < THRESHOLDS["ratio_fraction_warning"]
        }
        checks.append(
            ValidationCheck(
                name=f"{segment_type} ratios are stored as percentages",
                expected=(
                    f"Absolute source value >= "
                    f"{THRESHOLDS['ratio_fraction_warning']} or zero"
                ),
                actual=ratio_values,
                diff=None,
                status="WARN" if fraction_like else "OK",
                details=(
                    "These source ratios may already be fractions: "
                    + ", ".join(
                        f"{key}={value:g}" for key, value in fraction_like.items()
                    )
                    if fraction_like
                    else ""
                ),
            )
        )

        stored_adr = ratio_values["ADR"]
        computed_adr = (
            expected_loans / expected_deposits if expected_deposits else 0.0
        )
        checks.append(
            _check(
                f"{segment_type} stored ADR matches loans / deposits",
                computed_adr,
                _ratio_as_fraction(stored_adr),
                tolerance=max(tolerance / 100, 0.0005),
                status_on_mismatch="WARN",
                details="ADR is recomputed from scope loans and deposits.",
            )
        )

        implausible = [
            f"{metric}={value:g}"
            for metric, value in ratio_values.items()
            if not 0 <= _ratio_as_fraction(value) <= THRESHOLDS["ratio_plausible_max"]
        ]
        checks.append(
            ValidationCheck(
                name=f"{segment_type} ratio values are plausible",
                expected=f"0 to {THRESHOLDS['ratio_plausible_max']}",
                actual={
                    name: _ratio_as_fraction(value)
                    for name, value in ratio_values.items()
                },
                diff=None,
                status="WARN" if implausible else "OK",
                details=", ".join(implausible),
            )
        )

        cod = _ratio_as_fraction(ratio_values["COD"])
        yof = _ratio_as_fraction(ratio_values["YOF"])
        checks.append(
            _check(
                f"{segment_type} COD does not exceed YOF",
                cod,
                yof,
                tolerance=0,
                status_on_mismatch="WARN",
                details="A negative yield spread is flagged as a warning.",
            )
        )


def _append_nonfunded_checks(
    checks: list[ValidationCheck],
    row: pd.Series,
    tables: dict[str, pd.DataFrame],
    selected_date: date,
    *,
    tolerance: float,
) -> None:
    nonfunded = tables["nonfunded"]
    for period, columns in _NONFUNDED_COLUMNS.items():
        expected = sum(_number(row, column) for column in columns)
        total_rows = nonfunded.loc[
            (nonfunded["report_date"].dt.date == selected_date)
            & (nonfunded["period"] == period)
            & (nonfunded["service"] == "Total"),
            "value",
        ]
        actual = float(total_rows.sum())
        checks.append(
            _check(
                f"Non-funded {period} total recomputed from five services",
                expected,
                actual,
                tolerance=tolerance,
            )
        )


def _append_source_quality_checks(
    checks: list[ValidationCheck],
    row: pd.Series,
    history: pd.DataFrame,
    available_dates: list[date] | None,
    *,
    as_of: date,
    window_end: date,
) -> None:
    null_columns = tuple(
        str(column) for column, value in row.items() if pd.isna(value)
    )
    checks.append(
        ValidationCheck(
            name="Source NULL columns",
            expected=0,
            actual=len(null_columns),
            diff=len(null_columns),
            status="WARN" if null_columns else "OK",
            details=", ".join(null_columns),
        )
    )

    numeric = row.drop(labels=[DATE_COLUMN], errors="ignore")
    numeric = pd.to_numeric(numeric, errors="coerce")
    negative_columns = tuple(
        str(column)
        for column, value in numeric.items()
        if pd.notna(value) and value < 0
    )
    checks.append(
        ValidationCheck(
            name="Negative source values",
            expected=0,
            actual=len(negative_columns),
            diff=len(negative_columns),
            status="WARN" if negative_columns else "OK",
            details=", ".join(negative_columns),
        )
    )

    if available_dates is None:
        available_dates = [
            pd.Timestamp(value).date() for value in history[DATE_COLUMN]
        ]
    available = set(available_dates)
    window_start = window_end - timedelta(days=29)
    expected_business_dates = [
        window_start + timedelta(days=offset)
        for offset in range(30)
        if (window_start + timedelta(days=offset)).weekday() not in (4, 5)
    ]
    missing_dates = [
        value
        for value in expected_business_dates
        if value not in available and value <= window_end
    ]
    checks.append(
        ValidationCheck(
            name="Missing dates in last 30 calendar days",
            expected="Available reporting dates",
            actual=tuple(value.isoformat() for value in missing_dates),
            diff=len(missing_dates),
            status="INFO" if missing_dates else "OK",
            details="Weekends and public holidays are expected; review listed gaps.",
        )
    )

    latest = max(available_dates) if available_dates else row[DATE_COLUMN].date()
    business_days_since_latest = sum(
        1
        for offset in range(1, max((as_of - latest).days, 0) + 1)
        if (latest + timedelta(days=offset)).weekday() not in (4, 5)
    )
    checks.append(
        ValidationCheck(
            name="Latest reporting date freshness",
            expected="No more than one business day old",
            actual=latest.isoformat(),
            diff=business_days_since_latest,
            status="WARN" if business_days_since_latest > 1 else "OK",
            details=f"{business_days_since_latest} business day(s) since latest row.",
        )
    )


def validate_data(
    data: pd.Series | pd.DataFrame,
    selected_date: date | None = None,
    *,
    history: pd.DataFrame | None = None,
    available_dates: list[date] | None = None,
    as_of: date | None = None,
    tolerance: float = TOLERANCE,
    scope: str = "All",
) -> ValidationReport:
    """Run all bank-wide validation checks for a selected transaction date.

    ``data`` may be the selected wide row or a historical frame. Provide
    ``history`` and ``available_dates`` when the selected row is supplied alone
    to enable the last-30-day gap and freshness checks.
    """

    if tolerance < 0:
        raise ValueError("Validation tolerance cannot be negative.")
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope!r}")
    frame = _row_frame(data)
    if selected_date is None:
        selected_date = frame[DATE_COLUMN].max().date()
    selected_mask = frame[DATE_COLUMN].dt.date == selected_date
    if selected_mask.any():
        row = frame.loc[selected_mask].iloc[-1].copy()
    else:
        raise ValueError(f"No data row found for {selected_date.isoformat()}.")
    assert selected_date is not None

    history_frame = _row_frame(history) if history is not None else frame
    null_counts = {str(column): int(count) for column, count in row.isna().astype(int).items()}
    tables = to_tidy_tables(row, scope)
    checks: list[ValidationCheck] = []
    _append_reconciliation_checks(
        checks,
        row,
        tables,
        tolerance=tolerance,
        scope=scope,
    )
    if scope == "All":
        _append_nonfunded_checks(
            checks,
            row,
            tables,
            selected_date,
            tolerance=tolerance,
        )
    _append_source_quality_checks(
        checks,
        row,
        history_frame,
        available_dates,
        as_of=as_of or date.today(),
        window_end=selected_date,
    )

    return ValidationReport(
        row_count=len(frame),
        null_counts=null_counts,
        checks=tuple(checks),
        selected_date=selected_date,
    )
