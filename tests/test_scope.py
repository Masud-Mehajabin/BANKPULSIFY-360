"""Tests for scope selection and scoped totals."""

import pandas as pd
import pytest

from src.scope import apply_scope, scope_total


def test_apply_scope_keeps_only_selected_columns_and_date() -> None:
    frame = pd.DataFrame(
        {
            "transaction_date": ["2026-01-01"],
            "conventional_deposit": [10],
            "isl_deposit": [5],
            "bond_conv": [7],
            "credit_card_total": [2],
        }
    )

    scoped = apply_scope(frame, "Conventional")

    assert list(scoped.columns) == [
        "transaction_date",
        "conventional_deposit",
    ]


def test_scope_total_uses_scope_total_column_and_null_as_zero() -> None:
    frame = pd.DataFrame({"isl_deposit": [12, None]})

    result = scope_total(frame, "Islamic")

    assert result.tolist() == [12, 0]


def test_invalid_scope_is_reported() -> None:
    with pytest.raises(ValueError, match="Unsupported scope"):
        apply_scope(pd.DataFrame(), "Unknown")
