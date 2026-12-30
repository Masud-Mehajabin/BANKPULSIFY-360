"""Reusable Plotly chart builders."""

import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

from config import COLORS
from src.tables import DATE_COLUMN


def segment_line_chart(
    frame: pd.DataFrame,
    columns: dict[str, str],
    title: str,
) -> go.Figure:
    """Build a consistently colored line chart for segment-specific series."""

    required_columns = [DATE_COLUMN, *columns.values()]
    missing = [column for column in columns.values() if column not in frame.columns]
    if missing or DATE_COLUMN not in frame.columns:
        missing_columns = [
            column for column in required_columns if column not in frame.columns
        ]
        raise ValueError(
            "Chart data is missing required columns: "
            + ", ".join(missing_columns)
        )
    long_frame = frame[[DATE_COLUMN, *columns.values()]].melt(
        id_vars=DATE_COLUMN,
        var_name="segment_column",
        value_name="value",
    )
    label_lookup = {column: label for label, column in columns.items()}
    long_frame["segment"] = long_frame["segment_column"].map(label_lookup)
    figure = px.line(
        long_frame,
        x=DATE_COLUMN,
        y="value",
        color="segment",
        color_discrete_map=COLORS,
        title=title,
    )
    figure.update_layout(legend_title_text="", hovermode="x unified")
    return figure
