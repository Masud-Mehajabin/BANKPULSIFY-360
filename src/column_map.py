"""Exact BI_MASTER_DATA column names and executive-friendly labels."""

from __future__ import annotations

COLUMN_NAMES: tuple[str, ...] = (
    "total_deposit",
    "conventional_deposit",
    "isl_deposit",
    "conv_casa",
    "conv_fdr",
    "conv_scheme",
    "isl_casa",
    "isl_fdr",
    "isl_scheme",
    "conv_positive_deposit",
    "isl_positive_deposit",
    "conv_other_deposit",
    "isl_other_deposit",
    "corporate_deposit_segment_conv",
    "liability_wealth_segment_conv",
    "treasury_segment_conv",
    "agent_segment_conv",
    "retail_segment_conv",
    "other_segment_conv",
    "corporate_deposit_segment_isl",
    "liability_wealth_segment_isl",
    "treasury_segment_isl",
    "agent_segment_isl",
    "retail_segment_isl",
    "other_segment_isl",
    "total_advanced",
    "conventional_advanced",
    "isl_advanced",
    "continuous_loan_conv",
    "demand_loan_conv",
    "fixed_term_loan_conv",
    "short_term_agri_conv",
    "staff_loan_conv",
    "continuous_loan_isl",
    "demand_loan_isl",
    "fixed_term_loan_isl",
    "short_term_agri_isl",
    "staff_loan_isl",
    "adr_conv",
    "cod_conv",
    "yof_conv",
    "yoi_conv",
    "adr_isl",
    "cod_isl",
    "yof_isl",
    "yoi_isl",
    "three_moths_maturity_conv",
    "six_moths_maturity_conv",
    "twelve_moths_maturity_conv",
    "twelve_months_above_conv",
    "three_moths_maturity_isl",
    "six_moths_maturity_isl",
    "twelve_moths_maturity_isl",
    "twelve_months_above_isl",
    "three_moths_maturity_lon_conv",
    "six_moths_maturity_lon_conv",
    "twelve_moths_maturity_lon_conv",
    "twelve_months_above_lon_conv",
    "three_moths_maturity_lon_isl",
    "six_moths_maturity_lon_isl",
    "twelve_moths_maturity_lon_isl",
    "twelve_months_above_lon_isl",
    "three_moths_maturity_bond_conv",
    "six_moths_maturity_bond_conv",
    "twelve_moths_maturity_bond_conv",
    "twelve_months_above_bond_conv",
    "three_moths_maturity_bond_isl",
    "six_moths_maturity_bond_isl",
    "twelve_moths_maturity_bond_isl",
    "twelve_months_above_bond_isl",
    "std_conv",
    "sma_conv",
    "ss_conv",
    "df_conv",
    "bl_conv",
    "std_isl",
    "sma_isl",
    "ss_isl",
    "df_isl",
    "bl_isl",
    "bond_conv",
    "placement_share_conv",
    "pref_share_conv",
    "borrowing_share_conv",
    "transaction_date",
    "lc_ytd",
    "acceptance_ytd",
    "bg_ytd",
    "export_foreign_ytd",
    "export_local_ytd",
    "lc_last_date",
    "acceptance_last_date",
    "bg_last_date",
    "export_foreign_last_date",
    "export_local_last_date",
    "lc_this_month",
    "acceptance_this_month",
    "bg_this_month",
    "export_foreign_this_month",
    "export_local_this_month",
    "total_advanced_last_date",
    "total_advanced_this_month",
    "bond_last_date",
    "bond_this_month",
    "placement_share_last_date",
    "placement_share_this_month",
    "borrowing_share_last_date",
    "borrowing_share_this_month",
    "pref_share_last_month",
    "credit_card_total",
    "credit_card_local",
    "credit_card_foreign",
    "total_current_conv",
    "total_savings_conv",
    "total_snd_conv",
    "total_current_isl",
    "total_savings_isl",
    "total_snd_isl",
    "one_month_maturity_conv",
    "one_month_maturity_isl",
    "one_moths_maturity_lon_conv",
    "one_moths_maturity_lon_isl",
    "deposit_unit_1_conv",
    "deposit_unit_2_conv",
    "deposit_unit_3_conv",
    "deposit_unit_4_conv",
    "deposit_unit_5_conv",
    "deposit_unit_6_conv",
    "deposit_unit_7_conv",
    "deposit_unit_1_isl",
    "deposit_unit_2_isl",
    "deposit_unit_3_isl",
    "deposit_unit_4_isl",
    "deposit_unit_5_isl",
    "deposit_unit_6_isl",
    "deposit_unit_7_isl",
    "loan_unit_1_conv",
    "loan_unit_2_conv",
    "loan_unit_3_conv",
    "loan_unit_4_conv",
    "loan_unit_5_conv",
    "loan_unit_6_conv",
    "loan_unit_7_conv",
    "loan_unit_1_isl",
    "loan_unit_2_isl",
    "loan_unit_3_isl",
    "loan_unit_4_isl",
    "loan_unit_5_isl",
    "loan_unit_6_isl",
    "loan_unit_7_isl",
    "loan_lwm_conv",
    "loan_lwm_isl",
    "loan_treasury_conv",
    "loan_treasury_isl",
    "loan_abs_conv",
    "loan_abs_isl",
    "loan_retail_conv",
    "loan_retail_isl",
    "loan_mircro_and_small_conv",
    "loan_mircro_and_small_isl",
    "loan_corporate_financing_conv",
    "loan_micro_enterprise_conv",
    "loan_agriculture_financing_conv",
    "loan_small_financing_conv",
    "loan_medium_financing_conv",
    "loan_retail_financing_conv",
    "loan_staff_financing_conv",
    "loan_others_conv",
    "loan_corporate_financing_isl",
    "loan_micro_enterprise_isl",
    "loan_agriculture_financing_isl",
    "loan_small_financing_isl",
    "loan_medium_financing_isl",
    "loan_retail_financing_isl",
    "loan_staff_financing_isl",
    "loan_others_isl",
    "loan_sme_agri_conv",
    "loan_sme_agri_isl",
)

