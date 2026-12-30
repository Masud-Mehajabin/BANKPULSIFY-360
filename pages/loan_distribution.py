"""Loans & Advances distribution views."""

import pandas as pd
import streamlit as st

from src.deposit_distribution import VIEW_MATURITY
from src.distribution_view import render_distribution_page
from src.filters import get_date, get_scope, nav_query_params
from src.loan_distribution import (
    VIEW_LOAN_CLASS,
    VIEW_LOAN_DIVISION,
    VIEW_LOAN_MATURITY,
    VIEW_LOAN_NATURE,
    VIEW_LOAN_SEGMENT,
    build_loan_class_distribution,
    build_loan_division_distribution,
    build_loan_maturity_distribution,
    build_loan_nature_distribution,
    build_loan_segment_distribution,
)
from src.repository import get_row
from src.tables import to_tidy_tables
from src.theme import ACCENTS

_VIEWS = (
    (VIEW_LOAN_NATURE, "nature"),
    (VIEW_LOAN_SEGMENT, "segment"),
    (VIEW_LOAN_DIVISION, "division"),
    (VIEW_LOAN_CLASS, "classification"),
    (VIEW_LOAN_MATURITY, "maturity"),
)


def _view_switch(active: str) -> None:
    for view_name, suffix in _VIEWS:
        key = f"loan_view_{suffix}"
        if view_name == active:
            st.button(
                view_name,
                key=key,
                type="primary",
                disabled=True,
                width="content",
            )
        elif st.button(view_name, key=key, width="content"):
            st.switch_page(
                st.session_state["loan_distribution_pages"][view_name],
                # Bound date widgets retain their own values across pages.
                query_params={
                    key: value for key, value in nav_query_params().items()
                    if key not in {"date", "compare_date"}
                },
            )


selected_date = get_date()
scope = get_scope()
view = st.session_state.get("loan_distribution_view", VIEW_LOAN_NATURE)
view_index = next(index for index, (name, _) in enumerate(_VIEWS) if name == view)
pages = st.session_state["loan_distribution_pages"]

st.page_link(
    pages[_VIEWS[view_index - 1][0]]
    if view_index > 0
    else st.session_state["distribution_pages"][VIEW_MATURITY],
    label="Back",
    icon=":material/arrow_back:",
    query_params=nav_query_params(),
)

tables = to_tidy_tables(pd.DataFrame([get_row(selected_date, scope)]), scope)
if view == VIEW_LOAN_NATURE:
    distribution = build_loan_nature_distribution(tables, selected_date, scope)
    heading = "Loan categories"
    note = "Share of in-scope Total Loans"
    chart_title = "By Loan Nature"
    accent = ACCENTS["teal"]
elif view == VIEW_LOAN_SEGMENT:
    distribution = build_loan_segment_distribution(tables, selected_date, scope)
    heading = "Business segments"
    note = "Share of in-scope Total Loans"
    chart_title = "By Business Segment"
    accent = ACCENTS["violet"]
elif view == VIEW_LOAN_DIVISION:
    distribution = build_loan_division_distribution(tables, selected_date, scope)
    heading = "Loan divisions"
    note = "Share of reported division total"
    chart_title = "By Division"
    accent = ACCENTS["teal"]
elif view == VIEW_LOAN_CLASS:
    distribution = build_loan_class_distribution(tables, selected_date, scope)
    heading = "Loan classification"
    note = "Share of reported classification total"
    chart_title = "By Classification"
    accent = ACCENTS["violet"]
else:
    distribution = build_loan_maturity_distribution(tables, selected_date, scope)
    heading = "Loan maturity buckets"
    note = "Share of reported maturity bucket total"
    chart_title = "By Maturity"
    accent = ACCENTS["teal"]

labels = [label for label in distribution.table["Particulars"] if label != "Total"]
chart_labels = distribution.table.loc[
    distribution.table["Kind"].eq("item"), "Particulars"
].tolist()
next_page = pages[_VIEWS[view_index + 1][0]] if view_index + 1 < len(_VIEWS) else None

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
    total_label="Total Loans",
    file_prefix="loan_distribution",
    render_switch=lambda: _view_switch(view),
    next_page=next_page,
    wide_switch=True,
)
