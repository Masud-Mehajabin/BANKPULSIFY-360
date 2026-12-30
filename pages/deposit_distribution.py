"""Deposit distribution views."""

import pandas as pd
import streamlit as st

from src.deposit_distribution import (
    VIEW_MATURITY,
    VIEW_NATURE,
    VIEW_SEGMENT,
    build_maturity_distribution,
    build_nature_distribution,
    build_segment_distribution,
)
from src.deposit_pie import render_maturity_pie, render_nature_pie, render_segment_pie
import src.distribution_view as distribution_view
from src.distribution_view import render_distribution_page
from src.filters import get_date, get_scope, nav_query_params
from src.loan_distribution import VIEW_LOAN_NATURE
from src.repository import get_row
from src.tables import to_tidy_tables
from src.theme import ACCENTS

_CARD_ROWS = (
    ("Current", "Savings", "SND", "Total CASA"),
    ("FDR", "Scheme", "Positive Balance (Loans & Credit Card)", "Other Deposit"),
)
_VIEWS = (
    (VIEW_NATURE, "Nature Wise Deposit", "nature"),
    (VIEW_SEGMENT, "Business Segment Wise Deposit", "segment"),
    (VIEW_MATURITY, VIEW_MATURITY, "maturity"),
)


def _view_switch(active: str) -> None:
    with st.container(
        horizontal=True,
        wrap=True,
        vertical_alignment="center",
        gap="small",
        width="content",
        key="dist_view_switch",
    ):
        for view_name, label, suffix in _VIEWS:
            if st.button(
                label,
                key=f"dist_view_{suffix}",
                type="primary" if active == view_name else "secondary",
                disabled=active == view_name,
                width="content",
            ):
                st.switch_page(
                    st.session_state["distribution_pages"][view_name],
                    query_params={
                        key: value for key, value in nav_query_params().items()
                        if key not in {"date", "compare_date"}
                    },
                )


selected_date = get_date()
scope = get_scope()
view = st.session_state.get("distribution_view", VIEW_NATURE)

st.page_link(
    st.session_state["distribution_pages"][VIEW_SEGMENT]
    if view == VIEW_MATURITY
    else st.session_state["distribution_pages"][VIEW_NATURE]
    if view == VIEW_SEGMENT
    else "pages/home.py",
    label="Back",
    icon=":material/arrow_back:",
    query_params=nav_query_params(),
)

tables = to_tidy_tables(pd.DataFrame([get_row(selected_date, scope)]), scope)
if view == VIEW_NATURE:
    distribution = build_nature_distribution(tables, selected_date, scope)
    labels = [label for row in _CARD_ROWS for label in row]
    chart_labels = [label for label in labels if label != "Total CASA"]
    heading = "Deposit categories"
    note = "Current + Savings + SND = Total CASA"
    chart_title = "By Deposit Type"
    accent = ACCENTS["teal"]
    next_page = st.session_state["distribution_pages"][VIEW_SEGMENT]
    render_pie = render_nature_pie
elif view == VIEW_SEGMENT:
    distribution = build_segment_distribution(tables, selected_date, scope)
    labels = distribution.table.loc[
        distribution.table["Kind"].isin(("item", "subtotal")), "Particulars"
    ].tolist()
    chart_labels = labels
    heading = "Business segments"
    note = "Segments: share of Total Deposit · Corporate units: share of Corporate"
    chart_title = "By Business Segment"
    accent = ACCENTS["violet"]
    next_page = st.session_state["distribution_pages"][VIEW_MATURITY]
    render_pie = render_segment_pie
else:
    distribution = build_maturity_distribution(tables, selected_date, scope)
    labels = [label for label in distribution.table["Particulars"] if label != "Total"]
    chart_labels = labels
    heading = "Deposit maturity buckets"
    note = "Share of reported maturity bucket total"
    chart_title = "By Maturity"
    accent = ACCENTS["teal"]
    next_page = st.session_state["loan_distribution_pages"][VIEW_LOAN_NATURE]
    render_pie = render_maturity_pie

render_distribution_page(
    distribution=distribution,
    scope=scope,
    selected_date=selected_date,
    labels=labels,
    chart_labels=chart_labels,
    accent=accent,
    heading=heading,
    note=note,
    chart_title=chart_title,
    total_label="FDR + Scheme" if view == VIEW_MATURITY else "Total Deposit",
    file_prefix="deposit_distribution",
    render_switch=lambda: _view_switch(view),
    next_page=next_page,
    custom_content=(
        lambda: render_pie(
            distribution,
            scope,
            selected_date,
            getattr(distribution_view, "_distribution_chart")(
                distribution, chart_labels, accent
            ),
        )
    ),
)
