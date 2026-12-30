"""Executive overview driven by the shared date, comparison, and scope filters."""

from datetime import date
from html import escape
from io import BytesIO
from urllib.parse import urlencode

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from openpyxl.styles import Font

from src.components import kpi_card, section_header
from src.filters import get_compare_date, get_date, get_scope, nav_query_params
from src.metrics import (
    MetricDelta,
    ad_ratio,
    casa_ratio,
    cost_of_deposit,
    net_spread,
    npl_ratio,
    yield_on_finance,
)
from src.db import OracleConnectionError, OracleQueryError
from src.repository import (
    TOP_DEPOSITOR_SRV_TYPES,
    get_channel_deposits_withdrawals,
    get_row,
    get_top_borrowers,
    get_top_depositors,
)
from src.tables import to_tidy_tables


def _matching_rows(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
    metric: str,
    *,
    segment_type: str | None = None,
    period: str | None = None,
    service: str | None = None,
) -> pd.DataFrame:
    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = tables[table_name]
    required = {"report_date", "metric", "value"}
    if table_name == "nonfunded":
        required = {"report_date", "service", "period", "value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError(
            f"Tidy table {table_name!r} is missing: " + ", ".join(sorted(missing))
        )
    selected = frame.loc[
        pd.to_datetime(frame["report_date"]).dt.date.eq(report_date)
    ]
    if table_name == "nonfunded":
        selected = selected.loc[selected["service"].eq(service)]
    else:
        selected = selected.loc[selected["metric"].eq(metric)]
    if segment_type is not None and "type" in selected:
        selected = selected.loc[selected["type"].eq(segment_type)]
    elif segment_type is None and "type" in selected:
        selected = selected.loc[selected["type"].isna()]
    if period is not None:
        if "period" not in selected:
            raise ValueError(f"Tidy table {table_name!r} has no period field.")
        selected = selected.loc[selected["period"].eq(period)]
    return selected


def _amount(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
    metric: str,
    *,
    segment_type: str | None = None,
    period: str | None = None,
    service: str | None = None,
) -> float:
    selected = _matching_rows(
        tables,
        table_name,
        report_date,
        metric,
        segment_type=segment_type,
        period=period,
        service=service,
    )
    if selected.empty:
        raise ValueError(
            f"No {metric!r} value in {table_name!r} for {report_date}."
        )
    return float(pd.to_numeric(selected["value"], errors="raise").fillna(0).sum())


def _scoped_total(
    tables: dict[str, pd.DataFrame],
    scope: str,
    report_date: date,
    total_metric: str,
) -> float:
    metric = "Deposits" if total_metric == "Total deposits" else "Loans"
    types = ("Conventional", "Islamic") if scope == "All" else (scope,)
    return sum(
        _amount(tables, "kpi_totals", report_date, metric, segment_type=segment_type)
        for segment_type in types
    )


def _amount_delta(current: float, previous: float) -> MetricDelta:
    absolute = current - previous
    percent = absolute / abs(previous) if previous else None
    formatted = f"{absolute:+,.2f} Crore"
    formatted += f" ({percent * 100:+,.2f}%)" if percent is not None else " (new)"
    return MetricDelta(absolute, percent, formatted)


def _bankwide_metric(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    compare_date: date | None,
    table: str,
    metric: str,
    *,
    period: str | None = None,
    service: str | None = None,
) -> tuple[float, MetricDelta | None]:
    value = _amount(tables, table, report_date, metric, period=period, service=service)
    if compare_date is None:
        return value, None
    previous = _amount(
        tables, table, compare_date, metric, period=period, service=service
    )
    return value, _amount_delta(value, previous)


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
rows = [get_row(selected_date, scope)]
if compare_date is not None:
    rows.append(get_row(compare_date, scope))
tables = to_tidy_tables(pd.DataFrame(rows), scope)
compare_label = f"Compared with {compare_date:%d %b %Y}" if compare_date else None

deposit_total = _scoped_total(tables, scope, selected_date, "Total deposits")
loan_total = _scoped_total(tables, scope, selected_date, "Total loans")
deposit_delta = loan_delta = None
if compare_date is not None:
    prior_deposits = _scoped_total(tables, scope, compare_date, "Total deposits")
    prior_loans = _scoped_total(tables, scope, compare_date, "Total loans")
    deposit_delta = _amount_delta(deposit_total, prior_deposits)
    loan_delta = _amount_delta(loan_total, prior_loans)

