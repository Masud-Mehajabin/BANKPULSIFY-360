"""Bank-wide non-funded facilities and credit-card exposure."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.components import insight_card, kpi_card, section_header
from src.filters import get_compare_date, get_date, get_scope
from src.repository import get_row
from src.tables import to_tidy_tables
from src.theme import ACCENTS, TEXT
from src.tidy_lookup import amount_delta, tidy_amount

_BANK_WIDE_BADGE = "Bank-wide (not split)"
_PERIODS = ("Last Day", "This Month", "This Year")
_SERVICES = (
    "Letter of credit",
    "Acceptance",
    "Bank guarantee",
    "Foreign export",
    "Local export",
)
_CARD_METRICS = (("Credit cards total", "Total"), ("Local cards", "Local"), ("Foreign cards", "Foreign"))
_PERIOD_COLORS = {
    "Last Day": ACCENTS["violet"],
    "This Month": ACCENTS["gold"],
    "This Year": ACCENTS["teal"],
}


def _service_frame(tables: dict[str, pd.DataFrame], report_date: date) -> pd.DataFrame:
    rows = []
    for service in _SERVICES:
        row = {"service": service}
        for period in _PERIODS:
            row[period] = tidy_amount(
                tables, "nonfunded", report_date, service=service, period=period
            )
        rows.append(row)
    return pd.DataFrame(rows)


def _total(tables: dict[str, pd.DataFrame], report_date: date, period: str) -> float:
    value = tidy_amount(tables, "nonfunded", report_date, service="Total", period=period)
    if value is None:
        raise ValueError(f"No non-funded total for {period} on {report_date}.")
    return value


def _grouped_bar(frame: pd.DataFrame) -> go.Figure:
    figure = go.Figure()
    for period in _PERIODS:
        figure.add_trace(
            go.Bar(
                x=frame["service"],
                y=frame[period],
                name=period,
                marker={"color": _PERIOD_COLORS[period], "cornerradius": 5},
                hovertemplate="<b>%{x}</b><br>%{y:,.2f} Crore"
                f"<extra>{period}</extra>",
            )
        )
    figure.update_layout(
        title={"text": "Non-funded by service and period", "x": 0.02, "xanchor": "left"},
        barmode="group",
        legend={"orientation": "h", "y": 1.12, "x": 1, "xanchor": "right"},
        yaxis_title="BDT Crore",
        xaxis_title=None,
        margin={"l": 8, "r": 8, "t": 65, "b": 8},
        height=370,
    )
    return figure


def _mix_donut(frame: pd.DataFrame) -> go.Figure:
    values = frame["This Year"].fillna(0)
    figure = go.Figure(
        go.Pie(
            labels=frame["service"],
            values=values,
            hole=0.68,
            sort=False,
            marker={
                "colors": [
                    ACCENTS["teal"],
                    ACCENTS["violet"],
                    ACCENTS["gold"],
                    ACCENTS["red"],
                    ACCENTS["green"],
                ],
                "line": {"color": "#0F172A", "width": 3},
            },
            textinfo="label+percent",
            textfont={"color": TEXT, "size": 11},
            hovertemplate="<b>%{label}</b><br>%{value:,.2f} Crore<br>%{percent}<extra></extra>",
        )
    )
    figure.update_layout(
        title={"text": "This year service mix", "x": 0.03, "xanchor": "left"},
        showlegend=False,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=370,
    )
    return figure


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
if scope != "All":
    st.info("Non-funded facilities and cards are not reported by banking type.")
    section_header("Non-funded totals")
    for column, period in zip(st.columns(3), _PERIODS):
        with column:
            kpi_card(f"Total non-funded · {period}", "N/A")
    section_header("Credit cards")
    for column, (title, _) in zip(st.columns(3), _CARD_METRICS):
        with column:
            kpi_card(title, "N/A")
    st.stop()

rows = [get_row(selected_date, scope)]
if compare_date is not None:
    rows.append(get_row(compare_date, scope))
tables = to_tidy_tables(pd.DataFrame(rows), scope)
compare_label = f"Compared with {compare_date:%d %b %Y}" if compare_date else None

insight_card(
    "Non-funded facilities and credit cards are reported bank-wide. "
    "The scope filter does not apply to this page.",
    title="Scope",
)

section_header("Non-funded totals", "Amounts in BDT Crore")
total_columns = st.columns(3)
for column, period in zip(total_columns, _PERIODS):
    value = _total(tables, selected_date, period)
    change = None
    if compare_date is not None:
        change = amount_delta(value, _total(tables, compare_date, period))
    with column:
        kpi_card(
            f"Total non-funded · {period}",
            f"{value:,.2f}",
            change,
            compare_label,
            badge_label=_BANK_WIDE_BADGE,
        )

section_header("Credit cards", "Amounts in BDT Crore")
card_columns = st.columns(3)
for column, (title, metric) in zip(card_columns, _CARD_METRICS):
    value = tidy_amount(tables, "cards", selected_date, metric=metric)
    if value is None:
        raise ValueError(f"No credit-card value for {metric!r} on {selected_date}.")
    change = None
    if compare_date is not None:
        previous = tidy_amount(tables, "cards", compare_date, metric=metric)
        change = amount_delta(value, previous)
    with column:
        kpi_card(
            title,
            f"{value:,.2f}",
            change,
            compare_label,
            badge_label=_BANK_WIDE_BADGE,
        )

service_frame = _service_frame(tables, selected_date)
left_chart, right_chart = st.columns([3, 2])
with left_chart:
    st.plotly_chart(
        _grouped_bar(service_frame),
        width="stretch",
        alt="Grouped bar chart of non-funded services by period",
        config={"displayModeBar": False},
    )
with right_chart:
    st.plotly_chart(
        _mix_donut(service_frame),
        width="stretch",
        alt="Donut chart of this year's non-funded service mix",
        config={"displayModeBar": False},
    )

section_header("Regional split", "Dhaka and Chattogram")
st.info(
    "Not available in BI_MASTER_DATA: the source has no regional split for "
    "non-funded facilities, so no Dhaka or Chattogram figures are shown.",
    icon=":material/info:",
)
