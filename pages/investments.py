"""Bank-wide investments and securities funding position."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.components import insight_card, kpi_card, section_header
from src.filters import get_compare_date, get_date, get_scope
from src.maturity import funding_period_value
from src.repository import get_row
from src.tables import to_tidy_tables
from src.theme import ACCENTS
from src.tidy_lookup import amount_delta

_BANK_WIDE_BADGE = "Bank-wide (not split)"
_ITEMS = (
    ("Government bond", "Government bond"),
    ("Placement share", "Placement share"),
    ("Preference share", "Preference share"),
    ("Borrowing share", "Borrowing share"),
)
_COMPARISONS = (
    ("Last Day", "vs last day"),
    ("This Month", "vs month start"),
    ("Last Month", "vs last month"),
)


def _position_frame(tables: dict, report_date) -> pd.DataFrame:
    rows = []
    for label, metric in _ITEMS:
        row = {"Item": label, "Current": funding_period_value(tables, report_date, metric, "Current")}
        for period, _ in _COMPARISONS:
            row[period] = funding_period_value(tables, report_date, metric, period)
        rows.append(row)
    return pd.DataFrame(rows)


def _balance_chart(frame: pd.DataFrame) -> go.Figure:
    figure = go.Figure(
        go.Bar(
            x=frame["Item"],
            y=frame["Current"].fillna(0),
            marker={"color": ACCENTS["teal"], "cornerradius": 5},
            hovertemplate="<b>%{x}</b><br>%{y:,.2f} Crore<extra></extra>",
        )
    )
    figure.update_layout(
        title={"text": "Current funding balances", "x": 0.02, "xanchor": "left"},
        yaxis_title="BDT Crore",
        xaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=340,
    )
    return figure


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
if scope != "All":
    st.info("Funding balances are not reported by banking type.")
    section_header("Funding position")
    for column, (title, _) in zip(st.columns(len(_ITEMS)), _ITEMS):
        with column:
            kpi_card(title, "N/A")
    st.stop()

rows = [get_row(selected_date, scope)]
if compare_date is not None:
    rows.append(get_row(compare_date, scope))
tables = to_tidy_tables(pd.DataFrame(rows), scope)

insight_card(
    "Funding balances are reported bank-wide. The scope filter does not apply "
    "to this page.",
    title="Scope",
)

position = _position_frame(tables, selected_date)
section_header("Funding position", "Amounts in BDT Crore")
cards = st.columns(len(_ITEMS))
for column, record in zip(cards, position.to_dict("records")):
    label = record["Item"]
    current = record["Current"]
    if current is None:
        raise ValueError(f"No current balance for {label} on {selected_date}.")
    comparison_period, comparison_text = next(
        (period, text)
        for period, text in _COMPARISONS
        if record[period] is not None
    )
    with column:
        kpi_card(
            label,
            f"{current:,.2f}",
            amount_delta(current, record[comparison_period]),
            comparison_text,
            badge_label=_BANK_WIDE_BADGE,
        )

left_chart, right_chart = st.columns([3, 2])
with left_chart:
    st.plotly_chart(
        _balance_chart(position),
        width="stretch",
        alt="Bar chart of current bank-wide funding balances",
        config={"displayModeBar": False},
    )
with right_chart:
    section_header("Balances by period", "Blank means the source has no value")
    st.dataframe(position, hide_index=True, width="stretch")

section_header("Geographic distribution", "Dhaka and Chattogram")
st.info(
    "Not available in BI_MASTER_DATA: the source has no regional split for "
    "investments or securities, so the map is not shown.",
    icon=":material/info:",
)