ad = ad_ratio(tables, scope, selected_date, compare_date)
npl = npl_ratio(tables, scope, selected_date, compare_date)
cost = cost_of_deposit(tables, scope, selected_date, compare_date)
yld = yield_on_finance(tables, scope, selected_date, compare_date)
casa = casa_ratio(tables, scope, selected_date, compare_date)
spread = net_spread(tables, scope, selected_date, compare_date)

if scope == "All":
    cards_value, cards_change = _bankwide_metric(
        tables, selected_date, compare_date, "cards", "Total"
    )
    gov_value, gov_change = _bankwide_metric(
        tables, selected_date, compare_date, "funding", "Government bond", period="Current"
    )
    placement_value, placement_change = _bankwide_metric(
        tables, selected_date, compare_date, "funding", "Placement share", period="Current"
    )
    preference_value, preference_change = _bankwide_metric(
        tables, selected_date, compare_date, "funding", "Preference share", period="Current"
    )
    borrowing_value, borrowing_change = _bankwide_metric(
        tables, selected_date, compare_date, "funding", "Borrowing share", period="Current"
    )
    nonfunded_value, nonfunded_change = _bankwide_metric(
        tables, selected_date, compare_date, "nonfunded", "Total",
        period="This Year", service="Total",
    )
else:
    cards_value = gov_value = placement_value = preference_value = borrowing_value = nonfunded_value = None
    cards_change = gov_change = placement_change = preference_change = borrowing_change = nonfunded_change = None


def _bankwide_display(value: float | None) -> str:
    return f"{value:,.2f} Cr" if value is not None else "N/A"


LCY_PER_CRORE = 10_000_000
TOP_DEPOSITOR_TYPE_LABELS = {"C": "Conventional", "I": "Islamic"}
EXCEL_ICON = ":material/table_view:"
EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _top_depositors_table(
    frame: pd.DataFrame,
    total_bank_deposit_crore: float,
) -> pd.DataFrame:
    required = (
        "CUST_HOME_BR_ID",
        "CUST_HOME_BR_NM",
        "CUST_ID",
        "CUST_NM",
        "CURRENT_BALANCE_LCY",
    )
    normalized = {str(column).upper(): column for column in frame.columns}
    missing = set(required).difference(normalized)
    if missing:
        raise ValueError(
            "RSP_TOP_DEPOSITORS did not return required column(s): "
            + ", ".join(sorted(missing))
        )

    selected = frame.loc[:, [normalized[column] for column in required]].copy()
    rename_map = {
        normalized["CUST_HOME_BR_ID"]: "Branch ID",
        normalized["CUST_HOME_BR_NM"]: "Branch Name",
        normalized["CUST_ID"]: "Customer ID",
        normalized["CUST_NM"]: "Customer Name",
        normalized["CURRENT_BALANCE_LCY"]: "Balance",
    }
    selected = selected.rename(columns=rename_map)
    selected.insert(
        4,
        "Banking Type",
        frame["BR_SRV_TYPE"].map(TOP_DEPOSITOR_TYPE_LABELS).fillna(""),
    )
    selected["Balance"] = (
        pd.to_numeric(selected["Balance"], errors="coerce") / LCY_PER_CRORE
    )
    selected = selected.dropna(subset=["Balance"])
    selected = selected.sort_values("Balance", ascending=False, kind="stable").head(20)

    selected["% of Total Deposit"] = (
        selected["Balance"].mul(100).div(total_bank_deposit_crore)
        if total_bank_deposit_crore
        else 0.0
    )

    total_row = pd.DataFrame(
        [
            {
                "Branch ID": "",
                "Branch Name": "",
                "Customer ID": "",
                "Customer Name": "Top 20 Total",
                "Banking Type": "",
                "Balance": float(selected["Balance"].sum()),
                "% of Total Deposit": float(selected["% of Total Deposit"].sum())
                if not selected["% of Total Deposit"].empty
                else 0.0,
            }
        ]
    )
    display = pd.concat([selected, total_row], ignore_index=True)
    display["Branch ID"] = display["Branch ID"].fillna("").astype(str)
    display["Customer ID"] = display["Customer ID"].fillna("").astype(str)
    display["Branch Name"] = display["Branch Name"].fillna("").astype(str)
    display["Customer Name"] = display["Customer Name"].fillna("").astype(str)
    display["Banking Type"] = display["Banking Type"].fillna("").astype(str)
    return display


