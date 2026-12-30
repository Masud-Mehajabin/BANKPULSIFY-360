"""Streamlit entry point for Meghna Bank's daily BI dashboard."""

from datetime import datetime, timedelta
from html import escape

import streamlit as st

from config import get_settings
from src.components import render_animated_title, render_app_sidebar
from src.db import OracleConnectionError, OracleQueryError
from src.deposit_distribution import VIEW_MATURITY, VIEW_NATURE, VIEW_SEGMENT
from src.filters import get_compare_date, get_date, get_scope, sidebar_filters
from src.loan_distribution import (
    VIEW_LOAN_CLASS,
    VIEW_LOAN_DIVISION,
    VIEW_LOAN_MATURITY,
    VIEW_LOAN_NATURE,
    VIEW_LOAN_SEGMENT,
)
from src.repository import (
    SchemaValidationError,
    get_range,
    list_dates,
)
from src.theme import apply_theme
from src.top_nav import render_top_nav
from src.validator import validate_data

st.set_page_config(
    page_title="Meghna Bank PLC | Daily BI",
    layout="wide",
)

apply_theme()

overview_page = st.Page(
    "pages/home.py",
    title="EXECUTIVE OVERVIEW",
    icon=":material/dashboard:",
    default=True,
)
nature_distribution_page = st.Page(
    "pages/deposit_distribution.py",
    title="DEPOSIT DISTRIBUTION",
    url_path="deposit_distribution",
    icon=":material/pie_chart:",
)
segment_distribution_page = st.Page(
    "pages/deposit_distribution.py",
    title=VIEW_SEGMENT,
    url_path="deposit_distribution_segment",
    icon=":material/donut_large:",
)
maturity_distribution_page = st.Page(
    "pages/deposit_distribution.py",
    title=VIEW_MATURITY,
    url_path="deposit_distribution_maturity",
    icon=":material/schedule:",
)
deposits_page = st.Page(
    "pages/deposits.py",
    title="Deposits",
    icon=":material/savings:",
)
loans_page = st.Page(
    "pages/loan_distribution.py",
    title="Loans & Advances",
    url_path="loans",
    icon=":material/account_balance:",
)
loan_segment_page = st.Page(
    "pages/loan_distribution.py",
    title=VIEW_LOAN_SEGMENT,
    url_path="loans_segment",
    icon=":material/donut_large:",
)
loan_division_page = st.Page(
    "pages/loan_distribution.py",
    title=VIEW_LOAN_DIVISION,
    url_path="loans_division",
    icon=":material/account_tree:",
)
loan_class_page = st.Page(
    "pages/loan_distribution.py",
    title=VIEW_LOAN_CLASS,
    url_path="loans_classification",
    icon=":material/category:",
)
loan_maturity_page = st.Page(
    "pages/loan_distribution.py",
    title=VIEW_LOAN_MATURITY,
    url_path="loans_maturity",
    icon=":material/schedule:",
)
loan_analysis_page = st.Page(
    "pages/loan_analysis.py",
    title="Loan Analysis",
    url_path="loan_analysis",
    icon=":material/query_stats:",
)
asset_quality_page = st.Page(
    "pages/asset_quality.py",
    title="Asset Quality",
    icon=":material/health_and_safety:",
)
maturity_liquidity_page = st.Page(
    "pages/maturity_liquidity.py",
    title="Maturity & Liquidity",
    icon=":material/waterfall_chart:",
)
non_funded_page = st.Page(
    "pages/non_funded.py",
    title="Non-Funded & Cards",
    icon=":material/receipt_long:",
)
investments_page = st.Page(
    "pages/investments.py",
    title="Investments & Securities",
    icon=":material/real_estate_agent:",
)
trends_page = st.Page(
    "pages/trends.py",
    title="Trends",
    icon=":material/show_chart:",
)
export_page = st.Page(
    "pages/export.py",
    title="Export",
    icon=":material/download:",
)
data_quality_page = st.Page(
    "pages/data_quality.py",
    title="Data quality",
    icon=":material/fact_check:",
)

