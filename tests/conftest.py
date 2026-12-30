"""Reusable reference fixtures for data-layer tests."""

from datetime import date

import pytest

from src.column_map import COLUMN_NAMES


@pytest.fixture
def reference_row() -> dict[str, object]:
    """Return a synthetic Nov. 9 row anchored to the supplied reference totals."""

    row: dict[str, object] = dict.fromkeys(COLUMN_NAMES, 0)
    row["transaction_date"] = date(2026, 11, 9)
    row["conventional_deposit"] = 11_444.46
    row["isl_deposit"] = 521.07
    row["total_deposit"] = 11_965.53
    row["conventional_advanced"] = 7_559.75
    row["isl_advanced"] = 392.85
    row["total_advanced"] = 7_952.60
    row["loan_unit_1_conv"] = 1_000
    row["loan_unit_2_conv"] = 500
    row["loan_unit_3_conv"] = 400
    row["loan_unit_4_conv"] = 300
    row["loan_unit_5_conv"] = 250
    row["loan_unit_6_conv"] = 200
    row["loan_unit_7_conv"] = 150
    row["loan_lwm_conv"] = 1_000
    row["loan_treasury_conv"] = 500
    row["loan_abs_conv"] = 300
    row["loan_retail_conv"] = 500
    row["loan_mircro_and_small_conv"] = 250
    row["loan_unit_1_isl"] = 100
    row["loan_unit_2_isl"] = 40
    row["loan_unit_3_isl"] = 25
    row["loan_unit_4_isl"] = 15
    row["loan_unit_5_isl"] = 10
    row["loan_unit_6_isl"] = 5
    row["loan_unit_7_isl"] = 5
    row["loan_lwm_isl"] = 50
    row["loan_treasury_isl"] = 20
    row["loan_abs_isl"] = 10
    row["loan_retail_isl"] = 30
    row["loan_mircro_and_small_isl"] = 15
    row["lc_ytd"] = 2_000
    row["acceptance_ytd"] = 3_000
    row["bg_ytd"] = 4_000
    row["export_foreign_ytd"] = 1_000
    row["export_local_ytd"] = 261.87
    row["adr_conv"] = 9.47
    row["cod_conv"] = 6.12
    row["yof_conv"] = 7.24
    row["yoi_conv"] = 8.31
    row["adr_isl"] = 7.63
    row["cod_isl"] = 5.42
    row["yof_isl"] = 6.37
    row["yoi_isl"] = 7.18
    row["bond_conv"] = 120
    row["placement_share_conv"] = 80
    row["pref_share_conv"] = 60
    row["borrowing_share_conv"] = 40
    row["credit_card_total"] = 90
    row["credit_card_local"] = 70
    row["credit_card_foreign"] = 20
    row["conv_casa"] = None
    return row