def _channel_excel(frame: pd.DataFrame, report_date: date, scope: str) -> bytes:
    """Build an .xlsx workbook of the channel table with Difference and TOTAL."""

    export = frame.rename(
        columns={
            "Deposited Amount": "Deposited Amount (BDT Crore)",
            "Withdrawal Amount": "Withdrawn Amount (BDT Crore)",
        }
    ).copy()
    deposit_column, withdrawal_column = export.columns[1], export.columns[2]
    export["Difference"] = export[deposit_column] - export[withdrawal_column]
    total = export[[deposit_column, withdrawal_column, "Difference"]].sum()
    export.loc[len(export)] = ["TOTAL", *total.tolist()]
    export.insert(0, "SL", [*range(1, len(export)), None])

    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        export.to_excel(writer, sheet_name="Deposit & Withdrawal", index=False, startrow=2)
        worksheet = writer.sheets["Deposit & Withdrawal"]
        worksheet["A1"] = (
            f"Deposit & Withdrawal Analysis – {scope} "
            f"(as on {report_date:%d %b %Y})"
        )
        worksheet["A1"].font = Font(bold=True, size=12)
        for column, width in zip("ABCDE", (8, 16, 30, 30, 18)):
            worksheet.column_dimensions[column].width = width
        for column in ("C", "D", "E"):
            for row in range(4, len(export) + 4):
                worksheet[f"{column}{row}"].number_format = "#,##0.00"
    return buffer.getvalue()


def _top_depositors_excel(
    table: pd.DataFrame, title: str, sheet_name: str = "Top Depositors"
) -> bytes:
    """Build a single-sheet .xlsx workbook of a displayed ranking table."""

    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        export = table.rename(
            columns={
                "Balance": "Balance (BDT Crore)",
                "Outstanding": "Outstanding (BDT Crore)",
                "Avg Interest Rate": "Avg Interest Rate (%)",
            }
        )
        export.to_excel(writer, sheet_name=sheet_name, index=False, startrow=2)
        worksheet = writer.sheets[sheet_name]
        worksheet["A1"] = title
        worksheet["A1"].font = Font(bold=True, size=12)
        for position, column_name in enumerate(export.columns, start=1):
            letter = worksheet.cell(row=3, column=position).column_letter
            numeric = pd.api.types.is_float_dtype(export[column_name])
            worksheet.column_dimensions[letter].width = (
                42 if "Name" in column_name and "Branch" not in column_name
                else 28 if column_name == "Branch Name"
                else 22 if numeric
                else 16
            )
            if numeric:
                for row in range(4, len(export) + 4):
                    worksheet[f"{letter}{row}"].number_format = "#,##0.00"
    return buffer.getvalue()


