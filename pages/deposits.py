"""Scope-aware deposit analysis, reconciliation, and export."""

from datetime import date

import pandas as pd
import plotly.graph_objects as go  # type: ignore[reportMissingTypeStubs]
import streamlit as st

from config import COLORS
from src.components import insight_card, section_header
from src.deposit_distribution import build_nature_distribution
from src.distribution_view import render_distribution_meta
from src.filters import get_compare_date, get_date, get_scope
from src.metrics import cost_of_deposit, fdr_share, yield_on_finance
from src.repository import get_range
from src.tables import to_tidy_tables
from src.theme import ACCENTS, GRID, TEXT

_TYPE_ORDER = ("Conventional", "Islamic")
_NATURE_ORDER = (
    "Current",
    "Savings",
    "SND",
    "FDR",
    "Scheme",
    "Positive Balance",
    "Other",
)


def _scope_types(scope: str) -> tuple[str, ...]:
    if scope == "All":
        return _TYPE_ORDER
    if scope in _TYPE_ORDER:
        return (scope,)
    raise ValueError(f"Unsupported scope: {scope}")


def _on_date(frame: pd.DataFrame, report_date: date) -> pd.DataFrame:
    if "report_date" not in frame:
        raise ValueError("Tidy deposit table is missing report_date.")
    dates = pd.to_datetime(frame["report_date"], errors="raise").dt.date
    return frame.loc[dates.eq(report_date)].copy()


def _scoped_rows(
    tables: dict[str, pd.DataFrame],
    table_name: str,
    report_date: date,
    scope: str,
    *,
    top_level_only: bool = False,
) -> pd.DataFrame:
    if table_name not in tables:
        raise ValueError(f"Required tidy table is missing: {table_name}")
    frame = _on_date(tables[table_name], report_date)
    if not {"type", "metric", "value"}.issubset(frame.columns):
        raise ValueError(f"Tidy table {table_name!r} is missing type/metric/value.")
    frame = frame.loc[frame["type"].isin(_scope_types(scope))]
    if top_level_only:
        if "parent" not in frame:
            raise ValueError(
                f"Tidy table {table_name!r} is missing the parent column."
            )
        frame = frame.loc[frame["parent"].isna()]
    frame["value"] = pd.to_numeric(frame["value"], errors="raise").fillna(0)
    return frame


def _scope_totals(
    tables: dict[str, pd.DataFrame],
    report_date: date,
    scope: str,
) -> dict[str, float]:
    frame = _on_date(tables["kpi_totals"], report_date)
    if scope == "All":
        totals = frame.loc[
            frame["type"].isna() & frame["metric"].eq("Total deposits"), "value"
        ]
    else:
        totals = frame.loc[
            frame["type"].eq(scope) & frame["metric"].eq("Deposits"), "value"
        ]
    if totals.empty:
        raise ValueError(f"No {scope} deposit total exists for {report_date}.")
    total = float(pd.to_numeric(totals, errors="raise").fillna(0).sum())
    per_type = {}
    for segment_type in _scope_types(scope):
        typed = frame.loc[
            frame["type"].eq(segment_type) & frame["metric"].eq("Deposits"), "value"
        ]
        if typed.empty:
            raise ValueError(
                f"No {segment_type} deposit total exists for {report_date}."
            )
        per_type[segment_type] = float(
            pd.to_numeric(typed, errors="raise").fillna(0).sum()
        )
    return {"total": total, **per_type}


