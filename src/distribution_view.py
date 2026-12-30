"""Shared Streamlit layout for the Deposit and Loans & Advances distribution pages."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import date
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import UNIT
from src.components import kpi_card, section_header
from src.deposit_distribution import Distribution, scope_types
from src.exports import build_workbook
from src.filters import nav_query_params
from src.theme import GRID, MUTED, TEXT


def _amount(value: float) -> str:
    return f"{value:,.2f}"


def _pct(value: float) -> str:
    return f"{value:.2f}%"


def _scope_line(row: pd.Series, segment_type: str) -> str:
    short = "Conv" if segment_type == "Conventional" else "Isl"
    amount = row[f"{segment_type} Amount"]
    return f"{short}: {_amount(amount)} Cr · {_pct(row[f'{segment_type} %'])}"


def _cards(
    distribution: Distribution, labels: Sequence[str], scope: str, columns: int
) -> None:
    rows = distribution.table.set_index("Particulars", drop=False)
    for start in range(0, len(labels), columns):
        for column, label in zip(
            st.columns(columns), labels[start : start + columns]
        ):
            row = rows.loc[label]
            lines = [_scope_line(row, segment_type) for segment_type in scope_types(scope)]
            with column:
                kpi_card(
                    label,
                    f"{row['Consolidated Amount']:,.2f} Cr",
                    lines[0],
                    lines[1] if len(lines) > 1 else None,
                    status="good",
                )


def _table_html(distribution: Distribution, scope: str) -> str:
    types = scope_types(scope)
    head = ["<th>Particulars</th>"]
    for segment_type in types:
        head.append(f"<th>{segment_type} %</th><th>{segment_type} ({UNIT})</th>")
    if scope == "All":
        head.append(f"<th>Consolidated %</th><th>Consolidated ({UNIT})</th>")
    body = []
    for _, row in distribution.table.iterrows():
        cells = [f'<td class="dist-name">{escape(str(row["Particulars"]))}</td>']
        for segment_type in types:
            cells.append(
                f"<td>{_pct(row[f'{segment_type} %'])}</td>"
                f"<td>{_amount(row[f'{segment_type} Amount'])}</td>"
            )
        if scope == "All":
            cells.append(
                f"<td>{_pct(row['Consolidated %'])}</td>"
                f"<td>{_amount(row['Consolidated Amount'])}</td>"
            )
        body.append(f'<tr class="dist-{row["Kind"]}">{"".join(cells)}</tr>')
    return (
        '<div class="dist-wrap"><table class="dist-table"><thead><tr>'
        f'{"".join(head)}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
    )


def _export_table(distribution: Distribution, scope: str) -> pd.DataFrame:
    columns = ["Particulars"]
    for segment_type in scope_types(scope):
        columns.extend((f"{segment_type} Amount", f"{segment_type} %"))
    if scope == "All":
        columns.extend(("Consolidated Amount", "Consolidated %"))
    return distribution.table.loc[:, columns]


def _distribution_chart(
    distribution: Distribution, labels: Sequence[str], accent: str
) -> go.Figure:
    rows = distribution.table.set_index("Particulars", drop=False)
    amounts = [float(rows.loc[label, "Consolidated Amount"]) for label in labels]
    ordered = sorted(zip(amounts, labels))
    figure = go.Figure(
        go.Bar(
            orientation="h",
            x=[amount for amount, _ in ordered],
            y=[label for _, label in ordered],
            text=[f"{amount:,.2f}" for amount, _ in ordered],
            textposition="outside",
            cliponaxis=False,
            marker={"color": accent},
            hovertemplate="<b>%{y}</b><br>%{x:,.2f} Crore<extra></extra>",
        )
    )
    figure.update_layout(
        height=max(220, 44 * len(ordered)),
        margin={"l": 8, "r": 56, "t": 8, "b": 8},
        xaxis={"title": {"text": UNIT, "font": {"color": MUTED}}, "gridcolor": GRID},
        yaxis={"automargin": True, "tickfont": {"color": TEXT}},
    )
    figure.update_layout(showlegend=False, hovermode="closest", bargap=0.35)
    return figure


def _reconciliation(distribution: Distribution, total_label: str) -> None:
    if distribution.reconciled:
        st.caption(
            f"Reconciled with {total_label} · {distribution.total:,.2f} {UNIT}"
        )
        return
    details = "; ".join(
        f"{check.name} (expected {check.expected:,.2f}, "
        f"got {check.actual:,.2f}, difference {check.difference:+,.2f})"
        for check in distribution.checks
        if not check.ok
    )
    st.warning(
        f"Does not reconcile with {total_label}: {details}",
        icon=":material/warning:",
    )


def render_distribution_meta(scope: str, selected_date: date, total: float) -> None:
    """Render the selected scope, reporting date, and distribution total."""
    st.html(
        '<div class="dist-meta" style="display:flex;flex-wrap:wrap;'
        'justify-content:flex-end;align-items:center;gap:0.4rem 0.9rem;">'
        f'<span class="mb-badge teal">Selected parameter: {escape(scope)}</span>'
        '<span class="dist-asof" style="color:#93a1b5;font-size:0.68rem;">'
        f"As on {selected_date:%d %b %Y}</span>"
        '<span class="dist-asof" style="color:#93a1b5;font-size:0.68rem;">'
        f"{escape(scope)} · {total:,.2f} {UNIT}</span>"
        "</div>"
    )


def render_distribution_page(
    *,
    distribution: Distribution,
    scope: str,
    selected_date: date,
    labels: Sequence[str],
    chart_labels: Sequence[str],
    accent: str,
    heading: str,
    note: str,
    chart_title: str,
    total_label: str,
    file_prefix: str,
    render_switch: Callable[[], None],
    next_page: st.Page | None = None,
    wide_switch: bool = False,
    custom_content: Callable[[], None] | None = None,
) -> None:
    """Render the meta line, switch, cards beside the chart, and the table."""

    with st.container(key="dist_summary"):
        render_distribution_meta(scope, selected_date, distribution.total)

    if wide_switch:
        st.markdown(
            f'<div class="dist-note">{escape(note)}</div>',
            unsafe_allow_html=True,
            text_alignment="right",
        )
        with st.container(key="dist_categories_header"):
            with st.container(
                horizontal=True,
                wrap=False,
                vertical_alignment="center",
                gap="small",
                key="loan_view_header",
            ):
                st.markdown(
                    f'<div class="section-header"><h2>{escape(heading)}</h2></div>',
                    unsafe_allow_html=True,
                    width="content",
                )
                render_switch()
    else:
        with st.container(key="dist_categories_header"):
            with st.container(
                horizontal=True,
                wrap=True,
                vertical_alignment="center",
                gap="small",
                key="dist_categories_title",
            ):
                st.markdown(
                    f'<div class="section-header"><h2>{escape(heading)}</h2></div>',
                    unsafe_allow_html=True,
                    width="content",
                )
                render_switch()
                st.markdown(
                    f'<div class="dist-note">{escape(note)}</div>',
                    unsafe_allow_html=True,
                    width="content",
                )

    if custom_content is not None:
        custom_content()
    else:
        card_side, chart_side = st.columns([0.58, 0.42])
        with card_side:
            _cards(distribution, labels, scope, 3)
        with chart_side, st.container(key="dist_chart_side"):
            section_header(chart_title)
            st.plotly_chart(
                _distribution_chart(distribution, chart_labels, accent),
                width="stretch",
                alt=f"{chart_title} bar chart of consolidated amounts in {UNIT}",
                config={"displayModeBar": False, "responsive": True},
            )

    if next_page is not None:
        with st.container(key="dist_next_row"):
            _, next_column = st.columns([0.86, 0.14])
            with next_column, st.container(key="next_page_link"):
                st.page_link(
                    next_page,
                    label="Next",
                    icon=":material/arrow_forward:",
                    icon_position="right",
                    query_params=nav_query_params(),
                )

    with st.container(key="dist_table_header"):
        table_header, table_actions = st.columns(
            [0.55, 0.45], vertical_alignment="center"
        )
        with table_header:
            section_header("Distribution table")
        with table_actions:
            show_table = st.session_state.get("show_distribution_table", True)
            with st.container(
                horizontal=True,
                horizontal_alignment="right",
                vertical_alignment="center",
                gap="small",
                key="dist_actions",
            ):
                st.html(f'<span class="dist-caption">Amounts in {UNIT}</span>')
                st.download_button(
                    " ",
                    data=build_workbook(
                        {"Distribution": _export_table(distribution, scope)}
                    ),
                    file_name=(
                        f"{file_prefix}_{selected_date:%Y%m%d}_{scope.lower()}.xlsx"
                    ),
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="distribution_excel",
                    icon=":material/download:",
                    help="Download as Excel",
                    width="content",
                )
                st.button(
                    " ",
                    key="show_distribution_table_toggle",
                    icon=":material/expand_less:"
                    if show_table
                    else ":material/expand_more:",
                    help="Hide table" if show_table else "Show table",
                    on_click=lambda: st.session_state.update(
                        show_distribution_table=not st.session_state.get(
                            "show_distribution_table", True
                        )
                    ),
                    width="content",
                )
    if show_table:
        st.html(_table_html(distribution, scope))
    _reconciliation(distribution, total_label)