def _top_borrowers_table(
    frame: pd.DataFrame,
    total_loan_crore: float,
) -> pd.DataFrame:
    required = (
        "CUST_HOME_BR_ID",
        "CUST_HOME_BR_NM",
        "BORROWER_ID",
        "BORROWRE_NM",
        "TOTAL_OUT",
        "AVG_INT_RATE",
    )
    normalized = {str(column).upper(): column for column in frame.columns}
    missing = set(required).difference(normalized)
    if missing:
        raise ValueError(
            "RSP_TOP_CREDITORS did not return required column(s): "
            + ", ".join(sorted(missing))
        )

    selected = frame.loc[:, [normalized[column] for column in required]].copy()
    selected.columns = [
        "Branch ID", "Branch Name", "Borrower ID", "Borrower Name",
        "Outstanding", "Avg Interest Rate",
    ]
    selected.insert(
        4,
        "Banking Type",
        frame["BR_SRV_TYPE"].map(TOP_DEPOSITOR_TYPE_LABELS).fillna(""),
    )
    selected["Outstanding"] = (
        pd.to_numeric(selected["Outstanding"], errors="coerce") / LCY_PER_CRORE
    )
    selected["Avg Interest Rate"] = pd.to_numeric(
        selected["Avg Interest Rate"], errors="coerce"
    )
    selected = selected.dropna(subset=["Outstanding"])
    selected = selected.sort_values("Outstanding", ascending=False, kind="stable").head(20)
    selected["% of Total Loan"] = (
        selected["Outstanding"].mul(100).div(total_loan_crore)
        if total_loan_crore
        else 0.0
    )
    selected = selected[
        [
            "Branch ID", "Branch Name", "Borrower ID", "Borrower Name",
            "Banking Type", "Outstanding", "% of Total Loan", "Avg Interest Rate",
        ]
    ]

    total_row = pd.DataFrame(
        [
            {
                "Branch ID": "",
                "Branch Name": "",
                "Borrower ID": "",
                "Borrower Name": "Top 20 Total",
                "Banking Type": "",
                "Outstanding": float(selected["Outstanding"].sum()),
                "% of Total Loan": float(selected["% of Total Loan"].sum()),
                "Avg Interest Rate": float("nan"),
            }
        ]
    )
    display = pd.concat([selected, total_row], ignore_index=True)
    for column in ("Branch ID", "Branch Name", "Borrower ID", "Borrower Name", "Banking Type"):
        display[column] = display[column].fillna("").astype(str)
    return display


def _top_borrowers_html(table: pd.DataFrame) -> str:
    """Render the borrower table (last row is the Top 20 total) as a glass table."""

    last = len(table) - 1
    rows: list[str] = []
    for position, record in enumerate(table.itertuples(index=False)):
        (
            branch_id, branch_name, borrower_id, borrower_name,
            banking_type, outstanding, share, rate,
        ) = record
        classes = ' class="dep-total"' if position == last else ""
        rate_text = "" if pd.isna(rate) else f"{float(rate):,.2f}"
        rows.append(
            f"<tr{classes}>"
            f'<td class="dep-text">{escape(str(branch_id))}</td>'
            f'<td class="dep-text">{escape(str(branch_name))}</td>'
            f'<td class="dep-text">{escape(str(borrower_id))}</td>'
            f'<td class="dep-text">{escape(str(borrower_name))}</td>'
            f'<td class="dep-text">{escape(str(banking_type))}</td>'
            f"<td>{float(outstanding):,.2f}</td><td>{float(share):,.2f}</td>"
            f"<td>{rate_text}</td></tr>"
        )
    return (
        '<div class="depositor-glass"><table class="depositor-table borrower-table">'
        "<thead><tr><th>Branch ID</th><th>Branch Name</th><th>Borrower ID</th>"
        "<th>Borrower Name</th><th>Banking Type</th><th>Outstanding (BDT Crore)</th>"
        "<th>% of Total Loan</th><th>Avg Interest Rate (%)</th>"
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )


def _top_depositors_html(table: pd.DataFrame) -> str:
    """Render the depositor table (last row is the Top 20 total) as a glass table."""

    last = len(table) - 1
    rows: list[str] = []
    for position, record in enumerate(table.itertuples(index=False)):
        (
            branch_id, branch_name, customer_id, customer_name,
            banking_type, balance, share,
        ) = record
        classes = ' class="dep-total"' if position == last else ""
        rows.append(
            f"<tr{classes}>"
            f'<td class="dep-text">{escape(str(branch_id))}</td>'
            f'<td class="dep-text">{escape(str(branch_name))}</td>'
            f'<td class="dep-text">{escape(str(customer_id))}</td>'
            f'<td class="dep-text">{escape(str(customer_name))}</td>'
            f'<td class="dep-text">{escape(str(banking_type))}</td>'
            f"<td>{float(balance):,.2f}</td><td>{float(share):,.2f}</td></tr>"
        )
    return (
        '<div class="depositor-glass"><table class="depositor-table"><thead><tr>'
        "<th>Branch ID</th><th>Branch Name</th><th>Customer ID</th>"
        "<th>Customer Name</th><th>Banking Type</th><th>Balance (BDT Crore)</th>"
        "<th>% of Total Deposit</th>"
        f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    )

