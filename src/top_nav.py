"""Navigation links and optional grouped dropdowns."""

from __future__ import annotations

from collections.abc import Sequence
from html import escape
from urllib.parse import urlencode

import streamlit as st

from src.filters import nav_query_params

NavGroup = tuple[str, Sequence[st.Page]]
NavEntry = st.Page | NavGroup


def _link(page: st.Page, current_path: str) -> str:
    query = urlencode(nav_query_params())
    active = ' aria-current="page"' if page.url_path == current_path else ""
    href = escape(f"/{page.url_path}?{query}")
    return f'<a href="{href}"{active}>{escape(page.title)}</a>'


def render_top_nav(entries: Sequence[NavEntry], current: st.Page) -> None:
    """Render the collapsible sidebar navigation in the given order."""
    parts: list[str] = []
    for entry in entries:
        if isinstance(entry, tuple):
            label, pages = entry
            is_active = any(p.url_path == current.url_path for p in pages)
            items = "".join(_link(p, current.url_path) for p in pages)
            active_class = " is-active" if is_active else ""
            parts.append(
                f'<details class="mb-dd{active_class}">'
                f"<summary>{escape(label)}</summary>"
                f'<div class="mb-dd-menu">{items}</div>'
                "</details>"
            )
        else:
            parts.append(_link(entry, current.url_path))
    with st.sidebar.expander("Show/Hide Navigation", expanded=True):
        st.html(f'<nav class="mb-topnav" aria-label="App pages">{"".join(parts)}</nav>')
