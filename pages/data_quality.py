"""Selected-date reconciliation results and source quality details."""

from datetime import timedelta
from numbers import Real

import pandas as pd
import streamlit as st

from src.repository import get_range, get_row, latest_date, list_dates
from src.filters import get_scope
from src.validator import ValidationReport, validate_data


def _display_value(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, Real):
        return f"{value:,.2f}"
    return str(value)


report = st.session_state.get("validation_report")
if not isinstance(report, ValidationReport):
    available_dates = list_dates()
    selected_date = latest_date()
    scope = get_scope()
    history = get_range(selected_date - timedelta(days=29), selected_date, scope)
    report = validate_data(
        get_row(selected_date, scope),
        selected_date,
        history=history,
        available_dates=available_dates,
        scope=scope,
    )

st.subheader(f"Data quality · {report.selected_date:%d %b %Y}")
st.write(
    f"**Overall status: {report.status}** · "
    f"{len(report.checks)} checks · {report.row_count} selected-source row(s)"
)
st.caption(
    f"Available reporting dates: {len(list_dates())} · "
    f"Source NULL columns: {', '.join(report.null_columns) or 'None'}"
)

check_frame = pd.DataFrame(
    [
        {
            "Check": check.name,
            "Expected": _display_value(check.expected),
            "Actual": _display_value(check.actual),
            "Difference": _display_value(check.diff),
            "Status": check.status,
            "Details": check.details,
        }
        for check in report.checks
    ]
)
st.dataframe(  # pyright: ignore[reportUnknownMemberType]
    check_frame,
    hide_index=True,
    width="stretch",
    alt="Selected-date data-quality checks and reconciliation results",
)