nav_entries = [
    overview_page,
    deposits_page,
    nature_distribution_page,
    loans_page,
    loan_analysis_page,
    asset_quality_page,
    maturity_liquidity_page,
    non_funded_page,
    investments_page,
    trends_page,
    export_page,
    data_quality_page,
]
loan_distribution_pages = {
    VIEW_LOAN_NATURE: loans_page,
    VIEW_LOAN_SEGMENT: loan_segment_page,
    VIEW_LOAN_DIVISION: loan_division_page,
    VIEW_LOAN_CLASS: loan_class_page,
    VIEW_LOAN_MATURITY: loan_maturity_page,
}
all_pages = [
    *nav_entries,
    segment_distribution_page,
    maturity_distribution_page,
    *list(loan_distribution_pages.values())[1:],
]
page = st.navigation(all_pages, position="hidden")
is_distribution_page = page.url_path.startswith("deposit_distribution")
is_loan_distribution_page = page.url_path in {
    loan_page.url_path for loan_page in loan_distribution_pages.values()
}
st.session_state["animated_page_title"] = (
    "Deposit Distribution" if is_distribution_page
    else "Loans & Advances" if is_loan_distribution_page
    else "Deposit Portfolio" if page is deposits_page
    else page.title
)
st.session_state["distribution_pages"] = {
    VIEW_NATURE: nature_distribution_page,
    VIEW_SEGMENT: segment_distribution_page,
    VIEW_MATURITY: maturity_distribution_page,
}
st.session_state["distribution_view"] = next(
    (name for name, deposit_page in st.session_state["distribution_pages"].items()
     if page.url_path == deposit_page.url_path),
    VIEW_NATURE,
)
st.session_state["loan_distribution_view"] = next(
    (name for name, loan_page in loan_distribution_pages.items()
     if page.url_path == loan_page.url_path),
    VIEW_LOAN_NATURE,
)
st.session_state["loan_distribution_pages"] = loan_distribution_pages

try:
    with st.spinner("Connecting to the data source and loading transaction dates..."):
        sidebar_filters()
    render_top_nav(
        nav_entries,
        nature_distribution_page if is_distribution_page
        else loans_page if is_loan_distribution_page
        else page,
    )
    selected_date = get_date()
    scope = get_scope()
    available_dates = list_dates()
    compare_date = get_compare_date()
    with st.spinner("Loading selected date and checking data quality..."):
        history = get_range(
            selected_date - timedelta(days=29),
            selected_date,
            scope,
        )
        selected_rows = history.loc[
            history["transaction_date"].dt.date.eq(selected_date)
        ]
        if selected_rows.empty:
            raise SchemaValidationError(
                "The data source did not return BI_MASTER_DATA for the selected "
                f"date ({selected_date.isoformat()}) in its history range."
            )
        selected_row = selected_rows.iloc[-1].copy()
        st.session_state["latest_date"] = available_dates[0]
    validation_report = validate_data(
        selected_row,
        selected_date,
        history=history,
        available_dates=available_dates,
        scope=scope,
    )
    st.session_state["validation_report"] = validation_report
    last_refresh = st.session_state.setdefault(
        "last_refresh_at",
        datetime.now().astimezone(),
    )
    render_app_sidebar(
        get_settings().data_source,
        last_refresh,
    )
    render_animated_title(compact=page is not overview_page)
    if (
        page is not deposits_page
        and page is not loan_analysis_page
        and not is_distribution_page
        and not is_loan_distribution_page
    ):
        st.html(
            '<div class="dist-meta">'
            f'<span class="mb-badge teal">Selected parameter: {escape(scope)}</span>'
            '<span class="dist-asof" style="color:#93a1b5;font-size:0.68rem;">'
            f"As on {selected_date:%d %b %Y}</span></div>"
        )
    page.run()
except (OracleConnectionError, OracleQueryError, SchemaValidationError) as exc:
    st.error(str(exc), icon=":material/error:")
    st.stop()
