"""Scope-aware, date-specific executive metrics built from tidy BI tables."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

import pandas as pd

from config import SCOPES, THRESHOLDS
from src.scope import scope_total

MetricStatus = Literal["good", "watch", "risk"]
_CLASSIFIED_METRICS = ("Substandard", "Doubtful", "Bad/loss")
_MATURITY_WITHIN_YEAR = ("0-1M", "2-3M", "4-6M", "7-12M")
_SCOPE_SUFFIX = {"Conventional": "conv", "Islamic": "isl"}
_TOTAL_METRICS = {
    "All": ("Bank-wide", "Total deposits", "Total loans"),
    "Conventional": ("Conventional", "Deposits", "Loans"),
    "Islamic": ("Islamic", "Deposits", "Loans"),
}
_METRIC_FORMATS: dict[str, Literal["percent", "amount", "hhi"]] = {
    "ad_ratio": "percent",
    "casa_ratio": "percent",
    "npl_ratio": "percent",
    "sma_ratio": "percent",
    "classified_amount": "amount",
    "cost_of_deposit": "percent",
    "yield_on_finance": "percent",
    "yield_on_investment": "percent",
    "net_spread": "percent",
    "islamic_share": "percent",
    "td_share": "percent",
    "fdr_share": "percent",
    "top_segment_share": "percent",
    "concentration_hhi": "hhi",
    "maturity_gap": "amount",
    "bond_coverage": "percent",
    "gov_bond_pct_deposit": "percent",
    "placement_pct_deposit": "percent",
    "borrowing_pct_deposit": "percent",
    "preference_share_pct_deposit": "percent",
    "nonfunded_to_funded": "percent",
    "cards_to_loans": "percent",
    "card_local_mix": "percent",
    "card_foreign_mix": "percent",
}
_BANK_WIDE_METRICS = {
    "gov_bond_pct_deposit",
    "placement_pct_deposit",
    "borrowing_pct_deposit",
    "preference_share_pct_deposit",
    "nonfunded_to_funded",
    "cards_to_loans",
    "card_local_mix",
    "card_foreign_mix",
}


@dataclass(frozen=True)
class MetricDelta:
    """Absolute and relative change from a comparison date."""

    absolute: float
    percent: float | None
    formatted: str


@dataclass(frozen=True)
class MetricResult:
    """A metric value, presentation metadata, and optional comparison."""

    value: float
    formatted: str
    status: MetricStatus
    is_bank_wide: bool
    delta: MetricDelta | None = None
    reference_value: float | None = None
    reference_formatted: str | None = None


def _validate_scope(scope: str) -> None:
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope {scope!r}; expected one of {SCOPES}.")


def _date_key(value: date | datetime | str | pd.Timestamp) -> pd.Timestamp:
    parsed = pd.Timestamp(value)
    if pd.isna(parsed):
        raise ValueError(f"Invalid report date: {value!r}")
    return parsed.normalize()


def _date_rows(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date | datetime | str,
) -> pd.DataFrame:
    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = tables[table_name]
    required = {"report_date", "value"}
    required.add("service" if table_name == "nonfunded" else "metric")
    if table_name == "nonfunded":
        required.add("period")
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"Tidy table {table_name!r} is missing columns: "
            + ", ".join(sorted(missing))
        )
    date_values = pd.to_datetime(frame["report_date"], errors="raise").dt.normalize()
    return frame.loc[date_values.eq(_date_key(report_date))]


def _numeric_sum(values: pd.Series) -> float:
    return float(pd.to_numeric(values, errors="raise").fillna(0).sum())


def _scope_amount(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    metric: str,
    scope: str,
    report_date: date | datetime | str,
    *,
    column: str = "value",
) -> float:
    _validate_scope(scope)
    frame = _date_rows(tables, table_name, report_date)
    type_name = _TOTAL_METRICS[scope][0]
    matches = frame.loc[frame["metric"].eq(metric)]
    if "type" in matches.columns:
        if scope == "All":
            typed_rows = matches["type"].notna()
            type_match = (
                matches["type"].isin(("Conventional", "Islamic"))
                if typed_rows.any()
                else matches["type"].isna()
            )
        else:
            type_match = matches["type"].eq(type_name)
        matches = matches.loc[type_match]
    if matches.empty:
        raise ValueError(
            f"No {metric!r} rows found in tidy table {table_name!r} "
            f"for scope {scope!r} on {_date_key(report_date).date()}."
        )
    if column not in matches:
        raise ValueError(
            f"Tidy table {table_name!r} does not contain required column {column!r}."
        )
    return _numeric_sum(matches[column])


def _scope_total(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    kind: Literal["deposit", "loans"],
) -> float:
    if scope == "All":
        return sum(
            _scope_total(tables, segment_type, report_date, kind)
            for segment_type in ("Conventional", "Islamic")
        )
    _, deposit_metric, loan_metric = _TOTAL_METRICS[scope]
    metric = deposit_metric if kind == "deposit" else loan_metric
    return _scope_amount(
        tables,
        "kpi_totals",
        metric,
        scope,
        report_date,
    )


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _deposit_nature(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    metrics: tuple[str, ...],
) -> float:
    return sum(
        _scope_amount(tables, "deposit_nature", metric, scope, report_date)
        for metric in metrics
    )


def _loan_class(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    metrics: tuple[str, ...],
) -> float:
    return sum(
        _scope_amount(tables, "loan_class", metric, scope, report_date)
        for metric in metrics
    )


def _ratio_source(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    metric: str,
) -> float:
    if scope == "All":
        raise ValueError(f"{metric} is only defined per type, not for All scope.")
    return _scope_amount(tables, "ratios", metric, scope, report_date)


def _weighted_ratio(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    metric: str,
    weight_kind: Literal["deposit", "loans"],
) -> float:
    if scope != "All":
        return _ratio_source(tables, scope, report_date, metric)
    weighted_sum = 0.0
    total_weight = 0.0
    for segment_type in ("Conventional", "Islamic"):
        segment_scope = segment_type
        weight = _scope_total(tables, segment_scope, report_date, weight_kind)
        weighted_sum += (
            _ratio_source(tables, segment_scope, report_date, metric) * weight
        )
        total_weight += weight
    return _ratio(weighted_sum, total_weight)


def _funding_value(
    tables: dict[str, pd.DataFrame],
    report_date: date | datetime | str,
    metric: str,
) -> float:
    return _scope_amount(
        tables,
        "funding",
        metric,
        "All",
        report_date,
        column="value",
    )


def _card_value(
    tables: dict[str, pd.DataFrame],
    report_date: date | datetime | str,
    metric: str,
) -> float:
    return _scope_amount(tables, "cards", metric, "All", report_date)


def _raw_metric(
    metric: str,
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
) -> float:
    _validate_scope(scope)
    if metric in _BANK_WIDE_METRICS and scope != "All":
        raise ValueError(f"{metric} is unavailable for individual banking types.")
    if metric == "ad_ratio":
        return _ratio(
            _scope_total(tables, scope, report_date, "loans"),
            _scope_total(tables, scope, report_date, "deposit"),
        )
    if metric == "casa_ratio":
        casa = _deposit_nature(
            tables, scope, report_date, ("Current", "Savings", "SND")
        )
        return _ratio(casa, _scope_total(tables, scope, report_date, "deposit"))
    if metric == "npl_ratio":
        npl = _loan_class(tables, scope, report_date, _CLASSIFIED_METRICS)
        return _ratio(npl, _scope_total(tables, scope, report_date, "loans"))
    if metric == "sma_ratio":
        sma = _loan_class(tables, scope, report_date, ("Special mention",))
        return _ratio(sma, _scope_total(tables, scope, report_date, "loans"))
    if metric == "classified_amount":
        return _loan_class(tables, scope, report_date, _CLASSIFIED_METRICS)
    if metric in {"cost_of_deposit", "yield_on_finance", "yield_on_investment"}:
        source_metric = {
            "cost_of_deposit": "COD",
            "yield_on_finance": "YOF",
            "yield_on_investment": "YOI",
        }[metric]
        weight_kind: Literal["deposit", "loans"] = (
            "deposit" if metric == "cost_of_deposit" else "loans"
        )
        return _weighted_ratio(
            tables, scope, report_date, source_metric, weight_kind
        )
    if metric == "net_spread":
        return _raw_metric(
            "yield_on_finance", tables, scope, report_date
        ) - _raw_metric("cost_of_deposit", tables, scope, report_date)
    if metric == "islamic_share":
        if scope != "All":
            raise ValueError("Islamic share is only defined for All scope.")
        islamic_deposits = _scope_total(tables, "Islamic", report_date, "deposit")
        return _ratio(
            islamic_deposits, _scope_total(tables, "All", report_date, "deposit")
        )
    if metric in {"td_share", "fdr_share"}:
        term_metrics = ("FDR", "Scheme") if metric == "td_share" else ("FDR",)
        term_deposits = _deposit_nature(tables, scope, report_date, term_metrics)
        return _ratio(
            term_deposits, _scope_total(tables, scope, report_date, "deposit")
        )
    if metric in {"top_segment_share", "concentration_hhi"}:
        segment_values = _segment_values(
            tables, scope, report_date, "deposit_segment"
        )
        total = sum(segment_values.values())
        if not total:
            return 0.0
        shares = [value / total for value in segment_values.values()]
        if metric == "top_segment_share":
            return max(shares, default=0.0)
        return sum(share * share for share in shares) * 10_000
    if metric == "maturity_gap":
        loans = sum(
            _scope_amount(tables, "maturity_loan", bucket, scope, report_date)
            for bucket in _MATURITY_WITHIN_YEAR
        )
        deposits = sum(
            _scope_amount(tables, "maturity_td", bucket, scope, report_date)
            for bucket in _MATURITY_WITHIN_YEAR
        )
        return loans - deposits
    if metric == "bond_coverage":
        bonds = sum(
            _scope_amount(tables, "maturity_bond", bucket, scope, report_date)
            for bucket in _MATURITY_WITHIN_YEAR[1:]
        )
        deposits = sum(
            _scope_amount(tables, "maturity_td", bucket, scope, report_date)
            for bucket in _MATURITY_WITHIN_YEAR
        )
        return _ratio(bonds, deposits)
    if metric in {
        "gov_bond_pct_deposit",
        "placement_pct_deposit",
        "borrowing_pct_deposit",
        "preference_share_pct_deposit",
    }:
        funding_metric = {
            "gov_bond_pct_deposit": "Government bond",
            "placement_pct_deposit": "Placement share",
            "borrowing_pct_deposit": "Borrowing share",
            "preference_share_pct_deposit": "Preference share",
        }[metric]
        amount = _funding_value(tables, report_date, funding_metric)
        deposits = _scope_total(tables, "All", report_date, "deposit")
        return _ratio(amount, deposits)
    if metric == "nonfunded_to_funded":
        rows = _date_rows(tables, "nonfunded", report_date)
        if "period" not in rows:
            raise ValueError("Tidy nonfunded table is missing 'period'.")
        this_year = rows.loc[rows["period"].eq("This Year")]
        nonfunded = _numeric_sum(
            this_year.loc[this_year["service"].eq("Total"), "value"]
        )
        return _ratio(
            nonfunded, _scope_total(tables, "All", report_date, "loans")
        )
    if metric in {"cards_to_loans", "card_local_mix", "card_foreign_mix"}:
        if metric == "cards_to_loans":
            numerator = _card_value(tables, report_date, "Total")
            return _ratio(
                numerator, _scope_total(tables, "All", report_date, "loans")
            )
        card_total = _card_value(tables, report_date, "Total")
        card_metric = "Local" if metric == "card_local_mix" else "Foreign"
        return _ratio(_card_value(tables, report_date, card_metric), card_total)
    raise ValueError(f"Unsupported metric: {metric}")


def _segment_values(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    table_name: str,
) -> dict[str, float]:
    frame = _date_rows(tables, table_name, report_date)
    _validate_scope(scope)
    if not {"type", "parent"}.issubset(frame.columns):
        raise ValueError(f"Tidy table {table_name!r} requires type and parent columns.")
    selected = frame.loc[
        frame["type"].isin(
            ("Conventional", "Islamic")
            if scope == "All"
            else (scope,)
        )
        & frame["parent"].isna()
    ]
    values = selected.assign(
        value=pd.to_numeric(selected["value"], errors="raise").fillna(0)
    )
    return {
        str(metric): float(group["value"].sum())
        for metric, group in values.groupby("metric", sort=False)
    }


def _format_value(metric: str, value: float) -> str:
    value_format = _METRIC_FORMATS[metric]
    if value_format == "percent":
        return f"{value * 100:,.2f}%"
    if value_format == "amount":
        return f"{value:,.2f} Crore"
    return f"{value:,.0f}"


def _status(metric: str, value: float) -> MetricStatus:
    if metric == "ad_ratio":
        return "good" if value <= THRESHOLDS["ad_good_max"] else "risk"
    if metric == "npl_ratio":
        if value <= THRESHOLDS["npl_good_max"]:
            return "good"
        if value <= THRESHOLDS["npl_watch_max"]:
            return "watch"
        return "risk"
    if metric == "casa_ratio":
        return "good" if value >= THRESHOLDS["casa_good_min"] else "risk"
    if metric == "net_spread":
        return "risk" if value < THRESHOLDS["spread_risk_below"] else "good"
    return "good"


def delta(
    metric: str,
    tables: dict[str, pd.DataFrame],
    report_date: date | datetime | str,
    compare_date: date | datetime | str,
    scope: str,
) -> MetricDelta:
    """Calculate absolute and relative change between two available dates."""

    if metric not in _METRIC_FORMATS:
        raise ValueError(f"Unsupported metric: {metric}")
    current = _raw_metric(metric, tables, scope, report_date)
    previous = _raw_metric(metric, tables, scope, compare_date)
    absolute = current - previous
    percent_change = absolute / abs(previous) if previous else None
    if _METRIC_FORMATS[metric] == "percent":
        formatted_absolute = f"{absolute * 100:+,.2f} pp"
    elif _METRIC_FORMATS[metric] == "amount":
        formatted_absolute = f"{absolute:+,.2f} Crore"
    else:
        formatted_absolute = f"{absolute:+,.0f}"
    formatted_percent = (
        f" ({percent_change * 100:+,.2f}%)"
        if percent_change is not None
        else " (new)"
    )
    return MetricDelta(
        absolute=absolute,
        percent=percent_change,
        formatted=formatted_absolute + formatted_percent,
    )


def _result(
    metric: str,
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    *,
    compare_date: date | datetime | str | None = None,
    reference_value: float | None = None,
    top_segment_name: str | None = None,
) -> MetricResult:
    value = _raw_metric(metric, tables, scope, report_date)
    formatted = _format_value(metric, value)
    if top_segment_name is not None:
        formatted = f"{top_segment_name} · {formatted}"
    reference_formatted = (
        _format_value("ad_ratio", reference_value)
        if reference_value is not None
        else None
    )
    return MetricResult(
        value=value,
        formatted=formatted,
        status=_status(metric, value),
        is_bank_wide=metric in _BANK_WIDE_METRICS,
        delta=(
            delta(metric, tables, report_date, compare_date, scope)
            if compare_date is not None
            else None
        ),
        reference_value=reference_value,
        reference_formatted=reference_formatted,
    )


def ad_ratio(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Compute scope loans divided by scope deposits and expose stored ADR."""

    stored = _weighted_ratio(
        tables,
        scope,
        report_date,
        "ADR",
        "deposit",
    )
    return _result(
        "ad_ratio",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
        reference_value=stored,
    )