def _deposit_mix_figure(
    rows: pd.DataFrame,
    scope: str,
) -> go.Figure:
    figure = go.Figure()
    categories = ("CASA", "Term deposits")
    for segment_type in _scope_types(scope):
        typed = rows.loc[rows["type"].eq(segment_type)]
        if typed.empty:
            continue
        casa = float(
            typed.loc[typed["metric"].isin(("Current", "Savings", "SND")), "value"]
            .sum()
        )
        term = float(typed.loc[typed["metric"].isin(("FDR", "Scheme")), "value"].sum())
        figure.add_trace(  # type: ignore[reportUnknownMemberType]
            go.Bar(
                x=categories,
                y=(casa, term),
                name=segment_type,
                marker={
                    "color": COLORS[segment_type],
                    "cornerradius": 5,
                },
                hovertemplate=(
                    "<b>%{x}</b><br>%{y:,.2f} Crore"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(  # type: ignore[reportUnknownMemberType]
        title={"text": "CASA vs term deposits", "x": 0.02},
        barmode="stack" if scope == "All" else "group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        yaxis_title="BDT Crore",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
    )
    return figure


def _nature_figure(rows: pd.DataFrame, scope: str) -> go.Figure:
    colors = [
        ACCENTS["teal"],
        ACCENTS["violet"],
        ACCENTS["gold"],
        "#4E9BEF",
        "#8B7CF6",
        "#3DDC97",
        "#95A4BA",
    ]
    values: list[tuple[str, float]] = []
    for label in _NATURE_ORDER:
        amount = float(rows.loc[rows["metric"].eq(label), "value"].sum())
        if amount > 0:
            values.append((label, amount))
    figure = go.Figure(
        go.Treemap(
            labels=[label for label, _ in values],
            parents=[""] * len(values),
            values=[amount for _, amount in values],
            marker={
                "colors": [colors[_NATURE_ORDER.index(label)] for label, _ in values],
                "line": {"color": "#0F172A", "width": 2},
            },
            textinfo="label+value+percent root",
            textfont={"color": TEXT},
            hovertemplate="<b>%{label}</b><br>%{value:,.2f} Crore"
            "<br>%{percentRoot:.2%} of shown nature<extra></extra>",
        )
    )
    figure.update_layout(  # type: ignore[reportUnknownMemberType]
        title={"text": f"{scope} deposit nature", "x": 0.02},
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=380,
    )
    return figure


def _segment_figure(rows: pd.DataFrame, scope: str) -> go.Figure:
    grouped = (
        rows.groupby(["metric", "type"], as_index=False, sort=False)["value"]
        .sum()
    )
    order = (
        grouped.groupby("metric")["value"]
        .sum()
        .sort_values(ascending=True)
        .index.tolist()
    )
    figure = go.Figure()
    for segment_type in _scope_types(scope):
        typed = grouped.loc[grouped["type"].eq(segment_type)]
        typed = typed.set_index("metric").reindex(order).fillna(0).reset_index()
        figure.add_trace(  # type: ignore[reportUnknownMemberType]
            go.Bar(
                y=typed["metric"],
                x=typed["value"],
                name=segment_type,
                orientation="h",
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                hovertemplate=(
                    "<b>%{y}</b><br>%{x:,.2f} Crore"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(  # type: ignore[reportUnknownMemberType]
        title={"text": "Deposits by segment", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        xaxis_title="BDT Crore",
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=370,
    )
    return figure


def _corporate_figure(rows: pd.DataFrame, scope: str) -> go.Figure:
    figure = go.Figure()
    for segment_type in _scope_types(scope):
        typed = rows.loc[rows["type"].eq(segment_type)].copy()
        corporate_total = float(typed["value"].sum())
        typed["share"] = (
            typed["value"].div(corporate_total).mul(100)
            if corporate_total
            else 0.0
        )
        figure.add_trace(  # type: ignore[reportUnknownMemberType]
            go.Bar(
                x=typed["metric"],
                y=typed["value"],
                name=segment_type,
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                customdata=typed["share"],
                hovertemplate=(
                    "<b>%{x}</b><br>%{y:,.2f} Crore"
                    "<br>%{customdata:.2f}% of Corporate"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(  # type: ignore[reportUnknownMemberType]
        title={"text": "Corporate deposit units", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        yaxis_title="BDT Crore",
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
    )
    return figure


def _segment_change_figure(
    current: pd.DataFrame,
    previous: pd.DataFrame,
    scope: str,
) -> tuple[go.Figure, dict[str, float]]:
    change_rows: list[dict[str, str | float]] = []
    movers: dict[str, float] = {}
    for segment_type in _scope_types(scope):
        current_type = current.loc[current["type"].eq(segment_type)].set_index("metric")
        previous_type = previous.loc[previous["type"].eq(segment_type)].set_index(
            "metric"
        )
        labels = sorted(set(current_type.index) | set(previous_type.index))
        for label in labels:
            change = float(current_type["value"].get(label, 0)) - float(
                previous_type["value"].get(label, 0)
            )
            change_rows.append(
                {"metric": label, "type": segment_type, "change": change}
            )
            movers[f"{segment_type} · {label}"] = change
    change_frame = pd.DataFrame(change_rows)
    order = (
        change_frame.groupby("metric")["change"]
        .apply(lambda values: values.abs().max())
        .sort_values()
        .index.tolist()
    )
    figure = go.Figure()
    for segment_type in _scope_types(scope):
        typed = change_frame.loc[change_frame["type"].eq(segment_type)]
        typed = typed.set_index("metric").reindex(order).fillna(0).reset_index()
        figure.add_trace(  # type: ignore[reportUnknownMemberType]
            go.Bar(
                y=typed["metric"],
                x=typed["change"],
                name=segment_type,
                orientation="h",
                marker={"color": COLORS[segment_type], "cornerradius": 5},
                hovertemplate=(
                    "<b>%{y}</b><br>%{x:+,.2f} Crore"
                    "<extra>%{fullData.name}</extra>"
                ),
            )
        )
    figure.update_layout(  # type: ignore[reportUnknownMemberType]
        title={"text": "Change by segment", "x": 0.02},
        barmode="group",
        showlegend=scope == "All",
        xaxis_title="Change · BDT Crore",
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=370,
    )
    figure.add_vline(  # type: ignore[reportUnknownMemberType]
        x=0, line_color=GRID, line_width=1
    )
    return figure, movers


def _detail_table(
    nature: pd.DataFrame,
    segments: pd.DataFrame,
    units: pd.DataFrame,
    total_by_type: dict[str, float],
) -> pd.DataFrame:
    scope_total = total_by_type["total"]
    details: list[dict[str, object]] = []
    nature_rows = nature.loc[~nature["metric"].eq("CASA")]
    for row in nature_rows.itertuples(index=False):
        value = float(str(row.value))
        details.append(
            {
                "Category": "Nature",
                "Metric": row.metric,
                "Type": row.type,
                "Parent": "",
                "Amount (BDT Crore)": value,
                "Share of scope total (%)": (
                    value / scope_total * 100
                    if scope_total
                    else 0.0
                ),
                "Share of Corporate (%)": None,
            }
        )
    for row in segments.itertuples(index=False):
        value = float(str(row.value))
        details.append(
            {
                "Category": "Segment",
                "Metric": row.metric,
                "Type": row.type,
                "Parent": "",
                "Amount (BDT Crore)": value,
                "Share of scope total (%)": (
                    value / scope_total * 100
                    if scope_total
                    else 0.0
                ),
                "Share of Corporate (%)": None,
            }
        )
    for row in units.itertuples(index=False):
        value = float(str(row.value))
        corporate_total = float(
            units.loc[units["type"].eq(row.type), "value"].sum()
        )
        details.append(
            {
                "Category": "Corporate unit",
                "Metric": row.metric,
                "Type": row.type,
                "Parent": row.parent,
                "Amount (BDT Crore)": value,
                "Share of scope total (%)": (
                    value / scope_total * 100
                    if scope_total
                    else 0.0
                ),
                "Share of Corporate (%)": (
                    value / corporate_total * 100
                    if corporate_total
                    else 0.0
                ),
            }
        )
    return pd.DataFrame(details)


selected_date = get_date()
compare_date = get_compare_date()
scope = get_scope()
range_start = min(selected_date, compare_date) if compare_date else selected_date
range_end = max(selected_date, compare_date) if compare_date else selected_date
tables = to_tidy_tables(get_range(range_start, range_end, scope), scope)
total_by_type = _scope_totals(tables, selected_date, scope)
scope_total = total_by_type["total"]
compare_label = f"vs {compare_date:%d %b %Y}" if compare_date else "No comparison"

render_distribution_meta(
    scope,
    selected_date,
    build_nature_distribution(tables, selected_date, scope).total,
)

nature_rows = _scoped_rows(tables, "deposit_nature", selected_date, scope)
segment_rows = _scoped_rows(
    tables,
    "deposit_segment",
    selected_date,
    scope,
    top_level_only=True,
)
unit_rows = _scoped_rows(tables, "deposit_segment", selected_date, scope)
unit_rows = unit_rows.loc[unit_rows["parent"].eq("Corporate")]
fdr = fdr_share(tables, scope, selected_date, compare_date)
cod = cost_of_deposit(tables, scope, selected_date, compare_date)
yof = yield_on_finance(tables, scope, selected_date, compare_date)

with st.container(key="deposit_funding_header"):
    section_header("Funding mix", "Amounts shown in BDT Crore")
mix_column, nature_column = st.columns(2)
with mix_column:
    st.plotly_chart(
        _deposit_mix_figure(nature_rows, scope),
        width="stretch",
        alt=f"CASA and term deposit mix for {scope}",
        config={"displayModeBar": False},
    )
with nature_column:
    st.plotly_chart(
        _nature_figure(nature_rows, scope),
        width="stretch",
        alt=f"Nature-wise deposit treemap for {scope}",
        config={"displayModeBar": False},
    )

section_header("Deposits by segment", "Sorted by amount · Corporate units available")
drill_into_corporate = st.toggle(
    "Show Corporate Units 1–7",
    key="deposit_corporate_drill",
    disabled=unit_rows.empty,
)
segment_column, change_column = st.columns(2)
with segment_column:
    if drill_into_corporate:
        st.plotly_chart(
            _corporate_figure(unit_rows, scope),
            width="stretch",
            alt=f"Corporate deposit units for {scope}",
            config={"displayModeBar": False},
        )
        section_header("Corporate unit detail", "Share is calculated within Corporate")
        unit_table = unit_rows.copy()
        unit_table["Corporate share (%)"] = (
            unit_table.groupby("type")["value"].transform(
                lambda values: (
                    values.div(values.sum()).mul(100) if values.sum() else 0
                )
            )
        )
        st.dataframe(  # type: ignore[reportUnknownMemberType]
            unit_table[["type", "metric", "value", "Corporate share (%)"]].rename(
                columns={
                    "type": "Type",
                    "metric": "Unit",
                    "value": "Amount (BDT Crore)",
                }
            ),
            hide_index=True,
            width="stretch",
            alt="Corporate deposit units and their share of Corporate deposits",
        )
    else:
        st.plotly_chart(
            _segment_figure(segment_rows, scope),
            width="stretch",
            alt=f"Deposit balances by segment for {scope}",
            config={"displayModeBar": False},
        )
with change_column:
    if compare_date is not None:
        previous_segments = _scoped_rows(
            tables,
            "deposit_segment",
            compare_date,
            scope,
            top_level_only=True,
        )
        change_figure, movers = _segment_change_figure(
            segment_rows,
            previous_segments,
            scope,
        )
        st.plotly_chart(
            change_figure,
            width="stretch",
            alt=f"Deposit segment changes from {compare_date:%d %b %Y}",
            config={"displayModeBar": False},
        )
        if movers:
            biggest_mover, amount_change = max(
                movers.items(),
                key=lambda item: abs(item[1]),
            )
        else:
            biggest_mover, amount_change = "No segment movement data", 0.0
    else:
        st.info("A comparison date is required to show segment changes.")
        biggest_mover, amount_change = "No comparison date", 0.0

section_header("Pricing indicators", compare_label)
cod_column, yof_column = st.columns(2)
with cod_column:
    st.metric(
        "Cost of deposit",
        cod.formatted,
        cod.delta.formatted if cod.delta else None,
    )
with yof_column:
    st.metric(
        "Yield on finance",
        yof.formatted,
        yof.delta.formatted if yof.delta else None,
    )

with st.expander("Deposit detail", expanded=False):
    st.caption("Scope-filtered selected-date values")
    detail_data = _detail_table(
        nature_rows,
        segment_rows,
        unit_rows,
        total_by_type,
    )
    styled_detail = detail_data.style.bar(
        subset=["Amount (BDT Crore)"],
        color="rgba(25, 195, 177, 0.42)",
    )
    st.dataframe(  # type: ignore[reportUnknownMemberType]
        styled_detail,
        hide_index=True,
        width="stretch",
        alt=f"Scoped deposit nature, segment, and Corporate unit details for {scope}",
    )
    st.download_button(
        "Download scoped deposit data",
        data=detail_data.to_csv(index=False).encode("utf-8"),
        file_name=f"meghna_deposits_{selected_date.isoformat()}_{scope.lower()}.csv",
        mime="text/csv",
        icon=":material/download:",
    )

with st.expander("Deposit insights", expanded=False):
    top_segment_rows = segment_rows.groupby("metric", as_index=False)["value"].sum()
    top_segment: tuple[str, float] | None = None
    if not top_segment_rows.empty:
        top_position = int(top_segment_rows["value"].to_numpy(dtype=float).argmax())
        top_segment = (
            str(top_segment_rows["metric"].iloc[top_position]),
            float(top_segment_rows["value"].iloc[top_position]),
        )
    casa_amount = float(
        nature_rows.loc[
            nature_rows["metric"].isin(("Current", "Savings", "SND")), "value"
        ].sum()
    )
    casa_share = casa_amount / scope_total if scope_total else 0.0
    fdr_amount = float(nature_rows.loc[nature_rows["metric"].eq("FDR"), "value"].sum())
    fdr_share_actual = fdr_amount / scope_total if scope_total else 0.0
    insight_messages = [
        (
            f"{top_segment[0]} is the largest reported deposit segment at "
            f"{top_segment[1]:,.2f} Crore."
            if top_segment is not None
            else "No segment data is available for this date."
        ),
        f"CASA component share is {casa_share:.2%} of scoped deposits.",
        f"FDR balances are {fdr_share_actual:.2%} of scoped deposits "
        f"({fdr.formatted} metric uses reported FDR balances).",
        f"The largest segment movement is {biggest_mover}: {amount_change:+,.2f} Crore "
        f"{'since ' + compare_date.strftime('%d %b %Y') if compare_date else ''}.",
    ]
    for message in insight_messages:
        insight_card(message, "Deposit insight")
