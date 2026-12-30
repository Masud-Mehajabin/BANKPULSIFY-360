"""Scope-aware maturity and liquidity analysis."""

from datetime import date
from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import COLORS, TOLERANCE
from src.components import kpi_card, section_header
from src.filters import get_compare_date, get_date, get_scope
from src.maturity import (
    MATURITY_BUCKETS,
    funding_period_value,
    maturity_matrix,
)
from src.metrics import bond_coverage, maturity_gap
from src.repository import get_range
from src.tables import to_tidy_tables
from src.theme import ACCENTS, GRID, MUTED, TEXT

_TYPE_ORDER = ("Conventional", "Islamic")
_FUNDING_ITEMS = (
    ("Government bond", "Gov bill / bond", "Last Day", "This Month"),
    ("Placement share", "Placement", "Last Day", "This Month"),
    ("Preference share", "Preference share", "Last Month", None),
    ("Borrowing share", "Borrowing", "Last Day", "This Month"),
)


def _scope_total(matrix: pd.DataFrame, scope: str) -> pd.Series:
    columns = list(matrix.columns)
    if scope == "All":
        return matrix.loc[:, _TYPE_ORDER].sum(axis=1)
    return matrix.loc[:, columns[0]]


def _comparison_figure(
    deposits: pd.DataFrame,
    loans: pd.DataFrame,
    scope: str,
) -> go.Figure:
    figure = go.Figure()
    for segment_type in _TYPE_ORDER:
        if scope == "All":
            deposit_values = deposits[segment_type]
            loan_values = loans[segment_type]
            figure.add_trace(
                go.Bar(
                    x=list(MATURITY_BUCKETS),
                    y=deposit_values.tolist(),
                    name=f"{segment_type} deposits",
                    marker={"color": COLORS[segment_type], "cornerradius": 5},
                    opacity=0.68,
                    hovertemplate=(
                        "<b>%{x}</b><br>%{y:,.2f} Crore"
                        f"<extra>{segment_type} deposits</extra>"
                    ),
                )
            )
            figure.add_trace(
                go.Bar(
                    x=list(MATURITY_BUCKETS),
                    y=loan_values.tolist(),
                    name=f"{segment_type} loans",
                    marker={
                        "color": COLORS[segment_type],
                        "cornerradius": 5,
                        "pattern": {"shape": "/"},
                    },
                    hovertemplate=(
                        "<b>%{x}</b><br>%{y:,.2f} Crore"
                        f"<extra>{segment_type} loans</extra>"
                    ),
                )
            )
        else:
            figure.add_trace(
                go.Bar(
                    x=list(MATURITY_BUCKETS),
                    y=_scope_total(deposits, scope).tolist(),
                    name="Time deposits",
                    marker={"color": ACCENTS["teal"], "cornerradius": 5},
                    hovertemplate="%{x}<br>%{y:,.2f} Crore<extra></extra>",
                )
            )
            figure.add_trace(
                go.Bar(
                    x=list(MATURITY_BUCKETS),
                    y=_scope_total(loans, scope).tolist(),
                    name="Loans",
                    marker={
                        "color": ACCENTS["gold"],
                        "cornerradius": 5,
                        "pattern": {"shape": "/"},
                    },
                    hovertemplate="%{x}<br>%{y:,.2f} Crore<extra></extra>",
                )
            )
            break
    figure.update_layout(
        title={"text": "Time deposits vs loan maturity", "x": 0.02},
        barmode="group",
        showlegend=True,
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
        xaxis_title=None,
        yaxis_title="BDT Crore",
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=370,
    )
    return figure


def _cumulative_figure(
    deposits: pd.DataFrame,
    loans: pd.DataFrame,
    scope: str,
) -> go.Figure:
    deposit_values = _scope_total(deposits, scope)
    loan_values = _scope_total(loans, scope)
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=list(MATURITY_BUCKETS),
            y=deposit_values.cumsum().tolist(),
            mode="lines+markers",
            name="Cumulative time deposits",
            line={"color": ACCENTS["teal"], "width": 3},
            hovertemplate="%{x}<br>%{y:,.2f} Crore<extra>Deposits</extra>",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=list(MATURITY_BUCKETS),
            y=loan_values.cumsum().tolist(),
            mode="lines+markers",
            name="Cumulative loans",
            line={"color": ACCENTS["gold"], "width": 3},
            hovertemplate="%{x}<br>%{y:,.2f} Crore<extra>Loans</extra>",
        )
    )
    figure.update_layout(
        title={"text": "Cumulative maturity ladder", "x": 0.02},
        xaxis_title=None,
        yaxis_title="Cumulative BDT Crore",
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=350,
    )
    return figure