def casa_ratio(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Compute current, savings, and SND deposits divided by total deposits."""

    return _result("casa_ratio", tables, scope, report_date, compare_date=compare_date)


def npl_ratio(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Compute NPL as substandard, doubtful, and bad/loss divided by loans."""

    return _result("npl_ratio", tables, scope, report_date, compare_date=compare_date)


def sma_ratio(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Compute special-mention loans as a share of scope loans."""

    return _result("sma_ratio", tables, scope, report_date, compare_date=compare_date)


def classified_amount(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Sum substandard, doubtful, and bad/loss loans in BDT Crore."""

    return _result(
        "classified_amount", tables, scope, report_date, compare_date=compare_date
    )


def cost_of_deposit(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Read per-type COD; for All, weight by deposits."""

    return _result(
        "cost_of_deposit", tables, scope, report_date, compare_date=compare_date
    )


def yield_on_finance(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Read per-type YOF; for All, weight by loans."""

    return _result(
        "yield_on_finance", tables, scope, report_date, compare_date=compare_date
    )


def yield_on_investment(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Read per-type YOI; for All, weight by loans."""

    return _result(
        "yield_on_investment",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def net_spread(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return yield on finance less cost of deposits."""

    return _result("net_spread", tables, scope, report_date, compare_date=compare_date)


def islamic_share(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return Islamic deposits as a share of all deposits; All only."""

    return _result(
        "islamic_share", tables, scope, report_date, compare_date=compare_date
    )


def td_share(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return FDR plus Scheme deposits as a share of scope deposits."""

    return _result("td_share", tables, scope, report_date, compare_date=compare_date)


def fdr_share(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return FDR deposits as a share of scope deposits."""

    return _result("fdr_share", tables, scope, report_date, compare_date=compare_date)


def concentration(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
    *,
    table: Literal["deposit_segment", "loan_segment"] = "deposit_segment",
) -> tuple[MetricResult, MetricResult]:
    """Return the top segment share and HHI for deposit or loan segments."""

    if table not in {"deposit_segment", "loan_segment"}:
        raise ValueError(f"Unsupported concentration table: {table}")
    segments = _segment_values(tables, scope, report_date, table)
    top_result = _result_from_segment_values(
        "top_segment_share",
        segments,
        tables,
        scope,
        report_date,
        compare_date,
        table,
    )
    hhi_result = _result_from_segment_values(
        "concentration_hhi",
        segments,
        tables,
        scope,
        report_date,
        compare_date,
        table,
    )
    return top_result, hhi_result


def _result_from_segment_values(
    metric: str,
    segments: dict[str, float],
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None,
    table_name: str,
) -> MetricResult:
    total = sum(segments.values())
    shares = [amount / total for amount in segments.values()] if total else []
    value = (
        max(shares, default=0.0)
        if metric == "top_segment_share"
        else sum(share * share for share in shares) * 10_000
    )
    top_name = max(segments, key=segments.get) if segments else None
    formatted = _format_value(metric, value)
    if metric == "top_segment_share" and top_name:
        formatted = f"{top_name} · {formatted}"
    return MetricResult(
        value=value,
        formatted=formatted,
        status=_status(metric, value),
        is_bank_wide=False,
        delta=(
            _segment_delta(
                metric, tables, scope, report_date, compare_date, table_name
            )
            if compare_date is not None
            else None
        ),
    )


def _segment_delta(
    metric: str,
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str,
    table_name: str,
) -> MetricDelta:
    current_segments = _segment_values(tables, scope, report_date, table_name)
    previous_segments = _segment_values(tables, scope, compare_date, table_name)

    def value_for(segments: dict[str, float]) -> float:
        total = sum(segments.values())
        shares = [amount / total for amount in segments.values()] if total else []
        if metric == "top_segment_share":
            return max(shares, default=0.0)
        return sum(share * share for share in shares) * 10_000

    current = value_for(current_segments)
    previous = value_for(previous_segments)
    absolute = current - previous
    percent_change = absolute / abs(previous) if previous else None
    if metric == "top_segment_share":
        formatted_absolute = f"{absolute * 100:+,.2f} pp"
    else:
        formatted_absolute = f"{absolute:+,.0f}"
    formatted_percent = (
        f" ({percent_change * 100:+,.2f}%)"
        if percent_change is not None
        else " (new)"
    )
    return MetricDelta(absolute, percent_change, formatted_absolute + formatted_percent)


def maturity_gap(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return loans less time deposits maturing within twelve months."""

    return _result(
        "maturity_gap", tables, scope, report_date, compare_date=compare_date
    )


def bond_coverage(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return government bonds maturing within twelve months over TD maturity."""

    return _result(
        "bond_coverage", tables, scope, report_date, compare_date=compare_date
    )


def gov_bond_pct_deposit(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return bank-wide government bonds as a share of bank-wide deposits."""

    return _result(
        "gov_bond_pct_deposit",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def placement_pct_deposit(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return bank-wide placement as a share of bank-wide deposits."""

    return _result(
        "placement_pct_deposit",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def borrowing_pct_deposit(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return bank-wide borrowing as a share of bank-wide deposits."""

    return _result(
        "borrowing_pct_deposit",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def preference_share_pct_deposit(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return bank-wide preference shares as a share of bank-wide deposits."""

    return _result(
        "preference_share_pct_deposit",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def nonfunded_to_funded(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return this-year non-funded total divided by bank-wide total loans."""

    return _result(
        "nonfunded_to_funded",
        tables,
        scope,
        report_date,
        compare_date=compare_date,
    )


def cards_to_loans(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return bank-wide credit-card balance divided by bank-wide loans."""

    return _result(
        "cards_to_loans", tables, scope, report_date, compare_date=compare_date
    )


def card_local_mix(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return local credit-card balance as a share of total cards."""

    return _result(
        "card_local_mix", tables, scope, report_date, compare_date=compare_date
    )


def card_foreign_mix(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date | datetime | str,
    compare_date: date | datetime | str | None = None,
) -> MetricResult:
    """Return foreign credit-card balance as a share of total cards."""

    return _result(
        "card_foreign_mix", tables, scope, report_date, compare_date=compare_date
    )


def calculate_npl(df: pd.DataFrame, scope: str) -> pd.Series:
    """Compute NPL for legacy wide-row callers; nulls are treated as zero."""

    suffixes = {
        "All": ("_conv", "_isl"),
        "Conventional": ("_conv",),
        "Islamic": ("_isl",),
    }
    if scope not in suffixes:
        raise ValueError(f"Unsupported scope: {scope}")
    loan_columns = [
        f"{bucket}{suffix}"
        for suffix in suffixes[scope]
        for bucket in ("ss", "df", "bl")
    ]
    missing = [column for column in loan_columns if column not in df.columns]
    if missing:
        raise ValueError("Required NPL columns are missing: " + ", ".join(missing))
    numerator = (
        df[loan_columns]
        .apply(pd.to_numeric, errors="raise")
        .fillna(0)
        .sum(axis=1)
    )
    denominator = scope_total(df, scope, metric="advanced")
    return numerator.div(denominator.where(denominator.ne(0))).fillna(0)