def _channel_analysis_table(frame: pd.DataFrame) -> pd.DataFrame:
    """Return per-channel totals in BDT Crore, ordered Cash, Branch, iBanking, ATM."""

    channel_order = ("Cash", "Branch", "iBanking", "ATM")
    normalized = {str(column).upper(): column for column in frame.columns}
    required = ("CHANNEL", "DEPOSITED_AMOUNT", "WITHDRAWAL_AMOUNT")
    missing = set(required).difference(normalized)
    if missing:
        raise ValueError(
            "Channel analysis did not return required column(s): "
            + ", ".join(sorted(missing))
        )

    selected = frame.loc[
        frame[normalized["CHANNEL"]].isin(channel_order),
        [
            normalized["CHANNEL"],
            normalized["DEPOSITED_AMOUNT"],
            normalized["WITHDRAWAL_AMOUNT"],
        ],
    ].copy()
    selected = selected.rename(
        columns={
            normalized["CHANNEL"]: "Channel",
            normalized["DEPOSITED_AMOUNT"]: "Deposited Amount",
            normalized["WITHDRAWAL_AMOUNT"]: "Withdrawal Amount",
        }
    )
    selected["Deposited Amount"] = pd.to_numeric(
        selected["Deposited Amount"], errors="coerce"
    ).fillna(0) / LCY_PER_CRORE
    selected["Withdrawal Amount"] = pd.to_numeric(
        selected["Withdrawal Amount"], errors="coerce"
    ).fillna(0) / LCY_PER_CRORE

    by_channel = selected.groupby("Channel", as_index=False)[
        ["Deposited Amount", "Withdrawal Amount"]
    ].sum()
    return by_channel.set_index("Channel").reindex(channel_order).reset_index()


def _channel_difference_class(value: float) -> str:
    if value > 0:
        return "ch-pos"
    if value < 0:
        return "ch-neg"
    return "ch-zero"


def _channel_table_html(frame: pd.DataFrame) -> str:
    """Render the channel table with Difference and TOTAL rows from numeric values."""

    deposited = pd.to_numeric(frame["Deposited Amount"], errors="coerce").fillna(0.0)
    withdrawn = pd.to_numeric(frame["Withdrawal Amount"], errors="coerce").fillna(0.0)

    def amount_cells(deposit: float, withdrawal: float) -> str:
        difference = deposit - withdrawal
        # Round before the sign check so "-0.00" is never displayed.
        shown = round(difference, 2)
        return (
            f"<td>{deposit:,.2f}</td><td>{withdrawal:,.2f}</td>"
            f'<td class="{_channel_difference_class(shown)}">'
            f"{'+' if shown > 0 else ''}{shown:,.2f}</td>"
        )

    rows = [
        f'<tr><td class="ch-sl">{position}</td>'
        f'<td class="ch-name">{escape(str(channel))}</td>'
        f"{amount_cells(float(dep), float(wd))}</tr>"
        for position, (channel, dep, wd) in enumerate(
            zip(frame["Channel"], deposited, withdrawn), start=1
        )
    ]
    rows.append(
        '<tr class="ch-total"><td class="ch-sl"></td><td class="ch-name">TOTAL</td>'
        f"{amount_cells(float(deposited.sum()), float(withdrawn.sum()))}</tr>"
    )
    return (
        '<div class="channel-glass"><table class="channel-table">'
        "<thead><tr><th>SL</th><th>Channel</th><th>Deposited Amount</th>"
        "<th>Withdrawn Amount</th><th>Difference</th></tr></thead>"
        f'<tbody>{"".join(rows)}</tbody></table></div>'
    )