_TOKEN_LABELS = {
    "conv": "Conventional",
    "isl": "Islamic",
    "lon": "Loan",
    "bond": "Government bond",
    "mircro": "micro",
    "std": "Standard",
    "sma": "Special mention",
    "ss": "Substandard",
    "df": "Doubtful",
    "bl": "Bad/loss",
    "adr": "ADR",
    "cod": "Cost of deposits",
    "yof": "Yield on funds",
    "yoi": "Yield on investment",
    "casa": "CASA",
    "fdr": "FDR",
    "snd": "SND",
    "lwm": "LWM",
    "abs": "ABS",
    "ytd": "Year to date",
    "last_date": "Last reporting date",
    "this_month": "Month to date",
    "last_month": "Last month",
    "above": "and above",
    "agri": "agriculture",
    "bg": "Bank guarantee",
    "lc": "Letter of credit",
    "pref": "Preference",
}


def clean_label(column_name: str) -> str:
    """Convert a database identifier into a readable display label."""
    if column_name not in COLUMN_NAMES:
        raise KeyError(f"Unknown BI_MASTER_DATA column: {column_name}")
    words = column_name.replace("mircro", "micro").replace("moths", "months").split("_")
    if words[-2:] == ["last", "date"]:
        words[-2:] = ["last_date"]
    elif words[-2:] == ["this", "month"]:
        words[-2:] = ["this_month"]
    elif words[-2:] == ["last", "month"]:
        words[-2:] = ["last_month"]
    return " ".join(_TOKEN_LABELS.get(word, word.capitalize()) for word in words)

COLUMN_LABELS: dict[str, str] = {name: clean_label(name) for name in COLUMN_NAMES}

TYPE_CONVENTIONAL = "Conventional"
TYPE_ISLAMIC = "Islamic"
BANK_WIDE = "Bank-wide"

_SEGMENT_TYPES = (TYPE_CONVENTIONAL, TYPE_ISLAMIC)

