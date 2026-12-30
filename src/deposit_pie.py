"""Interactive, source-backed deposit breakdowns."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape
from numbers import Real

import plotly.graph_objects as go
import pandas as pd
import streamlit as st

from config import UNIT
from src.components import section_header
from src.deposit_distribution import CASA_PARTS, CORPORATE_UNITS, Distribution, scope_types

MAIN_CATEGORIES = (
    "Total CASA",
    "FDR",
    "Scheme",
    "Positive Balance (Loans & Credit Card)",
    "Other Deposit",
)
PIE_COLORS = ("#19C3B1", "#7C6CF2", "#F5B942", "#FF5C6C", "#579BFF", "#E777D2", "#85C456")
CHART_HEIGHT = 360


@dataclass(frozen=True)
class DepositNode:
    name: str
    amount: float
    children: tuple[DepositNode, ...] = ()
    details: tuple[tuple[str, float, float], ...] = ()


def _category(rows: pd.DataFrame, types: tuple[str, ...], label: str) -> DepositNode:
    def amount(column: str) -> float:
        value = rows.at[label, column]
        if not isinstance(value, Real):
            raise TypeError(f"Non-numeric deposit amount for {label}: {column}")
        return float(value)

    details = tuple(
        (
            segment_type,
            amount(f"{segment_type} Amount"),
            amount(f"{segment_type} %"),
        )
        for segment_type in types
    )
    children = (
        tuple(
            DepositNode(segment_type, value, details=((segment_type, value, percent),))
            for segment_type, value, percent in details
        )
        if len(types) > 1
        else ()
    )
    return DepositNode(label, amount("Consolidated Amount"), children, details)


def build_deposit_tree(distribution: Distribution, scope: str) -> DepositNode:
    """Build only breakdowns supported by the nature distribution."""

    rows = distribution.table.set_index("Particulars")
    types = scope_types(scope)
    casa_details = _category(rows, types, "Total CASA")
    casa = DepositNode(
        "Total CASA",
        casa_details.amount,
        tuple(_category(rows, types, label) for label in CASA_PARTS),
        casa_details.details,
    )
    return DepositNode(
        "Total Deposit",
        distribution.total,
        (casa, *(_category(rows, types, label) for label in MAIN_CATEGORIES[1:])),
    )


def build_segment_tree(distribution: Distribution, scope: str) -> DepositNode:
    """Build segment and Corporate-unit breakdowns from distribution rows."""

    rows = distribution.table.set_index("Particulars")
    types = scope_types(scope)
    categories = []
    for label in distribution.table.loc[
        distribution.table["Kind"].isin(("item", "subtotal")), "Particulars"
    ]:
        category = _category(rows, types, label)
        if label == "Corporate":
            category = DepositNode(
                category.name,
                category.amount,
                tuple(_category(rows, types, unit) for _, unit in CORPORATE_UNITS),
                category.details,
            )
        categories.append(category)
    return DepositNode("Total Deposit", distribution.total, tuple(categories))


def build_maturity_tree(distribution: Distribution, scope: str) -> DepositNode:
    """Build the maturity buckets and available banking-type breakdowns."""

    rows = distribution.table.set_index("Particulars")
    types = scope_types(scope)
    labels = distribution.table.loc[distribution.table["Kind"].eq("item"), "Particulars"]
    return DepositNode(
        "Maturity bucket total",
        distribution.total,
        tuple(_category(rows, types, label) for label in labels),
    )


def _ratio(amount: float, total: float) -> float | None:
    return 100 * amount / total if total else None


def _slice_text(node: DepositNode) -> str:
    lines = [node.name, f"{node.amount:,.2f} Cr"]
    for segment_type, value, percent in node.details:
        short = "Conv" if segment_type == "Conventional" else "Isl"
        lines.append(f"{short}: {value:,.2f} Cr · {percent:.2f}%")
    return "<br>".join(lines)


def _navigate(key: str, path: tuple[str, ...]) -> None:
    st.session_state[f"{key}_path"] = path
    st.session_state[f"{key}_revision"] += 1


def render_nature_pie(
    distribution: Distribution, scope: str, selected_date: date, bar_chart: go.Figure
) -> None:
    """Render the nature-wise pie and bar chart."""
    _render_pie(
        build_deposit_tree(distribution, scope), scope, selected_date,
        bar_chart, "nature_pie", "By Deposit Type",
    )


def render_segment_pie(
    distribution: Distribution, scope: str, selected_date: date, bar_chart: go.Figure
) -> None:
    """Render the business-segment pie and bar chart."""
    _render_pie(
        build_segment_tree(distribution, scope), scope, selected_date,
        bar_chart, "segment_pie", "By Business Segment",
    )


def render_maturity_pie(
    distribution: Distribution, scope: str, selected_date: date, bar_chart: go.Figure
) -> None:
    """Render the time-deposit maturity pie and bar chart."""
    _render_pie(
        build_maturity_tree(distribution, scope), scope, selected_date,
        bar_chart, "maturity_pie", "By Maturity", "maturity bucket total",
    )


def _render_pie(
    root: DepositNode, scope: str, selected_date: date,
    bar_chart: go.Figure, key: str, bar_title: str,
    total_description: str = "total deposits",
) -> None:
    context = (selected_date, scope)
    if st.session_state.get(f"{key}_context") != context:
        st.session_state[f"{key}_context"] = context
        st.session_state[f"{key}_path"] = ()
        st.session_state[f"{key}_revision"] = 0

    path: tuple[str, ...] = st.session_state[f"{key}_path"]
    current = root
    parent = root
    for name in path:
        parent = current
        current = next(child for child in current.children if child.name == name)

    if path:
        back, home = st.columns(2)
        with back:
            if st.button("Back one level", icon=":material/arrow_back:"):
                _navigate(key, path[:-1])
                st.rerun()
        with home:
            if st.button("Main deposit chart", icon=":material/home:"):
                _navigate(key, ())
                st.rerun()
        st.caption(" / ".join((root.name, *path)))

        share_parent = _ratio(current.amount, parent.amount)
        share_total = _ratio(current.amount, root.amount)
        if share_parent is None or share_total is None:
            share_text = "Percentage unavailable: the relevant total is zero."
        else:
            share_text = (
                f"{share_parent:.2f}% of parent"
                f" · {share_total:.2f}% of {total_description}"
            )
        st.markdown(f"**{current.name}** · {current.amount:,.2f} {UNIT} · {share_text}")

    slices = current.children or (current,)
    revision = st.session_state[f"{key}_revision"]
    pie_side, bar_side = st.columns(2)
    with bar_side:
        section_header(bar_title)
        bar_chart.update_layout(height=CHART_HEIGHT)
        trace = bar_chart.data[0]
        bar_values = [float(value) for value in trace.x]
        lower = min(0.0, *bar_values)
        upper = max(0.0, *bar_values)
        if lower != upper:
            bar_chart.update_xaxes(range=[lower * 1.15, upper + (upper - lower) * 0.4])
        bar_chart.update_yaxes(
            tickmode="array",
            tickvals=list(trace.y),
            ticktext=[
                label.replace(" (Loans & Credit Card)", "<br>(Loans & Credit Card)")
                for label in trace.y
            ],
        )
        st.plotly_chart(
            bar_chart,
            width="stretch",
            alt=f"{bar_title} bar chart of consolidated amounts in {UNIT}",
            config={"displayModeBar": False, "responsive": True},
        )
    with pie_side:
        section_header("Deposit composition")
        if any(item.amount < 0 for item in slices):
            st.warning(
                "A pie chart cannot represent negative deposit amounts. "
                "Use the distribution table to explore the reported values."
            )
        elif sum(item.amount for item in slices) == 0:
            st.info("There are no nonzero amounts to display in this pie chart.")
        else:
            total = sum(item.amount for item in slices)
            small_slices = [
                (item, color)
                for item, color in zip(slices, PIE_COLORS)
                if item.amount / total < 0.1 and item.name != "Other Deposit"
            ]
            footer_height = 22 * len(small_slices)
            plot_height = CHART_HEIGHT - 20
            # A single-level sunburst renders as a pie and supports Streamlit click events.
            figure = go.Figure(
                go.Sunburst(
                    ids=[item.name for item in slices],
                    labels=[item.name for item in slices],
                    parents=[""] * len(slices),
                    values=[item.amount for item in slices],
                    domain={"y": [footer_height / plot_height, 1]},
                    text=[
                        _slice_text(item)
                        if item.amount / total >= 0.25
                        else "Liability<br>and Wealth"
                        if item.name == "Liability and Wealth"
                        else "Other<br>Deposit"
                        if item.name == "Other Deposit" and item.amount / total < 0.1
                        else item.name.replace(" (Cash Management)", "")
                        if item.amount / total < 0.1
                        else f"{item.name.replace(' (Cash Management)', '')}<br>{item.amount:,.2f} Cr"
                        for item in slices
                    ],
                    customdata=[_slice_text(item) for item in slices],
                    texttemplate="%{text}",
                    insidetextorientation="horizontal",
                    insidetextfont={"size": 12, "color": "#101827"},
                    marker={"colors": PIE_COLORS[:len(slices)]},
                    sort=False,
                    hovertemplate="%{customdata}<br>%{percentRoot:.2%} of this breakdown<extra></extra>",
                )
            )
            figure.update_layout(
                height=CHART_HEIGHT,
                margin={"l": 10, "r": 10, "t": 10, "b": 10},
                uniformtext={"minsize": 8, "mode": "hide"},
                annotations=[
                    {
                        "x": 0,
                        "y": (footer_height - 11 - 22 * index) / plot_height,
                        "xref": "paper",
                        "yref": "paper",
                        "xanchor": "left",
                        "yanchor": "middle",
                        "showarrow": False,
                        "font": {"size": 11},
                        "text": (
                            f'<span style="color:{color}">■</span> '
                            f"{escape(item.name)} · {item.amount:,.2f} Cr"
                        ),
                    }
                    for index, (item, color) in enumerate(small_slices)
                ],
            )
            event = st.plotly_chart(
                figure,
                key=f"{key}_chart_{revision}",
                on_select="rerun",
                selection_mode="points",
                width="stretch",
                alt=f"Deposit breakdown for {current.name}",
                config={"displayModeBar": False, "responsive": True},
            )
            if current.children and event.selection.points:
                point = event.selection.points[-1]
                index = point.get("point_number")
                if isinstance(index, int) and 0 <= index < len(current.children):
                    _navigate(key, (*path, current.children[index].name))
                    st.rerun()
                st.warning("Unable to identify the selected slice. Please try again.")
            st.html(
                '<div class="nature-pie-legend">'
                + "".join(
                    f'<span><i style="background:{color}"></i>{escape(item.name)}</span>'
                    for item, color in zip(slices, PIE_COLORS)
                )
                + "</div>"
            )

    if not current.children:
        st.caption("No further breakdown is available in the current data source.")