def _channel_analysis_chart(frame: pd.DataFrame) -> go.Figure:
    deposited = frame["Deposited Amount"]
    withdrawn = frame["Withdrawal Amount"]
    figure = go.Figure(
        data=[
            go.Bar(
                name="Deposited Amount",
                x=frame["Channel"],
                y=deposited,
                marker={"color": "#19C3B1", "cornerradius": 5},
                text=[f"{value:,.2f}" for value in deposited],
                textposition="outside",
                textfont={"color": "#F0F4FC", "size": 10},
                cliponaxis=False,
                hovertemplate="<b>%{x}</b><br>Deposited: %{y:,.2f} Crore<extra></extra>",
            ),
            go.Bar(
                name="Withdrawal Amount",
                x=frame["Channel"],
                y=withdrawn,
                marker={"color": "#FF7A85", "cornerradius": 5},
                text=[f"{value:,.2f}" for value in withdrawn],
                textposition="outside",
                textfont={"color": "#F0F4FC", "size": 10},
                cliponaxis=False,
                hovertemplate="<b>%{x}</b><br>Withdrawal: %{y:,.2f} Crore<extra></extra>",
            ),
        ]
    )
    figure.update_layout(
        barmode="group",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=235,
        margin={"l": 8, "r": 18, "t": 24, "b": 30},
        legend={
            "orientation": "h",
            "y": 1.16,
            "x": 0,
            "font": {"color": "#F0F4FC", "size": 10},
        },
        bargap=0.2,
        bargroupgap=0.06,
        yaxis={"title": None, "rangemode": "tozero", "tickfont": {"size": 10}},
        xaxis={"title": None, "tickfont": {"size": 11}, "automargin": True},
    )
    return figure


with st.container(key="overview_kpi_header"):
    section_header("Key performance indicators", "Amounts in BDT Crore")
overview_cards = (
    (
        "Total Deposit",
        f"{deposit_total:,.2f} Cr",
        deposit_delta,
        "good",
        "deposit_distribution",
    ),
    ("Total Loans & Advance", f"{loan_total:,.2f} Cr", loan_delta, "good", "loans"),
    ("Total Cards", _bankwide_display(cards_value), cards_change, "good", "non_funded"),
    ("AD Ratio", ad.formatted, ad.delta, ad.status, "loan_analysis"),
    ("Cost of Deposit", cost.formatted, cost.delta, cost.status, "deposits"),
    ("Yield on Finance", yld.formatted, yld.delta, yld.status, "loan_analysis"),
    (
        "Gov. Bill/Bond (Except Repo)",
        _bankwide_display(gov_value),
        gov_change,
        "good",
        "investments",
    ),
    ("Placement", _bankwide_display(placement_value), placement_change, "good", "investments"),
    (
        "Preference Share",
        _bankwide_display(preference_value),
        preference_change,
        "good",
        "investments",
    ),
    (
        "Total Borrowing",
        _bankwide_display(borrowing_value),
        borrowing_change,
        "good",
        "maturity_liquidity",
    ),
    (
        "Total Non Funded",
        _bankwide_display(nonfunded_value),
        nonfunded_change,
        "good",
        "non_funded",
    ),
    ("NPL", npl.formatted, npl.delta, npl.status, "asset_quality"),
)
drill_query = {
    key: st.query_params[key]
    for key in ("date", "cmp", "compare_date", "scope")
    if key in st.query_params
}
drill_params = urlencode(drill_query)
for row_start in (0, 6):
    kpi_columns = st.columns(6)
    for column, (title, value, change, status, page_path) in zip(
        kpi_columns, overview_cards[row_start : row_start + 6]
    ):
        with column:
            kpi_card(
                title,
                value,
                change,
                compare_label if value != "N/A" else "Banking-type split unavailable",
                status=status,
                href=f"/{page_path}" + (f"?{drill_params}" if drill_params else ""),
            )

_, next_column = st.columns([0.86, 0.14])
with next_column, st.container(key="next_page_link"):
    st.page_link(
        "pages/deposit_distribution.py",
        label="Next",
        icon=":material/arrow_forward:",
        icon_position="right",
        query_params=nav_query_params(),
    )

