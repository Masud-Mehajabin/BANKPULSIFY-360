"""Tests for scope-aware metrics."""

from copy import deepcopy
from datetime import date

import pandas as pd
import pytest

from src.metrics import (
    ad_ratio,
    calculate_npl,
    casa_ratio,
    concentration,
    cost_of_deposit,
    delta,
    gov_bond_pct_deposit,
    npl_ratio,
    nonfunded_to_funded,
)
from src.tables import to_tidy_tables


def test_npl_is_recomputed_for_selected_scope_and_nulls_are_zero() -> None:
    frame = pd.DataFrame(
        {
            "ss_conv": [2, None],
            "df_conv": [1, None],
            "bl_conv": [3, None],
            "conventional_advanced": [10, 0],
        }
    )

    assert calculate_npl(frame, "Conventional").tolist() == [0.6, 0.0]


@pytest.fixture
def reference_tables(reference_row: dict[str, object]) -> dict[str, pd.DataFrame]:
    row = deepcopy(reference_row)
    row["total_current_conv"] = 11_444.46 * 0.3147
    row["total_current_isl"] = 521.07 * 0.1945
    row["bl_conv"] = 7_559.75 * 0.1375
    row["bl_isl"] = 392.85 * 0.0018
    return to_tidy_tables(pd.DataFrame([row]))


@pytest.mark.parametrize(
    ("scope", "expected_ad", "expected_casa", "expected_npl"),
    [
        ("Conventional", 0.6606, 0.3147, 0.1375),
        ("Islamic", 0.7539, 0.1945, 0.0018),
        (
            "All",
            7_952.60 / 11_965.53,
            (11_444.46 * 0.3147 + 521.07 * 0.1945) / 11_965.53,
            0.1308,
        ),
    ],
)
def test_reference_scope_metrics(
    reference_tables: dict[str, pd.DataFrame],
    scope: str,
    expected_ad: float,
    expected_casa: float,
    expected_npl: float,
) -> None:
    report_date = date(2026, 11, 9)

    assert ad_ratio(reference_tables, scope, report_date).value == pytest.approx(
        expected_ad, abs=0.0001
    )
    assert casa_ratio(reference_tables, scope, report_date).value == pytest.approx(
        expected_casa, abs=0.0001
    )
    assert npl_ratio(reference_tables, scope, report_date).value == pytest.approx(
        expected_npl, abs=0.0001
    )


def test_stored_adr_is_exposed_and_bankwide_metric_requires_all_scope(
    reference_tables: dict[str, pd.DataFrame],
) -> None:
    report_date = date(2026, 11, 9)

    computed = ad_ratio(reference_tables, "Conventional", report_date)
    with pytest.raises(ValueError, match="unavailable"):
        gov_bond_pct_deposit(reference_tables, "Islamic", report_date)
    all_scope = gov_bond_pct_deposit(reference_tables, "All", report_date)

    assert computed.reference_value == pytest.approx(0.0947)
    all_ad_ratio = ad_ratio(reference_tables, "All", report_date)
    expected_stored_adr = (9.47 * 11_444.46 + 7.63 * 521.07) / 11_965.53 / 100
    assert all_ad_ratio.reference_value == pytest.approx(expected_stored_adr)
    assert all_scope.is_bank_wide


def test_all_cost_of_deposit_is_weighted_by_deposits(
    reference_tables: dict[str, pd.DataFrame],
) -> None:
    result = cost_of_deposit(reference_tables, "All", date(2026, 11, 9))
    expected = (6.12 * 11_444.46 + 5.42 * 521.07) / 11_965.53 / 100

    assert result.value == pytest.approx(expected)


def test_nonfunded_to_funded_uses_this_year_total(
    reference_tables: dict[str, pd.DataFrame],
) -> None:
    result = nonfunded_to_funded(
        reference_tables, "All", date(2026, 11, 9)
    )

    assert result.value == pytest.approx(10_261.87 / 7_952.60)
    assert result.is_bank_wide


def test_delta_returns_absolute_and_relative_change(
    reference_row: dict[str, object],
) -> None:
    previous = deepcopy(reference_row)
    current = deepcopy(reference_row)
    previous["transaction_date"] = date(2026, 11, 8)
    current["transaction_date"] = date(2026, 11, 9)
    current["conventional_deposit"] = 12_588.906
    tables = to_tidy_tables(pd.DataFrame([previous, current]))

    result = delta(
        "ad_ratio",
        tables,
        date(2026, 11, 9),
        date(2026, 11, 8),
        "Conventional",
    )

    previous_ratio = 7_559.75 / 11_444.46
    current_ratio = 7_559.75 / 12_588.906
    assert result.absolute == pytest.approx(current_ratio - previous_ratio)
    assert result.percent == pytest.approx(current_ratio / previous_ratio - 1)
