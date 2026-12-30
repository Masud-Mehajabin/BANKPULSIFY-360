"""Shared date, comparison, and scope filters for every application page."""

import calendar
from datetime import date

import pandas as pd
import streamlit as st

from config import SCOPES, get_settings
from src.repository import SchemaValidationError, get_available_dates
from src.components import date_chip
from src.db import OracleConnectionError, OracleQueryError

COMPARE_OPTIONS = {
    "prev": "Previous day",
    "month_start": "Month start",
    "last_month": "Same day last month",
    "year_start": "Year start",
    "custom": "Custom",
}


def _as_date(value: object) -> date:
    return pd.Timestamp(value).date()


def _resolve_comparison_date(
    selected_date: date,
    comparison: str,
    available_dates: list[date],
    custom_date: date | None = None,
) -> date | None:
    """Resolve comparison modes against reporting dates that actually exist."""

    earlier_dates = [value for value in available_dates if value < selected_date]
    if comparison == "custom":
        return custom_date
    if not earlier_dates:
        return None
    if comparison == "prev":
        return earlier_dates[-1]
    if comparison == "month_start":
        month_dates = [
            value
            for value in available_dates
            if value.year == selected_date.year
            and value.month == selected_date.month
            and value <= selected_date
        ]
        return month_dates[0] if month_dates else None
    if comparison == "last_month":
        year, month = selected_date.year, selected_date.month - 1
        if month == 0:
            year -= 1
            month = 12
        target_day = min(selected_date.day, calendar.monthrange(year, month)[1])
        target = date(year, month, target_day)
        candidates = [value for value in earlier_dates if value <= target]
        return candidates[-1] if candidates else None
    if comparison == "year_start":
        year_dates = [
            value
            for value in available_dates
            if value.year == selected_date.year and value <= selected_date
        ]
        return year_dates[0] if year_dates else None
    raise ValueError(f"Unsupported comparison mode: {comparison}")


def _sync_compare_query_param() -> None:
    """Keep the compact comparison code in the shareable URL."""

    st.query_params["cmp"] = st.session_state["cmp"]


def _sync_scope_query_param() -> None:
    """Keep the selected business scope in the shareable URL."""

    st.query_params["scope"] = st.session_state["scope"]


def sidebar_filters() -> None:
    """Render the transaction date, comparison, and scope dropdowns in the sidebar."""

    try:
        dates = sorted(
            {_as_date(value) for value in get_available_dates()}, reverse=True
        )
    except (OracleConnectionError, OracleQueryError, SchemaValidationError):
        with st.sidebar.container(key="sidebar-filters"):
            date_chip("Not connected", latest=True, connected=False)
        raise
    if not dates:
        raise ValueError("No transaction dates are available in the data source.")

    query_comparison = st.query_params.get("cmp")
    st.session_state["cmp"] = (
        query_comparison if query_comparison in COMPARE_OPTIONS else "prev"
    )
    query_scope = st.query_params.get("scope")
    st.session_state["scope"] = query_scope if query_scope in SCOPES else "All"

    with st.sidebar.container(key="sidebar-filters"):
        chosen_date = get_date()
        date_chip(
            "Latest" if chosen_date == dates[0] else "Historical view",
            latest=chosen_date == dates[0],
            connected=get_settings().data_source == "oracle",
        )
        st.selectbox(
            "Transaction date",
            options=[value.isoformat() for value in dates],
            index=0,
            key="date",
            bind="query-params",
        )
        st.selectbox(
            "Compare with",
            options=list(COMPARE_OPTIONS),
            format_func=COMPARE_OPTIONS.__getitem__,
            key="cmp",
            on_change=_sync_compare_query_param,
        )
        st.selectbox(
            "Scope",
            options=SCOPES,
            key="scope",
            on_change=_sync_scope_query_param,
        )
        if st.session_state.get("cmp", "prev") == "custom":
            selected_date = get_date()
            custom_options = [value for value in dates if value != selected_date]
            if not custom_options:
                st.info(
                    "A custom comparison requires another available transaction date."
                )
            else:
                fallback = _resolve_comparison_date(
                    selected_date, "prev", sorted(dates)
                ) or custom_options[0]
                st.selectbox(
                    "Custom compare date",
                    options=[value.isoformat() for value in custom_options],
                    index=custom_options.index(fallback),
                    key="compare_date",
                    bind="query-params",
                )


def get_date() -> date:
    """Return the selected transaction date, defaulting to the latest date."""

    selected = st.session_state.get("date")
    if selected:
        return date.fromisoformat(str(selected))
    dates = sorted((_as_date(value) for value in get_available_dates()))
    if not dates:
        raise ValueError("No transaction dates are available in the data source.")
    return dates[-1]


def get_compare_date() -> date | None:
    """Return the selected comparison date, or None when no comparison exists."""

    selected_date = get_date()
    dates = sorted({_as_date(value) for value in get_available_dates()})
    comparison = st.session_state.get("cmp", "prev")
    custom_value = st.session_state.get("compare_date")
    custom_date = date.fromisoformat(str(custom_value)) if custom_value else None
    return _resolve_comparison_date(
        selected_date,
        str(comparison),
        dates,
        custom_date,
    )


def get_scope() -> str:
    """Return the selected scope, defaulting to All."""

    scope = st.session_state.get("scope", "All")
    if scope not in SCOPES:
        raise ValueError(f"Unsupported scope: {scope}")
    return scope


def nav_query_params(**extra: str) -> dict[str, str]:
    """Return the shared filters as URL params so in-app navigation keeps them."""

    params = {"date": get_date().isoformat(), "scope": get_scope()}
    comparison = str(st.session_state.get("cmp", "prev"))
    params["cmp"] = comparison
    if comparison == "custom" and st.session_state.get("compare_date"):
        params["compare_date"] = str(st.session_state["compare_date"])
    return {**params, **extra}