with st.container(key="channel_analysis_section", border=True, gap="xxsmall"):
    channel_heading, channel_download = st.columns(
        [12, 1], vertical_alignment="center"
    )
    with channel_heading:
        section_header("Deposit & Withdrawal Analysis", "Amounts in BDT Crore")
    channel_key = (selected_date, scope)
    loaded_date = st.session_state.get("channel_analysis_loaded_date")
    if loaded_date != channel_key:
        with st.spinner("Loading channel-wise transaction analysis..."):
            try:
                channel_rows = get_channel_deposits_withdrawals(selected_date, scope)
                st.session_state["channel_analysis_loaded_date"] = channel_key
                st.session_state["channel_analysis_rows"] = channel_rows
                st.session_state.pop("channel_analysis_error", None)
            except (OracleConnectionError, OracleQueryError, ValueError) as exc:
                st.session_state["channel_analysis_loaded_date"] = channel_key
                st.session_state["channel_analysis_error"] = str(exc)
    has_error = bool(st.session_state.get("channel_analysis_error")) and (
        st.session_state.get("channel_analysis_loaded_date") == channel_key
    )
    channel_rows = st.session_state.get("channel_analysis_rows")
    if has_error or channel_rows is None or channel_rows.empty:
        st.markdown(
            f'<div class="channel-notice">'
            f'<span class="mb-badge muted">Notice</span> '
            f'<span>No transaction records found on dated {selected_date:%d %b %Y}. Displaying standard channels.</span>'
            f'</div>',
            unsafe_allow_html=True,
        )
        channel_table = pd.DataFrame({
            "Channel": ["Cash", "Branch", "iBanking", "ATM"],
            "Deposited Amount": [0.0, 0.0, 0.0, 0.0],
            "Withdrawal Amount": [0.0, 0.0, 0.0, 0.0],
        })
    else:
        channel_table = _channel_analysis_table(channel_rows)

    with channel_download:
        st.download_button(
            EXCEL_ICON,
            data=_channel_excel(channel_table, selected_date, scope),
            file_name=f"deposit_withdrawal_{scope.lower()}_{selected_date:%Y%m%d}.xlsx",
            mime=EXCEL_MIME,
            help="Download Excel",
            key="channel_analysis_download",
            width="content",
        )

    table_column, chart_column = st.columns([1.25, 1], gap="small")
    with table_column:
        st.html(_channel_table_html(channel_table))
    with chart_column:
        st.plotly_chart(
            _channel_analysis_chart(channel_table),
            width="stretch",
            alt=f"Deposits and withdrawals by channel for {selected_date:%d %b %Y}",
            config={"displayModeBar": False},
        )

with st.container(key="top_depositors_section", border=True, gap="xxsmall"):
    st.session_state.setdefault("top_depositors_open", True)

    def _toggle_top_depositors() -> None:
        st.session_state["top_depositors_open"] = not st.session_state[
            "top_depositors_open"
        ]

    st.button(
        "Top 20 Depositors",
        icon=":material/account_balance:",
        key="top_20_depositors",
        width="stretch",
        on_click=_toggle_top_depositors,
    )
    loaded_key = st.session_state.get("top_depositors_loaded_date")
    depositors_key = (selected_date, scope)
    if st.session_state["top_depositors_open"] and loaded_key != depositors_key:
        with st.spinner("Loading Top 20 Depositors..."):
            try:
                depositor_rows = get_top_depositors(selected_date, scope)
                st.session_state["top_depositors_loaded_date"] = depositors_key
                st.session_state["top_depositors_rows"] = depositor_rows
                st.session_state.pop("top_depositors_error", None)
            except (OracleConnectionError, OracleQueryError, ValueError) as exc:
                st.session_state["top_depositors_loaded_date"] = depositors_key
                st.session_state["top_depositors_error"] = str(exc)
    top_open = st.session_state["top_depositors_open"]
    if top_open and st.session_state.get("top_depositors_error"):
        st.error(
            f"Unable to load Top 20 Depositors: "
            f"{st.session_state['top_depositors_error']}",
            icon=":material/error:",
        )
    elif top_open:
        depositor_rows = st.session_state.get("top_depositors_rows")
        if depositor_rows is None or depositor_rows.empty:
            st.warning(
                f"No depositor records were returned for "
                f"{selected_date:%d %b %Y}.",
                icon=":material/warning:",
            )
        else:
            if scope == "All":
                scope_rows = depositor_rows
                title = f"Top 20 Depositors (as on {selected_date:%d %b %Y})"
            else:
                scope_rows = depositor_rows.loc[
                    depositor_rows["BR_SRV_TYPE"] == TOP_DEPOSITOR_SRV_TYPES[scope]
                ]
                title = (
                    f"{scope} Banking – Top 20 Depositors "
                    f"(as on {selected_date:%d %b %Y})"
                )
            if scope_rows.empty:
                st.warning(
                    f"No {scope} depositor records were returned for "
                    f"{selected_date:%d %b %Y}.",
                    icon=":material/warning:",
                )
            else:
                depositor_table = _top_depositors_table(scope_rows, deposit_total)
                heading_column, download_column = st.columns(
                    [12, 1], vertical_alignment="bottom"
                )
                heading_column.html(f'<div class="dep-category">{escape(title)}</div>')
                download_column.download_button(
                    EXCEL_ICON,
                    data=_top_depositors_excel(depositor_table, title),
                    file_name=(
                        f"top_depositors_{scope.lower()}_"
                        f"{selected_date:%Y%m%d}.xlsx"
                    ),
                    mime=EXCEL_MIME,
                    help="Download Excel",
                    key="top_depositors_download",
                    width="content",
                )
                st.html(_top_depositors_html(depositor_table))

