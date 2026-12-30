"""Simple data-freshness insight helpers."""

from datetime import date


def freshness_message(selected_date: date, latest_date: date) -> str:
    """Describe whether the selected date is the latest reporting date."""

    if selected_date == latest_date:
        return f"Latest available business date: {latest_date:%d %b %Y}."
    return (
        f"Viewing {selected_date:%d %b %Y}; latest available business date is "
        f"{latest_date:%d %b %Y}."
    )
