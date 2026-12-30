"""Executive dashboard design tokens and theme loading."""

from pathlib import Path

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

from config import COLORS, PROJECT_ROOT

BACKGROUND = "#080E1A"
SURFACE = "#0F172A"
ACCENTS = {
    "teal": "#19C3B1",
    "gold": "#F5B942",
    "violet": "#7C6CF2",
    "red": "#FF5C6C",
    "green": "#3DDC97",
}
TEXT = "#F0F4FC"
MUTED = "#8B9BB5"
GRID = "rgba(255,255,255,0.06)"
THEME_STORAGE_KEY = "meghna-bi-theme"

# Applies the saved theme before the sidebar renders, so full page loads
# (refresh, navigation links) do not flash the default dark theme.
_THEME_BOOT_SCRIPT = f"""<script>
try {{
  document.documentElement.setAttribute(
    "data-theme",
    localStorage.getItem("{THEME_STORAGE_KEY}") === "light" ? "light" : "dark"
  );
}} catch (error) {{}}
</script>"""


def register_plotly_template() -> None:
    """Register the shared dark Plotly chart style with glassmorphism aesthetics."""

    pio.templates["meghna_dark"] = go.layout.Template(
        layout=go.Layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font={"family": "Inter, -apple-system, sans-serif", "color": TEXT, "size": 12},
            colorway=[COLORS["Conventional"], COLORS["Islamic"], ACCENTS["violet"]],
            xaxis={
                "gridcolor": GRID,
                "linecolor": GRID,
                "zerolinecolor": GRID,
                "tickfont": {"color": MUTED, "size": 11},
            },
            yaxis={
                "gridcolor": GRID,
                "linecolor": GRID,
                "zerolinecolor": GRID,
                "tickfont": {"color": MUTED, "size": 11},
            },
            legend={
                "font": {"color": TEXT, "size": 11},
                "bgcolor": "rgba(0,0,0,0)",
            },
            hoverlabel={
                "bgcolor": "rgba(15, 23, 42, 0.92)",
                "bordercolor": "rgba(255,255,255,0.12)",
                "font": {"color": TEXT, "family": "Inter, sans-serif", "size": 12},
            },
            hovermode="x unified",
            margin={"l": 8, "r": 8, "t": 48, "b": 8},
        )
    )
    pio.templates.default = "meghna_dark"


def apply_theme() -> None:
    """Load the project stylesheet and register shared Plotly styling."""

    stylesheet = PROJECT_ROOT / "assets" / "style.css"
    if not stylesheet.is_file():
        raise FileNotFoundError(f"Dashboard stylesheet was not found: {stylesheet}")
    st.markdown(
        f"<style>{stylesheet.read_text(encoding='utf-8')}</style>",
        unsafe_allow_html=True,
    )
    with st.container(key="theme-boot"):
        st.html(_THEME_BOOT_SCRIPT, unsafe_allow_javascript=True)
    register_plotly_template()
