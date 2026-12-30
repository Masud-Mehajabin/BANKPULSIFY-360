"""Scope-aware Loans & Advances analysis."""

from datetime import date
from typing import Literal

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import COLORS, TOLERANCE
from src.components import section_header
from src.distribution_view import render_distribution_meta
from src.filters import get_compare_date, get_date, get_scope
from src.loan_analysis import (
    loan_breakdown,
    loan_segment_movement,
    loan_total,
    loan_totals_by_type,
    loan_treemap_rows,
)
from src.metrics import yield_on_finance, yield_on_investment
from src.repository import get_range
from src.tables import to_tidy_tables
from src.theme import ACCENTS, GRID, TEXT

_TYPE_ORDER = ("Conventional", "Islamic")
_MEASURES = ("Amount", "% of scope total")
Measure = Literal["Amount", "% of scope total"]


def _shown_value(amount: float, total: float, measure: str) -> float:
    return amount if measure == "Amount" else (amount / total * 100 if total else 0)


def _nature_figure(
    rows: pd.DataFrame,
    scope: str,
    total: float,
    measure: Literal["Amount", "% of scope total"],
) -> go.Figure:
    figure = go.Figure()
    for segment_type in _TYPE_ORDER:
        typed = rows.loc[rows["type"].eq(segment_type)]
        if typed.empty:
            continue
        amounts = typed["value"].astype(float).tolist()
        shown = [_shown_value(value, total, measure) for value in amounts]
        figure.add_trace(
            go.Bar(
                x=typed["metric"],
                y=shown,
                name=segment_type,
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                customdata=[[amount] for amount in amounts],
                hovertemplate=(
                    "<b>%{x}</b><br>%{customdata[0]:,.2f} Crore"
                    + (
                        "<br>%{y:,.2f}% of scope loans"
                        if measure != "Amount"
                        else ""
                    )
                    + "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(
        title={"text": "Loan nature", "x": 0.02},
        barmode="stack",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        yaxis_title="BDT Crore" if measure == "Amount" else "% of scope loans",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=360,
    )
    return figure


def _treemap_figure(
    nodes: pd.DataFrame,
    total: float,
    measure: Literal["Amount", "% of scope total"],
) -> go.Figure:
    shown = nodes["amount"].astype(float).apply(
        lambda value: _shown_value(value, total, measure)
    )
    colors = [
        ACCENTS["violet"]
        if pd.isna(segment_type)
        else COLORS[str(segment_type)]
        for segment_type in nodes["type"]
    ]
    figure = go.Figure(
        go.Treemap(
            ids=nodes["id"],
            labels=nodes["label"],
            parents=nodes["parent_id"],
            values=shown,
            branchvalues="total",
            marker={
                "colors": colors,
                "line": {"color": "#0F172A", "width": 2},
            },
            customdata=nodes[["amount", "share"]].to_numpy(),
            textinfo="label+value",
            textfont={"color": TEXT},
            hovertemplate=(
                "<b>%{label}</b><br>%{customdata[0]:,.2f} Crore"
                "<br>%{customdata[1]:.2f}% of scope loans<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        title={
            "text": (
                "Loan segments · Corporate → Units 1–7"
                f" · {measure}"
            ),
            "x": 0.02,
        },
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=430,
    )
    return figure


def _division_figure(
    rows: pd.DataFrame,
    scope: str,
    total: float,
    measure: Literal["Amount", "% of scope total"],
) -> go.Figure:
    grouped = rows.copy()
    grouped["shown"] = grouped["value"].astype(float).apply(
        lambda value: _shown_value(value, total, measure)
    )
    order = (
        grouped.groupby("metric")["value"]
        .sum()
        .sort_values(ascending=True)
        .index.tolist()
    )
    figure = go.Figure()
    for segment_type in _TYPE_ORDER:
        typed = grouped.loc[grouped["type"].eq(segment_type)]
        if typed.empty:
            continue
        typed = typed.set_index("metric").reindex(order).fillna(0).reset_index()
        figure.add_trace(
            go.Bar(
                y=typed["metric"],
                x=typed["shown"],
                name=segment_type,
                orientation="h",
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                customdata=typed["value"],
                hovertemplate=(
                    "<b>%{y}</b><br>%{customdata:,.2f} Crore"
                    + (
                        "<br>%{x:,.2f}% of scope loans"
                        if measure != "Amount"
                        else ""
                    )
                    + "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(
        title={
            "text": (
                "Loan division · SME and Agri Banking shown as a group"
                f" · {measure}"
            ),
            "x": 0.02,
        },
        barmode="group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        xaxis_title="BDT Crore" if measure == "Amount" else "% of scope loans",
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=430,
    )
    return figure


def _movement_figure(
    rows: pd.DataFrame,
    scope: str,
    measure: Literal["Amount", "% of scope total"],
) -> go.Figure:
    changes = rows.copy()
    order = (
        changes.groupby("metric")["change"]
        .apply(lambda values: values.abs().max())
        .sort_values()
        .index.tolist()
    )
    figure = go.Figure()
    for segment_type in _TYPE_ORDER:
        typed = changes.loc[changes["type"].eq(segment_type)]
        if typed.empty:
            continue
        typed = typed.set_index("metric").reindex(order).fillna(0).reset_index()
        figure.add_trace(
            go.Bar(
                y=typed["metric"],
                x=typed["change"],
                name=segment_type,
                orientation="h",
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                hovertemplate=(
                    "<b>%{y}</b><br>%{x:+,.2f}"
                    + (" pp" if measure != "Amount" else " Crore")
                    + "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(
        title={"text": "Loan segment change vs comparison date", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        xaxis_title=(
            "Change · BDT Crore"
            if measure == "Amount"
            else "Change · percentage points"
        ),
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=360,
    )
    figure.add_vline(x=0, line_color=GRID, line_width=1)
    return figure


def _detail_table(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
    total: float,
) -> pd.DataFrame:
    categories = (
        ("Nature", "loan_nature", False),
        ("Segment", "loan_segment", True),
        ("Division", "loan_division", False),
    )
    details = []
    for category, table_name, top_level in categories:
        rows = loan_breakdown(
            tables,
            table_name,
            report_date,
            scope,
            top_level_only=top_level,
        )
        for row in rows.itertuples(index=False):
            amount = float(row.value)
            details.append(
                {
                    "Category": category,
                    "Metric": row.metric,
                    "Type": row.type,
                    "Parent": row.parent or "",
                    "Amount (BDT Crore)": amount,
                    "Share of scope total (%)": (
                        amount / total * 100 if total else 0.0
                    ),
                }
            )
    segment_rows = tables["loan_segment"]
    unit_dates = pd.to_datetime(segment_rows["report_date"]).dt.date
    units = segment_rows.loc[
        unit_dates.eq(report_date)
        & segment_rows["type"].isin(
            ("Conventional", "Islamic")
            if scope == "All"
            else (scope,)
        )
        & segment_rows["parent"].eq("Corporate")
    ]
    for row in units.itertuples(index=False):
        amount = float(row.value)
        corporate_total = float(
            units.loc[units["type"].eq(row.type), "value"].sum()
        )
        details.append(
            {
                "Category": "Corporate unit",
                "Metric": row.metric,
                "Type": row.type,
                "Parent": "Corporate",
                "Amount (BDT Crore)": amount,
                "Share of scope total (%)": (
                    amount / total * 100 if total else 0.0
                ),
                "Share of Corporate (%)": (
                    amount / corporate_total * 100 if corporate_total else 0.0
                ),
            }
        )
    return pd.DataFrame(details)


def _concentration_value(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
    table_name: Literal["loan_segment", "loan_division"],
    metric: str,
) -> float:
    frame = tables[table_name]
    selected = frame.loc[
        pd.to_datetime(frame["report_date"]).dt.date.eq(report_date)
        & frame["type"].isin(_TYPE_ORDER if scope == "All" else (scope,))
        & frame["metric"].eq(metric)
    ]
    return float(pd.to_numeric(selected["value"], errors="raise").fillna(0).sum())


def _concentration_share(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
    total: float,
    table_name: Literal["loan_segment", "loan_division"],
    metric: str,
) -> tuple[float, float]:
    amount = _concentration_value(tables, report_date, scope, table_name, metric)
    return (amount / total * 100 if total else 0.0, amount)


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
range_start = min(selected_date, compare_date) if compare_date else selected_date
range_end = max(selected_date, compare_date) if compare_date else selected_date
tables = to_tidy_tables(get_range(range_start, range_end, scope), scope)
total = loan_total(tables, selected_date, scope)
totals_by_type = loan_totals_by_type(tables, selected_date, scope)
render_distribution_meta(scope, selected_date, total)
measure = st.segmented_control(
    "Display",
    options=_MEASURES,
    key="loan_display_mode",
    default="Amount",
)
measure: Measure = (
    "% of scope total" if measure == "% of scope total" else "Amount"
)
nature_rows = loan_breakdown(tables, "loan_nature", selected_date, scope)
segment_rows = loan_breakdown(
    tables,
    "loan_segment",
    selected_date,
    scope,
    top_level_only=True,
)
division_rows = loan_breakdown(tables, "loan_division", selected_date, scope)
treemap_rows = loan_treemap_rows(tables, selected_date, scope)

section_header("Loan nature", "Continuous, demand, fixed term, agriculture and staff")
st.plotly_chart(
    _nature_figure(nature_rows, scope, total, measure),
    width="stretch",
    alt=f"Loan nature breakdown for {scope}",
    config={"displayModeBar": False},
)

section_header("Loan segments", "Corporate expands to Units 1–7")
if (treemap_rows["amount"] < -TOLERANCE).any():
    st.warning(
        "A segment has a negative amount, so the treemap cannot represent the "
        "reported hierarchy faithfully. Review the data-quality checks."
    )
else:
    st.plotly_chart(
        _treemap_figure(treemap_rows, total, measure),
        width="stretch",
        alt=f"Loan segments and Corporate units for {scope}",
        config={"displayModeBar": False},
    )

section_header("Loan division", "SME and Agri Banking is shown as a reported group")
st.plotly_chart(
    _division_figure(division_rows, scope, total, measure),
    width="stretch",
    alt=f"Loan division breakdown for {scope}",
    config={"displayModeBar": False},
)

if compare_date is not None:
    section_header(
        "Change vs comparison date",
        f"{compare_date:%d %b %Y} · "
        + ("Amount" if measure == "Amount" else "Change in share"),
    )
    movement_rows = loan_segment_movement(
        tables,
        selected_date,
        compare_date,
        scope,
        measure,
    )
    st.plotly_chart(
        _movement_figure(movement_rows, scope, measure),
        width="stretch",
        alt=f"Loan segment changes since {compare_date:%d %b %Y}",
        config={"displayModeBar": False},
    )
else:
    st.info("A comparison date is required to show loan segment movement.")

section_header("Yield indicators", "Weighted by loans for All scope")
yield_finance, yield_investment = st.columns(2)
finance_result = yield_on_finance(tables, scope, selected_date, compare_date)
investment_result = yield_on_investment(tables, scope, selected_date, compare_date)
with yield_finance:
    st.metric(
        "Yield on finance",
        finance_result.formatted,
        finance_result.delta.formatted if finance_result.delta else None,
    )
with yield_investment:
    st.metric(
        "Yield on investment",
        investment_result.formatted,
        investment_result.delta.formatted if investment_result.delta else None,
    )

section_header("Portfolio concentration", "Reported segments as a share of scope loans")
concentration_columns = st.columns(3)
concentration_items = (
    ("Corporate", "loan_segment", "Corporate"),
    ("Retail", "loan_segment", "Retail"),
    ("SME and Agri Banking", "loan_division", "SME and Agri Banking"),
)
for column, (label, table_name, metric) in zip(
    concentration_columns,
    concentration_items,
    strict=True,
):
    share, amount = _concentration_share(
        tables,
        selected_date,
        scope,
        total,
        table_name,
        metric,
    )
    with column:
        st.metric(label, f"{share:.2f}%")
        st.caption(f"{amount:,.2f} BDT Crore")

with st.expander("Loan detail", expanded=False):
    st.caption("Scope-filtered values · amounts in BDT Crore")
    detail_data = _detail_table(tables, selected_date, scope, total)
    st.dataframe(
        detail_data.style.bar(
            subset=["Amount (BDT Crore)"],
            color="rgba(25, 195, 177, 0.42)",
        ),
        hide_index=True,
        width="stretch",
        alt=f"Loan nature, segment, division and Corporate unit details for {scope}",
    )
    st.download_button(
        "Download scoped loan data",
        data=detail_data.to_csv(index=False).encode("utf-8"),
        file_name=f"meghna_loans_{selected_date.isoformat()}_{scope.lower()}.csv",
        mime="text/csv",
        icon=":material/download:",
    )

for table_name, rows in (
    ("loan_nature", nature_rows),
    ("loan_segment", segment_rows),
    ("loan_division", division_rows),
):
    by_type = rows.groupby("type")["value"].sum().to_dict()
    for segment_type, expected in totals_by_type.items():
        actual = float(by_type.get(segment_type, 0))
        if abs(actual - expected) > TOLERANCE:
            st.warning(
                f"{table_name} breakdown for {segment_type} differs from its loan "
                f"total by {actual - expected:,.2f} Crore."
            )
