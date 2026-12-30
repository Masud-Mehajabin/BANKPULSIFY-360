"""Scope-aware trends over the available transaction dates in a chosen range."""

from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.asset_quality import npl_trend
from src.components import section_header
from src.filters import get_date, get_scope
from src.metrics import casa_ratio, net_spread
from src.repository import (
    get_range,
    list_dates,
    month_start_date,
    year_start_date,
)
from src.tables import to_tidy_tables
from src.theme import ACCENTS
from src.tidy_lookup import scoped_total

_RANGES = (
    "Last 7 days",
    "Last 30 days",
    "Last 90 days",
    "Month to date",
    "Year to date",
    "Custom",
)
_RANGE_OFFSETS = {"Last 7 days": 6, "Last 30 days": 29, "Last 90 days": 89}


def _range_start(choice: str, selected: date) -> date:
    if choice in _RANGE_OFFSETS:
        return selected - timedelta(days=_RANGE_OFFSETS[choice])
    if choice == "Month to date":
        return month_start_date(selected) or selected
    if choice == "Year to date":
        return year_start_date(selected) or selected
    raise ValueError(f"Unsupported range: {choice!r}")


def _series(history: pd.DataFrame, scope: str) -> pd.DataFrame:
    tables = to_tidy_tables(history, scope)
    dates = sorted(
        pd.to_datetime(tables["kpi_totals"]["report_date"]).dt.date.unique()
    )
    npl = npl_trend(tables, dates, scope).set_index("report_date")["npl_ratio"]
    rows = []
    for report_date in dates:
        deposits = scoped_total(tables, scope, report_date, "Deposits")
        loans = scoped_total(tables, scope, report_date, "Loans")
        rows.append(
            {
                "Date": pd.Timestamp(report_date),
                "Deposits": deposits,
                "Loans": loans,
                "AD ratio (%)": (loans / deposits * 100) if deposits else 0.0,
                "NPL (%)": float(npl.get(pd.Timestamp(report_date), float("nan"))) * 100,
                "CASA (%)": casa_ratio(tables, scope, report_date).value * 100,
                "Net spread (%)": net_spread(tables, scope, report_date).value * 100,
            }
        )
    return pd.DataFrame(rows)


def _line_figure(frame: pd.DataFrame, columns: list[str], title: str, unit: str) -> go.Figure:
    colors = [ACCENTS["teal"], ACCENTS["gold"], ACCENTS["violet"], ACCENTS["red"]]
    figure = go.Figure()
    for index, column in enumerate(columns):
        figure.add_trace(
            go.Scatter(
                x=frame["Date"],
                y=frame[column],
                name=column,
                mode="lines+markers",
                line={"color": colors[index % len(colors)], "width": 3},
                hovertemplate=f"%{{x|%d %b %Y}}<br>%{{y:,.2f}} {unit}"
                f"<extra>{column}</extra>",
            )
        )
    figure.update_layout(
        title={"text": title, "x": 0.02, "xanchor": "left"},
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=340,
        yaxis_title=unit,
        xaxis_title=None,
    )
    return figure


def _change_table(series: pd.DataFrame) -> pd.DataFrame:
    metrics = [column for column in series.columns if column != "Date"]
    latest = series.iloc[-1]
    rows = []
    for metric in metrics:
        row = {
            "Metric": metric,
            "Selected date": latest[metric],
            "Range start": series[metric].iloc[0],
        }
        row["Change since range start"] = latest[metric] - series[metric].iloc[0]
        if len(series) > 1:
            row["Previous available date"] = series[metric].iloc[-2]
            row["Change vs previous date"] = latest[metric] - series[metric].iloc[-2]
        rows.append(row)
    return pd.DataFrame(rows).round(2)


def _comparison_table(series: pd.DataFrame, first: date, second: date) -> pd.DataFrame:
    left = series.loc[series["Date"].dt.date.eq(first)].iloc[0]
    right = series.loc[series["Date"].dt.date.eq(second)].iloc[0]
    metrics = [column for column in series.columns if column != "Date"]
    return pd.DataFrame(
        [
            {
                "Metric": metric,
                f"{first:%d %b %Y}": left[metric],
                f"{second:%d %b %Y}": right[metric],
                "Difference": right[metric] - left[metric],
            }
            for metric in metrics
        ]
    ).round(2)


selected_date = get_date()
scope = get_scope()
available = list_dates()
section_header("Trend range", "Only dates present in BI_MASTER_DATA are shown")
range_choice = st.segmented_control(
    "Range",
    _RANGES,
    default="Last 30 days",
    key="trend_range",
    label_visibility="collapsed",
)
if range_choice == "Custom":
    earliest, latest = min(available), max(available)
    custom = st.date_input(
        "Custom range",
        value=(max(earliest, selected_date - timedelta(days=29)), selected_date),
        min_value=earliest,
        max_value=latest,
    )
    if not isinstance(custom, tuple) or len(custom) != 2:
        st.info("Select both a start and an end date to draw the trend.")
        st.stop()
    start, end = custom
else:
    start, end = _range_start(range_choice or "Last 30 days", selected_date), selected_date

history = get_range(start, end, scope)
if history.empty:
    st.info(f"No transaction dates exist between {start:%d %b %Y} and {end:%d %b %Y}.")
    st.stop()

series = _series(history, scope)
if len(series) < 2:
    st.info(
        "Trend lines need at least two transaction dates in this range. "
        "Only the selected date is available, so the table below shows it alone."
    )

section_header("Amounts", "BDT Crore")
if len(series) > 1:
    left_chart, right_chart = st.columns(2)
    with left_chart:
        st.plotly_chart(
            _line_figure(series, ["Deposits", "Loans"], "Deposits and loans", "BDT Crore"),
            width="stretch",
            alt="Line chart of deposits and loans over the selected range",
            config={"displayModeBar": False},
        )
    with right_chart:
        st.plotly_chart(
            _line_figure(
                series,
                ["AD ratio (%)", "NPL (%)", "CASA (%)", "Net spread (%)"],
                "Ratios over the range",
                "%",
            ),
            width="stretch",
            alt="Line chart of AD, NPL, CASA and net spread ratios over the range",
            config={"displayModeBar": False},
        )

section_header("Change summary", "Selected date against previous date and range start")
st.dataframe(_change_table(series), hide_index=True, width="stretch")

section_header("Date comparison", "Pick any two transaction dates in the range")
range_dates = [pd.Timestamp(value).date() for value in series["Date"]]
first_col, second_col = st.columns(2)
with first_col:
    first = st.selectbox("First date", range_dates, index=0, format_func=lambda d: f"{d:%d %b %Y}")
with second_col:
    second = st.selectbox(
        "Second date",
        range_dates,
        index=len(range_dates) - 1,
        format_func=lambda d: f"{d:%d %b %Y}",
    )
st.dataframe(_comparison_table(series, first, second), hide_index=True, width="stretch")