COLUMN_MAP: dict[str, dict[str, dict[str, str]]] = {
    "kpi_totals": {
        BANK_WIDE: {
            "Total deposits": "total_deposit",
            "Total loans": "total_advanced",
        },
        TYPE_CONVENTIONAL: {
            "Deposits": "conventional_deposit",
            "Loans": "conventional_advanced",
        },
        TYPE_ISLAMIC: {
            "Deposits": "isl_deposit",
            "Loans": "isl_advanced",
        },
    },
    "deposit_nature": {
        TYPE_CONVENTIONAL: {
            "Current": "total_current_conv",
            "Savings": "total_savings_conv",
            "SND": "total_snd_conv",
            "CASA": "conv_casa",
            "FDR": "conv_fdr",
            "Scheme": "conv_scheme",
            "Positive Balance": "conv_positive_deposit",
            "Other": "conv_other_deposit",
        },
        TYPE_ISLAMIC: {
            "Current": "total_current_isl",
            "Savings": "total_savings_isl",
            "SND": "total_snd_isl",
            "CASA": "isl_casa",
            "FDR": "isl_fdr",
            "Scheme": "isl_scheme",
            "Positive Balance": "isl_positive_deposit",
            "Other": "isl_other_deposit",
        },
    },
    "deposit_segment": {
        TYPE_CONVENTIONAL: {
            "Corporate": "corporate_deposit_segment_conv",
            "Liability and Wealth": "liability_wealth_segment_conv",
            "Treasury": "treasury_segment_conv",
            "Agent Banking": "agent_segment_conv",
            "Retail": "retail_segment_conv",
            "Other": "other_segment_conv",
        },
        TYPE_ISLAMIC: {
            "Corporate": "corporate_deposit_segment_isl",
            "Liability and Wealth": "liability_wealth_segment_isl",
            "Treasury": "treasury_segment_isl",
            "Agent Banking": "agent_segment_isl",
            "Retail": "retail_segment_isl",
            "Other": "other_segment_isl",
        },
    },
    "loan_nature": {
        TYPE_CONVENTIONAL: {
            "Continuous": "continuous_loan_conv",
            "Demand": "demand_loan_conv",
            "Fixed term": "fixed_term_loan_conv",
            "Short-term agriculture": "short_term_agri_conv",
            "Staff": "staff_loan_conv",
        },
        TYPE_ISLAMIC: {
            "Continuous": "continuous_loan_isl",
            "Demand": "demand_loan_isl",
            "Fixed term": "fixed_term_loan_isl",
            "Short-term agriculture": "short_term_agri_isl",
            "Staff": "staff_loan_isl",
        },
    },
    "loan_segment": {
        TYPE_CONVENTIONAL: {
            "Liability and Wealth": "loan_lwm_conv",
            "Treasury": "loan_treasury_conv",
            "Agent Banking": "loan_abs_conv",
            "Retail": "loan_retail_conv",
            "Micro and Small": "loan_mircro_and_small_conv",
        },
        TYPE_ISLAMIC: {
            "Liability and Wealth": "loan_lwm_isl",
            "Treasury": "loan_treasury_isl",
            "Agent Banking": "loan_abs_isl",
            "Retail": "loan_retail_isl",
            "Micro and Small": "loan_mircro_and_small_isl",
        },
    },
    "loan_division": {
        TYPE_CONVENTIONAL: {
            "Corporate": "loan_corporate_financing_conv",
            "Micro": "loan_micro_enterprise_conv",
            "Agriculture": "loan_agriculture_financing_conv",
            "Small": "loan_small_financing_conv",
            "Medium": "loan_medium_financing_conv",
            "Retail financing": "loan_retail_financing_conv",
            "Staff": "loan_staff_financing_conv",
            "Others": "loan_others_conv",
            "SME and Agri Banking": "loan_sme_agri_conv",
        },
        TYPE_ISLAMIC: {
            "Corporate": "loan_corporate_financing_isl",
            "Micro": "loan_micro_enterprise_isl",
            "Agriculture": "loan_agriculture_financing_isl",
            "Small": "loan_small_financing_isl",
            "Medium": "loan_medium_financing_isl",
            "Retail financing": "loan_retail_financing_isl",
            "Staff": "loan_staff_financing_isl",
            "Others": "loan_others_isl",
            "SME and Agri Banking": "loan_sme_agri_isl",
        },
    },
    "loan_class": {
        TYPE_CONVENTIONAL: {
            "Standard": "std_conv",
            "Special mention": "sma_conv",
            "Substandard": "ss_conv",
            "Doubtful": "df_conv",
            "Bad/loss": "bl_conv",
        },
        TYPE_ISLAMIC: {
            "Standard": "std_isl",
            "Special mention": "sma_isl",
            "Substandard": "ss_isl",
            "Doubtful": "df_isl",
            "Bad/loss": "bl_isl",
        },
    },
    "ratios": {
        TYPE_CONVENTIONAL: {
            "ADR": "adr_conv",
            "COD": "cod_conv",
            "YOF": "yof_conv",
            "YOI": "yoi_conv",
        },
        TYPE_ISLAMIC: {
            "ADR": "adr_isl",
            "COD": "cod_isl",
            "YOF": "yof_isl",
            "YOI": "yoi_isl",
        },
    },
    "funding": {
        BANK_WIDE: {
            "Government bond | Current": "bond_conv",
            "Placement share | Current": "placement_share_conv",
            "Placement share | Last Day": "placement_share_last_date",
            "Placement share | This Month": "placement_share_this_month",
            "Preference share | Current": "pref_share_conv",
            "Preference share | Last Month": "pref_share_last_month",
            "Borrowing share | Current": "borrowing_share_conv",
            "Borrowing share | Last Day": "borrowing_share_last_date",
            "Borrowing share | This Month": "borrowing_share_this_month",
            "Government bond | Last Day": "bond_last_date",
            "Government bond | This Month": "bond_this_month",
        },
    },
    "nonfunded": {
        BANK_WIDE: {
            "Letter of credit | This Year": "lc_ytd",
            "Acceptance | This Year": "acceptance_ytd",
            "Bank guarantee | This Year": "bg_ytd",
            "Foreign export | This Year": "export_foreign_ytd",
            "Local export | This Year": "export_local_ytd",
            "Letter of credit | Last Day": "lc_last_date",
            "Acceptance | Last Day": "acceptance_last_date",
            "Bank guarantee | Last Day": "bg_last_date",
            "Foreign export | Last Day": "export_foreign_last_date",
            "Local export | Last Day": "export_local_last_date",
            "Letter of credit | This Month": "lc_this_month",
            "Acceptance | This Month": "acceptance_this_month",
            "Bank guarantee | This Month": "bg_this_month",
            "Foreign export | This Month": "export_foreign_this_month",
            "Local export | This Month": "export_local_this_month",
        },
    },
    "cards": {
        BANK_WIDE: {
            "Total": "credit_card_total",
            "Local": "credit_card_local",
            "Foreign": "credit_card_foreign",
        },
    },
}

