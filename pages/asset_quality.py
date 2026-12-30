"""Scope-aware asset quality analysis."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import COLORS, THRESHOLDS, TOLERANCE
from src.asset_quality import (
    CLASS_ORDER,
    NPL_CLASSES,
    classification_movement,
    npl_trend,
    quality_class_rows,
)
from src.components import kpi_card, section_header
from src.filters import get_compare_date, get_date, get_scope
from src.metrics import classified_amount, npl_ratio, sma_ratio
from src.repository import get_range, list_dates
from src.tables import to_tidy_tables
from src.theme import ACCENTS, GRID, MUTED, TEXT

_TYPE_ORDER = ("Conventional", "Islamic")
_CLASS_COLORS = {
    "Standard": ACCENTS["green"],
    "Special mention": ACCENTS["gold"],
    "Substandard": "#F29442",
    "Doubtful": "#F06A63",
    "Bad/loss": ACCENTS["red"],
}


def _classification_figure(rows: pd.DataFrame, scope: str) -> go.Figure:
    values = rows.groupby("metric", observed=False)["value"].sum().reindex(
        CLASS_ORDER,
        fill_value=0,
    )
    figure = go.Figure(
        go.Pie(
            labels=list(CLASS_ORDER),
            values=values.astype(float).tolist(),
            hole=0.68,
            sort=False,
            marker={
                "colors": [_CLASS_COLORS[label] for label in CLASS_ORDER],
                "line": {"color": "#0F172A", "width": 3},
            },
            textinfo="label+percent",
            textfont={"color": TEXT, "size": 11},
            hovertemplate=(
                "<b>%{label}</b><br>%{value:,.2f} Crore"
                "<br>%{percent} of classified balances<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        title={"text": f"{scope} loan classification", "x": 0.02},
        showlegend=False,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=340,
        annotations=[
            {
                "text": "BDT<br>Crore",
                "showarrow": False,
                "font": {"color": MUTED, "size": 13},
            }
        ],
    )
    return figure


def _npl_bullet(value: float) -> go.Figure:
    good_max = THRESHOLDS["npl_good_max"] * 100
    watch_max = THRESHOLDS["npl_watch_max"] * 100
    upper = max(20.0, value * 1.2)
    figure = go.Figure()
    figure.add_trace(
        go.Bar(
            x=[value],
            y=["NPL ratio"],
            orientation="h",
            marker={"color": ACCENTS["red"], "cornerradius": 5},
            text=[f"{value:.2f}%"],
            textposition="outside",
            hovertemplate="NPL ratio: %{x:.2f}%<extra></extra>",
        )
    )
    figure.update_layout(
        title={"text": "NPL vs 5% threshold", "x": 0.02},
        xaxis={
            "range": [0, upper],
            "ticksuffix": "%",
            "gridcolor": GRID,
            "zeroline": False,
        },
        yaxis={"showticklabels": False},
        margin={"l": 8, "r": 42, "t": 55, "b": 28},
        height=190,
        shapes=[
            {
                "type": "rect",
                "xref": "x",
                "yref": "paper",
                "x0": 0,
                "x1": min(good_max, upper),
                "y0": 0,
                "y1": 1,
                "fillcolor": "rgba(61,220,151,0.12)",
                "line": {"width": 0},
                "layer": "below",
            },
            {
                "type": "rect",
                "xref": "x",
                "yref": "paper",
                "x0": min(good_max, upper),
                "x1": min(watch_max, upper),
                "y0": 0,
                "y1": 1,
                "fillcolor": "rgba(245,185,66,0.14)",
                "line": {"width": 0},
                "layer": "below",
            },
            {
                "type": "rect",
                "xref": "x",
                "yref": "paper",
                "x0": min(watch_max, upper),
                "x1": upper,
                "y0": 0,
                "y1": 1,
                "fillcolor": "rgba(255,92,108,0.12)",
                "line": {"width": 0},
                "layer": "below",
            },
        ],
        annotations=[
            {
                "x": good_max,
                "y": 1,
                "xref": "x",
                "yref": "paper",
                "text": "5% threshold",
                "showarrow": False,
                "font": {"color": MUTED, "size": 10},
                "yshift": 10,
            }
        ],
    )
    return figure


def _classified_components(rows: pd.DataFrame, scope: str) -> go.Figure:
    npl_rows = rows.loc[rows["metric"].isin(NPL_CLASSES)]
    figure = go.Figure()
    for segment_type in _TYPE_ORDER:
        typed = npl_rows.loc[npl_rows["type"].eq(segment_type)]
        if typed.empty:
            continue
        typed = typed.set_index("metric").reindex(NPL_CLASSES, fill_value=0)
        figure.add_trace(
            go.Bar(
                x=list(NPL_CLASSES),
                y=typed["value"].astype(float).tolist(),
                name=segment_type,
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                hovertemplate=(
                    "<b>%{x}</b><br>%{y:,.2f} Crore"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(
        title={"text": "NPL components · SS, DF and BL", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        yaxis_title="BDT Crore",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
    )
    return figure


def _movement_figure(rows: pd.DataFrame) -> go.Figure:
    colors = [
        ACCENTS["gold"] if metric == "SMA" else ACCENTS["red"]
        for metric in rows["metric"]
    ]
    figure = go.Figure(
        go.Bar(
            x=rows["change"],
            y=rows["metric"],
            orientation="h",
            marker={"color": colors, "cornerradius": 5},
            customdata=rows[["current", "previous"]].to_numpy(),
            hovertemplate=(
                "<b>%{y}</b><br>Change: %{x:+,.2f} Crore"
                "<br>Current: %{customdata[0]:,.2f} Crore"
                "<br>Previous: %{customdata[1]:,.2f} Crore<extra></extra>"
            ),
        )
    )
    figure.update_layout(
        title={"text": "SMA and NPL balance movement", "x": 0.02},
        xaxis_title="Change · BDT Crore",
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=270,
    )
    figure.add_vline(x=0, line_color=GRID, line_width=1)
    return figure


def _npl_trend_figure(rows: pd.DataFrame, scope: str) -> go.Figure:
    figure = go.Figure(
        go.Scatter(
            x=rows["report_date"],
            y=rows["npl_ratio"] * 100,
            mode="lines+markers",
            name=scope,
            line={"color": ACCENTS["teal"], "width": 3},
            marker={"size": 6},
            hovertemplate="%{x|%d %b %Y}<br>NPL: %{y:.2f}%<extra></extra>",
        )
    )
    figure.add_hline(
        y=THRESHOLDS["npl_good_max"] * 100,
        line_color=ACCENTS["gold"],
        line_dash="dash",
        annotation_text="5% good threshold",
        annotation_font_color=MUTED,
    )
    figure.update_layout(
        title={"text": f"NPL trend · last {len(rows)} available dates", "x": 0.02},
        xaxis_title=None,
        yaxis_title="NPL %",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
        showlegend=False,
    )
    return figure


def _scope_comparison_figure(
    tables: dict[str, pd.DataFrame],
    report_date: date,
) -> go.Figure:
    values = []
    for segment_type in _TYPE_ORDER:
        metric = npl_ratio(tables, segment_type, report_date)
        values.append(
            {
                "type": segment_type,
                "npl": metric.value * 100,
            }
        )
    figure = go.Figure(
        go.Bar(
            x=[item["npl"] for item in values],
            y=[item["type"] for item in values],
            orientation="h",
            marker={
                "color": [COLORS[item["type"]] for item in values],
                "cornerradius": 5,
            },
            text=[f'{item["npl"]:.2f}%' for item in values],
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>NPL: %{x:.2f}%<extra></extra>",
        )
    )
    figure.update_layout(
        title={"text": "NPL comparison by type", "x": 0.02},
        xaxis_title="NPL %",
        yaxis_title=None,
        margin={"l": 8, "r": 36, "t": 55, "b": 8},
        height=230,
    )
    return figure


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
available_dates = sorted(
    date_value
    for date_value in list_dates()
    if date_value <= selected_date
)[-30:]
if not available_dates:
    raise ValueError(f"No available transaction dates at or before {selected_date}.")
range_dates = available_dates + ([compare_date] if compare_date else [])
tables = to_tidy_tables(
    get_range(min(range_dates), max(range_dates), scope), scope
)
class_rows = quality_class_rows(tables, selected_date, scope)
npl = npl_ratio(tables, scope, selected_date, compare_date)
classified = classified_amount(tables, scope, selected_date, compare_date)
sma = sma_ratio(tables, scope, selected_date, compare_date)
npl_trend_rows = npl_trend(tables, available_dates, scope)

kpi_card(
    "Non-performing loans",
    npl.formatted,
    delta=npl.delta,
    compare_label=(f"vs {compare_date:%d %b %Y}" if compare_date else None),
    status=npl.status,
    sparkline=npl_trend_rows["npl_ratio"].tolist(),
    badge_label="NPL = (SS + DF + BL) / Total Loans",
)
classified_column, sma_column = st.columns(2)
with classified_column:
    st.metric(
        "Classified amount",
        classified.formatted,
        classified.delta.formatted if classified.delta else None,
    )
with sma_column:
    sma_amount = float(
        class_rows.loc[class_rows["metric"].eq("Special mention"), "value"].sum()
    )
    st.metric("SMA watchlist", f"{sma_amount:,.2f} Crore")
    st.caption(f"{sma.formatted} of scope loans")

section_header("Classification profile", "Balances in BDT Crore")
classification_column, bullet_column = st.columns([1.1, 1])
with classification_column:
    st.plotly_chart(
        _classification_figure(class_rows, scope),
        width="stretch",
        alt=f"Loan classification profile for {scope}",
        config={"displayModeBar": False},
    )
with bullet_column:
    st.plotly_chart(
        _npl_bullet(npl.value * 100),
        width="stretch",
        alt=f"NPL ratio compared with 5% and 10% thresholds for {scope}",
        config={"displayModeBar": False},
    )

section_header("Problem loan components", "NPL is recomputed from SS, DF and BL")
st.plotly_chart(
    _classified_components(class_rows, scope),
    width="stretch",
    alt=f"Substandard, doubtful and bad/loss balances for {scope}",
    config={"displayModeBar": False},
)

if compare_date is not None:
    section_header(
        "Classification movement",
        f"{compare_date:%d %b %Y} to {selected_date:%d %b %Y}",
    )
    movement_rows = classification_movement(
        tables,
        selected_date,
        compare_date,
        scope,
    )
    st.plotly_chart(
        _movement_figure(movement_rows),
        width="stretch",
        alt="Net movement in SMA and aggregate NPL balances",
        config={"displayModeBar": False},
    )
    st.caption(
        "Aggregate snapshots show net balance movement only; account-level "
        "SMA-to-NPL migration cannot be identified from this table."
    )
else:
    st.info("A comparison date is required to show classification movement.")

section_header(
    "NPL trend",
    "Last 30 available transaction dates; missing days are omitted",
)
if npl_trend_rows.empty:
    st.info("No NPL history is available for this scope.")
else:
    st.plotly_chart(
        _npl_trend_figure(npl_trend_rows, scope),
        width="stretch",
        alt=f"NPL ratio over {len(npl_trend_rows)} available dates for {scope}",
        config={"displayModeBar": False},
    )

if scope == "All":
    section_header(
        "Conventional vs Islamic",
        "NPL is independently recomputed per type",
    )
    st.plotly_chart(
        _scope_comparison_figure(tables, selected_date),
        width="stretch",
        alt="Conventional and Islamic NPL ratios",
        config={"displayModeBar": False},
    )

loan_total_rows = tables["kpi_totals"].loc[
    pd.to_datetime(tables["kpi_totals"]["report_date"]).dt.date.eq(selected_date)
    & tables["kpi_totals"]["type"].isin(
        _TYPE_ORDER if scope == "All" else (scope,)
    )
    & tables["kpi_totals"]["metric"].eq("Loans")
]
scope_loan_total = float(loan_total_rows["value"].sum())
class_total = float(class_rows["value"].sum())
if abs(class_total - scope_loan_total) > TOLERANCE:
    st.warning(
        f"Classification balances differ from scope loans by "
        f"{class_total - scope_loan_total:,.2f} Crore."
    )

st.caption(
    "NPL = (SS+DF+BL) / Total Loans, calculated: the table has no NPL column."
)
