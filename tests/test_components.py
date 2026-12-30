"""Tests for reusable dashboard chart presentation helpers."""

import pandas as pd

from config import COLORS
from src.components import scope_chart


def test_scope_chart_uses_two_series_for_all_scope() -> None:
    frame = pd.DataFrame(
        {
            "type": ["Conventional", "Islamic", "Conventional", "Islamic"],
            "metric": ["Current", "Current", "Savings", "Savings"],
            "value": [10, 4, 20, 6],
        }
    )

    chart = scope_chart(frame, "All", "Deposits", stacked=True)

    assert [trace.name for trace in chart.data] == ["Conventional", "Islamic"]
    assert [trace.marker.color for trace in chart.data] == [
        COLORS["Conventional"],
        COLORS["Islamic"],
    ]
    assert chart.layout.barmode == "stack"


def test_scope_chart_uses_only_the_selected_scope_series() -> None:
    frame = pd.DataFrame(
        {
            "type": ["Conventional", "Islamic"],
            "metric": ["Current", "Current"],
            "value": [10, 4],
        }
    )

    chart = scope_chart(frame, "Islamic", "Deposits", stacked=True)

    assert len(chart.data) == 1
    assert chart.data[0].name == "Islamic"
    assert chart.layout.showlegend is False
    assert chart.layout.barmode == "group"