_DEPOSIT_UNIT_MAP = {
    "deposit_segment": {
        segment_type: {
            f"Unit {unit}": f"deposit_unit_{unit}_{suffix}"
            for unit in range(1, 8)
        }
        for segment_type, suffix in (
            (TYPE_CONVENTIONAL, "conv"),
            (TYPE_ISLAMIC, "isl"),
        )
    }
}
COLUMN_MAP["deposit_segment"][TYPE_CONVENTIONAL].update(
    _DEPOSIT_UNIT_MAP["deposit_segment"][TYPE_CONVENTIONAL]
)
COLUMN_MAP["deposit_segment"][TYPE_ISLAMIC].update(
    _DEPOSIT_UNIT_MAP["deposit_segment"][TYPE_ISLAMIC]
)

_LOAN_UNIT_MAP = {
    segment_type: {
        f"Unit {unit}": f"loan_unit_{unit}_{suffix}"
        for unit in range(1, 8)
    }
    for segment_type, suffix in (
        (TYPE_CONVENTIONAL, "conv"),
        (TYPE_ISLAMIC, "isl"),
    )
}
COLUMN_MAP["loan_segment"][TYPE_CONVENTIONAL].update(
    _LOAN_UNIT_MAP[TYPE_CONVENTIONAL]
)
COLUMN_MAP["loan_segment"][TYPE_ISLAMIC].update(_LOAN_UNIT_MAP[TYPE_ISLAMIC])

_MATURITY_BUCKETS = {
    "2-3M": "three_moths_maturity",
    "4-6M": "six_moths_maturity",
    "7-12M": "twelve_moths_maturity",
    "Above 12M": "twelve_months_above",
}
COLUMN_MAP["maturity_td"] = {
    segment_type: {
        "0-1M": f"one_month_maturity_{suffix}",
        **{
            bucket: f"{column}_{suffix}"
            for bucket, column in _MATURITY_BUCKETS.items()
        },
    }
    for segment_type, suffix in (
        (TYPE_CONVENTIONAL, "conv"),
        (TYPE_ISLAMIC, "isl"),
    )
}
COLUMN_MAP["maturity_loan"] = {
    segment_type: {
        "0-1M": f"one_moths_maturity_lon_{suffix}",
        **{
            bucket: f"{column}_lon_{suffix}"
            for bucket, column in _MATURITY_BUCKETS.items()
        },
    }
    for segment_type, suffix in (
        (TYPE_CONVENTIONAL, "conv"),
        (TYPE_ISLAMIC, "isl"),
    )
}
COLUMN_MAP["maturity_bond"] = {
    segment_type: {
        "0-1M": None,
        **{
            bucket: f"{column}_bond_{suffix}"
            for bucket, column in _MATURITY_BUCKETS.items()
        },
    }
    for segment_type, suffix in (
        (TYPE_CONVENTIONAL, "conv"),
        (TYPE_ISLAMIC, "isl"),
    )
}

for _block, _types in COLUMN_MAP.items():
    if _block not in {"funding", "cards"}:
        for _type, _labels in _types.items():
            if _type in _SEGMENT_TYPES:
                _unknown = {
                    column
                    for column in _labels.values()
                    if column is not None and column not in COLUMN_NAMES
                }
                if _unknown:
                    raise ValueError(
                        f"Unknown columns in {_block}/{_type}: "
                        + ", ".join(sorted(_unknown))
                    )

if not set(COLUMN_MAP["funding"][BANK_WIDE].values()).issubset(COLUMN_NAMES):
    raise ValueError("Funding mapping refers to a column outside BI_MASTER_DATA.")
if not set(COLUMN_MAP["nonfunded"][BANK_WIDE].values()).issubset(COLUMN_NAMES):
    raise ValueError("Non-funded mapping refers to a column outside BI_MASTER_DATA.")
if not set(COLUMN_MAP["cards"][BANK_WIDE].values()).issubset(COLUMN_NAMES):
    raise ValueError("Card mapping refers to a column outside BI_MASTER_DATA.")
