"""Reusable executive dashboard presentation components."""

from __future__ import annotations

from datetime import datetime
from html import escape
from math import isfinite
from typing import Sequence

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import COLORS, PROJECT_ROOT
from src.metrics import MetricDelta
from src.repository import refresh_data
from src.theme import ACCENTS, THEME_STORAGE_KEY

_STATUS_COLORS = {
    "good": ACCENTS["green"],
    "watch": ACCENTS["gold"],
    "risk": ACCENTS["red"],
}
_TYPE_ORDER = ("Conventional", "Islamic")

_NIGHT_MODE_HTML = """
<div class="nm-row">
  <svg class="nm-icon nm-icon-moon" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
    <path fill="currentColor" d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>
  </svg>
  <svg class="nm-icon nm-icon-sun" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
    <circle cx="12" cy="12" r="4.2" fill="currentColor"/>
    <g stroke="currentColor" stroke-width="2" stroke-linecap="round">
      <path d="M12 2.5v2.6M12 18.9v2.6M2.5 12h2.6M18.9 12h2.6M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/>
    </g>
  </svg>
  <span class="nm-label">Night Mode</span>
  <button class="nm-switch" type="button" role="switch" aria-label="Night Mode">
    <span class="nm-knob"></span>
  </button>
</div>
"""

# Not style-isolated: the toggle must set data-theme on <html>, which the
# global stylesheet uses to switch the whole application between themes.
_NIGHT_MODE_JS = f"""
const STORAGE_KEY = "{THEME_STORAGE_KEY}";

function savedTheme() {{
  try {{
    return localStorage.getItem(STORAGE_KEY) === "light" ? "light" : "dark";
  }} catch (error) {{
    return "dark";
  }}
}}

export default function ({{ parentElement }}) {{
  const row = parentElement.querySelector(".nm-row");
  const toggle = parentElement.querySelector(".nm-switch");
  if (!row || !toggle) return;

  const render = (theme) => {{
    document.documentElement.setAttribute("data-theme", theme);
    toggle.setAttribute("aria-checked", String(theme === "dark"));
  }};

  render(savedTheme());
  row.onclick = () => {{
    const next = savedTheme() === "dark" ? "light" : "dark";
    try {{
      localStorage.setItem(STORAGE_KEY, next);
    }} catch (error) {{}}
    render(next);
  }};
}}
"""

_NIGHT_MODE = st.components.v2.component(
    "meghna_night_mode_toggle",
    html=_NIGHT_MODE_HTML,
    js=_NIGHT_MODE_JS,
    isolate_styles=False,
)


def render_animated_title(*, compact: bool = False) -> None:
    """Render the current page title in a single horizontally moving strip."""

    title = escape(st.session_state["animated_page_title"])
    classes = "animated-page-title is-compact" if compact else "animated-page-title"
    st.html(
        f'<div class="{classes}" role="heading" aria-level="2">'
        f'<span class="animated-page-title__text">{title}</span></div>'
    )


def render_page_heading(title: str, unit: str) -> None:
    """Render the shared executive dashboard heading."""

    logo_path = PROJECT_ROOT / "assets" / "logo.png"
    if not logo_path.is_file():
        raise FileNotFoundError(f"Dashboard logo was not found: {logo_path}")
    logo_column, title_column = st.columns([0.08, 0.92], vertical_alignment="center")
    with logo_column:
        st.image(str(logo_path), alt="Meghna Bank mark", width=56)
    with title_column:
        st.markdown(
            '<div class="brand-kicker">MEGHNA BANK PLC</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<h1 class="brand-title">{escape(title)}</h1>'
            f'<div class="brand-subtitle">Daily Business Intelligence'
            f" · Reporting unit: {escape(unit)}</div>",
            unsafe_allow_html=True,
        )


