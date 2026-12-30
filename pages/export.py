"""CSV exports of the tidy tables behind the dashboard."""

import pandas as pd
import streamlit as st

from src.components import insight_card, section_header
from src.exports import build_workbook
from src.filters import get_date, get_scope
from src.repository import get_row
from src.tables import to_tidy_tables

_TABLE_LABELS = {
    "kpi_totals": "KPI totals",
    "deposit_nature": "Deposits by nature",
    "deposit_segment": "Deposits by segment",
    "loan_nature": "Loans by nature",
    "loan_segment": "Loans by segment",
    "loan_division": "Loans by division",
    "loan_class": "Loans by classification",
    "maturity_td": "Time deposit maturity",
    "maturity_loan": "Loan maturity",
    "maturity_bond": "Bond maturity",
    "ratios": "Ratios",
    "funding": "Funding balances",
    "nonfunded": "Non-funded facilities",
    "cards": "Credit cards",
}


def _scope_filter(frame: pd.DataFrame, scope: str) -> pd.DataFrame:
    if scope == "All" or "type" not in frame.columns:
        return frame
    return frame.loc[frame["type"].eq(scope)]


selected_date = get_date()
scope = get_scope()
tables = to_tidy_tables(pd.DataFrame([get_row(selected_date, scope)]), scope)

insight_card(
    "Downloads use the selected transaction date and banking type. Bank-wide-only "
    "figures are included only for All because their type split is unavailable.",
    title="What is exported",
)

section_header("Download tables", "Excel workbook or CSV per table, UTF-8")
scoped_frames = {
    label: _scope_filter(tables[table_name], scope)
    for table_name, label in _TABLE_LABELS.items()
}
st.download_button(
    "Download all tables (Excel)",
    data=build_workbook(scoped_frames),
    file_name=f"meghna_bi_{selected_date:%Y%m%d}_{scope.lower()}.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    key="export_workbook",
    icon=":material/table_view:",
)
for table_name, label in _TABLE_LABELS.items():
    frame = scoped_frames[label]
    left, right = st.columns([3, 1])
    with left:
        st.markdown(f"**{label}** · {len(frame)} rows")
    with right:
        st.download_button(
            "Download CSV",
            data=frame.to_csv(index=False).encode("utf-8"),
            file_name=f"meghna_{table_name}_{selected_date:%Y%m%d}_{scope.lower()}.csv",
            mime="text/csv",
            key=f"export_{table_name}",
            width="stretch",
        )

section_header("Scheduled email reports")
st.info(
    "Not available in BI_MASTER_DATA: this app has no scheduler or email delivery "
    "configured, so reports cannot be sent automatically.",
    icon=":material/info:",
)
