"""Excel workbook builder for the export page."""

from io import BytesIO

import pandas as pd

_MAX_SHEET_NAME = 31


def build_workbook(frames: dict[str, pd.DataFrame]) -> bytes:
    """Return an .xlsx workbook with one sheet per frame, in insertion order."""
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet_name, frame in frames.items():
            frame.to_excel(writer, sheet_name=sheet_name[:_MAX_SHEET_NAME], index=False)
    return buffer.getvalue()