def section_header(title: str, subtitle: str | None = None) -> None:
    """Render a compact, consistently styled section heading."""

    extra = f"<span>{escape(subtitle)}</span>" if subtitle else ""
    st.markdown(
        f'<div class="section-header"><h2>{escape(title)}</h2>{extra}</div>',
        unsafe_allow_html=True,
    )


def badge(label: str, tone: str = "teal") -> str:
    """Return a safe inline badge for embedding in an HTML component."""

    if tone not in {"teal", "gold", "violet", "muted"}:
        raise ValueError(f"Unsupported badge tone: {tone}")
    return f'<span class="mb-badge {tone}">{escape(label)}</span>'


def date_chip(label: str, latest: bool, connected: bool = True) -> None:
    """Show whether the selected reporting date is the latest available.

    The latest chip is green when the database is connected and red otherwise.
    """

    chip_class = "historical"
    if latest:
        chip_class = "latest" if connected else "latest disconnected"
    st.markdown(
        f'<span class="date-chip {chip_class}">{escape(label)}</span>',
        unsafe_allow_html=True,
    )


def _sparkline(values: Sequence[float] | None, color: str) -> str:
    if not values:
        return ""
    finite_values = [float(value) for value in values if isfinite(float(value))]
    if not finite_values:
        return ""
    low, high = min(finite_values), max(finite_values)
    span = high - low or 1
    points = " ".join(
        f"{index * 100 / max(len(finite_values) - 1, 1):.1f},"
        f"{28 - (value - low) * 24 / span:.1f}"
        for index, value in enumerate(finite_values)
    )
    return (
        f'<svg class="kpi-sparkline" viewBox="0 0 100 30" aria-hidden="true">'
        f'<polyline points="{points}" fill="none" stroke="{color}" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    )


def kpi_card(
    title: str,
    value: str,
    delta: MetricDelta | str | None = None,
    compare_label: str | None = None,
    status: str = "good",
    sparkline: Sequence[float] | None = None,
    badge_label: str | None = None,
    href: str | None = None,
) -> None:
    """Render a themed KPI card with optional comparison, sparkline, and drill-down link."""

    if status not in _STATUS_COLORS:
        raise ValueError(f"Unsupported KPI status: {status}")
    delta_text = delta.formatted if isinstance(delta, MetricDelta) else delta
    delta_html = ""
    if delta_text:
        # Green for positive (+), red for negative (-)
        delta_status = status
        if isinstance(delta, MetricDelta):
            if delta.absolute > 0:
                delta_status = "good"
            elif delta.absolute < 0:
                delta_status = "risk"
        elif isinstance(delta_text, str):
            clean_str = delta_text.strip()
            if clean_str.startswith("+") or " (+" in clean_str:
                delta_status = "good"
            elif clean_str.startswith("-") or " (-" in clean_str:
                delta_status = "risk"
        delta_html = (
            f'<span class="kpi-delta {delta_status}">{escape(str(delta_text))}</span>'
        )
    compare_html = (
        f"<span>{escape(compare_label)}</span>" if compare_label else ""
    )
    badge_html = badge(badge_label, "muted") if badge_label else ""
    accent = _STATUS_COLORS[status]
    sparkline_html = _sparkline(sparkline, accent)
    card_html = (
        f'<div class="kpi-card" style="--kpi-accent:{accent}">'
        f'<div class="kpi-title">{escape(title)}{badge_html}</div>'
        f'<div class="kpi-value">{escape(value)}</div>'
        f'<div class="kpi-foot">{delta_html}{compare_html}{sparkline_html}</div>'
        "</div>"
    )
    if href:
        card_html = (
            f'<a class="kpi-link" href="{escape(href, quote=True)}" target="_self" '
            f'aria-label="Open {escape(title, quote=True)} details">{card_html}</a>'
        )
    st.html(card_html)


def insight_card(text: str, title: str = "Insight") -> None:
    """Render a concise highlighted insight."""

    st.markdown(
        f'<div class="insight-card"><strong>{escape(title)}</strong><br>'
        f"{escape(text)}</div>",
        unsafe_allow_html=True,
    )


def skeleton_loader(count: int = 1) -> None:
    """Render placeholder cards while an optional asynchronous section loads."""

    if count < 1:
        raise ValueError("Skeleton count must be at least one.")
    columns = st.columns(count)
    for column in columns:
        with column:
            st.markdown(
                '<div class="skeleton" aria-label="Loading content"></div>',
                unsafe_allow_html=True,
            )


def scope_chart(
    frame: pd.DataFrame,
    scope: str,
    title: str,
    *,
    stacked: bool = False,
    horizontal: bool = False,
    amount_unit: str = "BDT Crore",
) -> go.Figure:
    """Build a consistent one- or two-series chart from tidy metric rows."""

    if scope not in {"All", "Conventional", "Islamic"}:
        raise ValueError(f"Unsupported scope: {scope}")
    required = {"type", "metric", "value"}
    missing = required.difference(frame.columns)
    if missing:
        raise ValueError("Chart data is missing columns: " + ", ".join(sorted(missing)))
    types = _TYPE_ORDER if scope == "All" else (scope,)
    selected = frame.loc[frame["type"].isin(types)].copy()
    if selected.empty:
        raise ValueError(f"No chart data available for scope {scope!r}.")
    selected["value"] = pd.to_numeric(selected["value"], errors="raise").fillna(0)
    fig = go.Figure()
    for segment_type in types:
        series = selected.loc[selected["type"].eq(segment_type)]
        if series.empty:
            continue
        color = COLORS[segment_type]
        if horizontal:
            fig.add_trace(
                go.Bar(
                    y=series["metric"],
                    x=series["value"],
                    name=segment_type,
                    orientation="h",
                    marker={"color": color, "cornerradius": 5},
                    hovertemplate=(
                        f"<b>%{{y}}</b><br>%{{x:,.2f}} {amount_unit}"
                        "<extra>%{fullData.name}</extra>"
                    ),
                )
            )
        else:
            fig.add_trace(
                go.Bar(
                    x=series["metric"],
                    y=series["value"],
                    name=segment_type,
                    marker={"color": color, "cornerradius": 5},
                    hovertemplate=(
                        f"<b>%{{x}}</b><br>%{{y:,.2f}} {amount_unit}"
                        "<extra>%{fullData.name}</extra>"
                    ),
                )
            )
    fig.update_layout(
        title={"text": escape(title), "x": 0.02, "xanchor": "left"},
        barmode="stack" if stacked and scope == "All" else "group",
        showlegend=scope == "All",
        legend={"orientation": "h", "y": 1.08, "x": 1, "xanchor": "right"},
        xaxis_title=None if horizontal else None,
        yaxis_title=None,
        margin={"l": 8, "r": 8, "t": 55, "b": 8},
        height=330,
    )
    if horizontal:
        fig.update_yaxes(autorange="reversed")
    return fig


def render_app_sidebar(
    source: str,
    last_refresh: datetime,
) -> None:
    """Render source status, the refresh action, and the Night Mode toggle."""

    with st.sidebar.container(key="sidebar-refresh"):
        st.caption(f"Last refresh · {last_refresh:%d %b %Y, %H:%M:%S}")
        if st.button(
            "Refresh data",
            icon=":material/refresh:",
            width="stretch",
            key="sidebar_refresh_data",
        ):
            refresh_data()
            st.session_state["last_refresh_at"] = datetime.now().astimezone()
            for key in (
                "channel_analysis_loaded_date",
                "channel_analysis_rows",
                "channel_analysis_error",
                "top_depositors_loaded_date",
                "top_depositors_rows",
                "top_depositors_error",
                "top_borrowers_loaded_date",
                "top_borrowers_rows",
                "top_borrowers_error",
            ):
                st.session_state.pop(key, None)
            st.rerun()
    with st.sidebar.container(key="sidebar-night-mode"):
        _NIGHT_MODE(key="night_mode_toggle")