with st.container(key="top_borrowers_section", border=True, gap="xxsmall"):
    st.session_state.setdefault("top_borrowers_open", True)

    def _toggle_top_borrowers() -> None:
        st.session_state["top_borrowers_open"] = not st.session_state[
            "top_borrowers_open"
        ]

    st.button(
        "Top 20 Borrowers",
        icon=":material/groups:",
        key="top_20_borrowers",
        width="stretch",
        on_click=_toggle_top_borrowers,
    )
    loaded_key = st.session_state.get("top_borrowers_loaded_date")
    borrowers_key = (selected_date, scope)
    if st.session_state["top_borrowers_open"] and loaded_key != borrowers_key:
        with st.spinner("Loading Top 20 Borrowers..."):
            try:
                borrower_rows = get_top_borrowers(selected_date, scope)
                st.session_state["top_borrowers_loaded_date"] = borrowers_key
                st.session_state["top_borrowers_rows"] = borrower_rows
                st.session_state.pop("top_borrowers_error", None)
            except (OracleConnectionError, OracleQueryError, ValueError) as exc:
                st.session_state["top_borrowers_loaded_date"] = borrowers_key
                st.session_state["top_borrowers_error"] = str(exc)
    borrowers_open = st.session_state["top_borrowers_open"]
    if borrowers_open and st.session_state.get("top_borrowers_error"):
        st.error(
            f"Unable to load Top 20 Borrowers: "
            f"{st.session_state['top_borrowers_error']}",
            icon=":material/error:",
        )
    elif borrowers_open:
        borrower_rows = st.session_state.get("top_borrowers_rows")
        if borrower_rows is None or borrower_rows.empty:
            st.warning(
                f"No borrower records were returned for "
                f"{selected_date:%d %b %Y}.",
                icon=":material/warning:",
            )
        else:
            if scope == "All":
                scope_rows = borrower_rows
                title = f"Top 20 Borrowers (as on {selected_date:%d %b %Y})"
            else:
                scope_rows = borrower_rows.loc[
                    borrower_rows["BR_SRV_TYPE"] == TOP_DEPOSITOR_SRV_TYPES[scope]
                ]
                title = (
                    f"{scope} Banking – Top 20 Borrowers "
                    f"(as on {selected_date:%d %b %Y})"
                )
            if scope_rows.empty:
                st.warning(
                    f"No {scope} borrower records were returned for "
                    f"{selected_date:%d %b %Y}.",
                    icon=":material/warning:",
                )
            else:
                borrower_table = _top_borrowers_table(scope_rows, loan_total)
                heading_column, download_column = st.columns(
                    [12, 1], vertical_alignment="bottom"
                )
                heading_column.html(f'<div class="dep-category">{escape(title)}</div>')
                download_column.download_button(
                    EXCEL_ICON,
                    data=_top_depositors_excel(borrower_table, title, "Top Borrowers"),
                    file_name=(
                        f"top_borrowers_{scope.lower()}_"
                        f"{selected_date:%Y%m%d}.xlsx"
                    ),
                    mime=EXCEL_MIME,
                    help="Download Excel",
                    key="top_borrowers_download",
                    width="content",
                )
                st.html(_top_borrowers_html(borrower_table))