def _gap_figure(
    deposits: pd.DataFrame,
    loans: pd.DataFrame,
    scope: str,
) -> go.Figure:
    gaps = _scope_total(loans, scope) - _scope_total(deposits, scope)
    figure = go.Figure(
        go.Bar(
            x=list(MATURITY_BUCKETS),
            y=gaps.tolist(),
            marker={
                "color": [
                    ACCENTS["red"] if value > 0 else ACCENTS["teal"]
                    for value in gaps
                ],
                "cornerradius": 5,
            },
            hovertemplate="%{x}<br>Loan − deposit: %{y:+,.2f} Crore<extra></extra>",
        )
    )
    figure.update_layout(
        title={"text": "Maturity gap by bucket · loans minus deposits", "x": 0.02},
        xaxis_title=None,
        yaxis_title="Gap · BDT Crore",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=340,
    )
    figure.add_hline(y=0, line_color=GRID, line_width=1)
    return figure


def _heatmap_figure(
    deposits: pd.DataFrame,
    loans: pd.DataFrame,
) -> go.Figure:
    gaps = loans.loc[:, _TYPE_ORDER] - deposits.loc[:, _TYPE_ORDER]
    figure = go.Figure(
        go.Heatmap(
            x=list(_TYPE_ORDER),
            y=list(MATURITY_BUCKETS),
            z=gaps.to_numpy(),
            colorscale=[
                [0, "#19C3B1"],
                [0.5, "#0F172A"],
                [1, "#FF5C6C"],
            ],
            zmid=0,
            colorbar={"title": "Loan − deposit<br>BDT Crore"},
            hovertemplate=(
                "<b>%{y}</b><br>%{x}<br>Gap: %{z:+,.2f} Crore<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        title={"text": "Maturity gap heatmap by bucket and type", "x": 0.02},
        xaxis_title=None,
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
    )
    return figure


def _bond_figure(bonds: pd.DataFrame, scope: str) -> go.Figure:
    figure = go.Figure()
    types = _TYPE_ORDER if scope == "All" else (scope,)
    for segment_type in types:
        values = bonds[segment_type]
        figure.add_trace(
            go.Bar(
                x=list(bonds.index),
                y=values.tolist(),
                name=segment_type,
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                hovertemplate=(
                    "<b>%{x}</b><br>%{y:,.2f} Crore"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(
        title={"text": "Government bond maturity ladder", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
        xaxis_title=None,
        yaxis_title="BDT Crore",
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=330,
    )
    return figure


def _amount_delta(current: float, base: float | None, label: str) -> str:
    if base is None:
        return f"{label}: unavailable"
    change = current - base
    return f"{label}: {change:+,.2f} Crore (baseline {base:,.2f})"


def _funding_card(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    metric: str,
    title: str,
    previous_period: str,
    month_period: str | None,
) -> None:
    current = funding_period_value(tables, report_date, metric, "Current")
    if current is None:
        raise ValueError(
            f"No current bank-wide {metric} value exists for {report_date}."
        )
    previous = funding_period_value(tables, report_date, metric, previous_period)
    month_value = (
        funding_period_value(tables, report_date, metric, month_period)
        if month_period
        else None
    )
    comparisons = (
        _amount_delta(current, previous, f"vs {previous_period}")
        + " · "
        + _amount_delta(
            current,
            month_value,
            f"vs {month_period}" if month_period else "This Month",
        )
    )
    kpi_card(
        title,
        f"{current:,.2f} Crore",
        delta=comparisons,
        status="good",
        badge_label="Bank-wide (not split)",
    )


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
range_start = min(selected_date, compare_date) if compare_date else selected_date
range_end = max(selected_date, compare_date) if compare_date else selected_date
tables = to_tidy_tables(get_range(range_start, range_end, scope), scope)

deposit_maturity = maturity_matrix(
    tables,
    "maturity_td",
    selected_date,
    scope,
)
loan_maturity = maturity_matrix(
    tables,
    "maturity_loan",
    selected_date,
    scope,
)
bond_maturity = maturity_matrix(
    tables,
    "maturity_bond",
    selected_date,
    scope,
)
gap_metric = maturity_gap(tables, scope, selected_date, compare_date)
coverage_metric = bond_coverage(tables, scope, selected_date, compare_date)
gap_column, coverage_column = st.columns(2)
with gap_column:
    st.metric(
        "Maturity gap · loans less deposits ≤12M",
        gap_metric.formatted,
        gap_metric.delta.formatted if gap_metric.delta else None,
    )
with coverage_column:
    st.metric(
        "Government bond coverage · ≤12M",
        coverage_metric.formatted,
        coverage_metric.delta.formatted if coverage_metric.delta else None,
    )

section_header("Maturity profile", "Bucket balances in BDT Crore")
st.plotly_chart(
    _comparison_figure(deposit_maturity, loan_maturity, scope),
    width="stretch",
    alt=f"Time-deposit and loan maturity buckets for {scope}",
    config={"displayModeBar": False},
)

section_header("Cumulative maturity ladder", "Accumulated balances by bucket")
st.plotly_chart(
    _cumulative_figure(deposit_maturity, loan_maturity, scope),
    width="stretch",
    alt=f"Cumulative time-deposit and loan maturity ladder for {scope}",
    config={"displayModeBar": False},
)

section_header(
    "Liquidity gaps",
    "Positive gap means more loans than time deposits mature",
)
gap_column_chart, heatmap_column = st.columns([1.2, 1])
with gap_column_chart:
    st.plotly_chart(
        _gap_figure(deposit_maturity, loan_maturity, scope),
        width="stretch",
        alt=f"Loan less time-deposit maturity gap for {scope}",
        config={"displayModeBar": False},
    )
with heatmap_column:
    if scope == "All":
        st.plotly_chart(
            _heatmap_figure(deposit_maturity, loan_maturity),
            width="stretch",
            alt="Loan minus time-deposit maturity gap by bucket and banking type",
            config={"displayModeBar": False},
        )
    else:
        st.info("The type heatmap is shown in All scope.")

section_header(
    "Government bond maturity",
    "Bond maturity source has no 0–1M column; shown buckets start at 2–3M",
)
st.plotly_chart(
    _bond_figure(bond_maturity, scope),
    width="stretch",
    alt=f"Government bond maturity ladder for {scope}",
    config={"displayModeBar": False},
)

section_header("Liquidity balances", "Banking-type split is unavailable")
funding_columns = st.columns(4)
for column, (metric, title, previous_period, month_period) in zip(
    funding_columns,
    _FUNDING_ITEMS,
    strict=True,
):
    with column:
        if scope == "All":
            _funding_card(
                tables, selected_date, metric, title, previous_period, month_period,
            )
        else:
            kpi_card(title, "N/A", badge_label="Banking-type split unavailable")

section_header(
    "Maturity reconciliation",
    "Selected date · scope total versus source buckets",
)
time_deposit_total = float(_scope_total(deposit_maturity, scope).sum())
loan_bucket_total = float(_scope_total(loan_maturity, scope).sum())
loan_total_rows = tables["kpi_totals"].loc[
    pd.to_datetime(tables["kpi_totals"]["report_date"]).dt.date.eq(selected_date)
    & tables["kpi_totals"]["type"].isin(
        _TYPE_ORDER if scope == "All" else (scope,)
    )
    & tables["kpi_totals"]["metric"].eq("Loans"),
    "value",
]
scope_loan_total = float(pd.to_numeric(loan_total_rows, errors="raise").sum())
deposit_nature = tables["deposit_nature"]
deposit_nature_rows = deposit_nature.loc[
    pd.to_datetime(deposit_nature["report_date"]).dt.date.eq(selected_date)
    & deposit_nature["type"].isin(
        _TYPE_ORDER if scope == "All" else (scope,)
    )
    & deposit_nature["metric"].isin(("FDR", "Scheme")),
    "value",
]
fdr_scheme_total = float(
    pd.to_numeric(deposit_nature_rows, errors="raise").fillna(0).sum()
)
deposit_maturity_diff = time_deposit_total - fdr_scheme_total
reconciliation = pd.DataFrame(
    [
        {
            "Reconciliation": "Time deposits vs FDR + Scheme",
            "Maturity / scope total (BDT Crore)": time_deposit_total,
            "Reference total (BDT Crore)": fdr_scheme_total,
            "Difference (BDT Crore)": deposit_maturity_diff,
        },
        {
            "Reconciliation": "Loan maturity vs total loans",
            "Maturity / scope total (BDT Crore)": loan_bucket_total,
            "Reference total (BDT Crore)": scope_loan_total,
            "Difference (BDT Crore)": loan_bucket_total - scope_loan_total,
        },
    ]
)
st.dataframe(
    reconciliation,
    hide_index=True,
    width="stretch",
    alt=f"Time deposit and loan maturity reconciliation for {scope}",
)
if abs(deposit_maturity_diff) > TOLERANCE:
    st.warning(
        f"Time-deposit maturity buckets differ from FDR + Scheme by "
        f"{deposit_maturity_diff:,.2f} Crore."
    )
if abs(loan_bucket_total - scope_loan_total) > TOLERANCE:
    st.warning(
        f"Loan maturity buckets differ from scope loans by "
        f"{loan_bucket_total - scope_loan_total:,.2f} Crore."
    )
if "0-1M" not in bond_maturity.index:
    st.caption("Government bond 0–1M maturity is unavailable in the source schema.")
