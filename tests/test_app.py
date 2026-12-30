"""App-level tests for restored filter state from shareable URLs."""

from html import escape
import json

import pytest
from streamlit.testing.v1 import AppTest

from config import PROJECT_ROOT

EXPECTED_CARD_TITLES = [
    "Total Deposit",
    "Total Loans & Advance",
    "Total Cards",
    "AD Ratio",
    "Cost of Deposit",
    "Yield on Finance",
    "Gov. Bill/Bond (Except Repo)",
    "Placement",
    "Preference Share",
    "Total Borrowing",
    "Total Non Funded",
    "NPL",
]


def test_query_params_restore_filter_values() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["date"] = "2026-10-30"
    app.query_params["cmp"] = "prev"
    app.query_params["scope"] = "Islamic"

    app.run()

    assert not app.exception
    assert app.session_state["date"] == "2026-10-30"
    assert app.session_state["cmp"] == "prev"
    assert app.session_state["scope"] == "Islamic"
    assert app.selectbox(key="date").value == "2026-10-30"
    assert app.selectbox(key="scope").value == "Islamic"


def test_sidebar_omits_logo_and_quality_panel() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    assert not app.sidebar.get("image")
    assert not any(item.value == "Data quality" for item in app.sidebar.subheader)
    assert not any(item.label == "Check details" for item in app.sidebar.expander)
    assert app.sidebar.selectbox(key="scope")
    assert app.sidebar.button(key="sidebar_refresh_data")
    nav = next(item.value for item in app.sidebar.html if 'class="mb-topnav"' in item.value)
    for label in (
        "Executive Overview", "Deposits", "Deposit Distribution", "Loans & Advances",
        "Loan Analysis", "Asset Quality", "Maturity & Liquidity", "Non-Funded & Cards",
        "Investments & Securities", "Trends", "Export", "Data quality",
    ):
        assert f">{escape(label)}</a>" in nav
    assert nav.count("</a>") == 12
    assert any(item.label == "Show/Hide Navigation" for item in app.sidebar.expander)
    sidebar = list(app.sidebar)
    assert next(i for i, item in enumerate(sidebar) if item.type == "selectbox" and item.key == "scope") < next(
        i for i, item in enumerate(sidebar) if item.type == "expander" and item.label == "Show/Hide Navigation"
    )


def test_night_mode_toggle_sits_directly_below_refresh() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    keys = [getattr(item, "key", None) for item in app.sidebar]
    assert keys.index("sidebar-night-mode") == keys.index("sidebar-refresh") + 3
    assert keys[-1] == "night_mode_toggle"


def test_custom_comparison_restores_its_query_date() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["date"] = "2026-10-30"
    app.query_params["cmp"] = "custom"
    app.query_params["compare_date"] = "2026-10-29"

    app.run()

    assert not app.exception
    assert app.selectbox(key="cmp").value == "custom"
    assert app.selectbox(key="compare_date").value == "2026-10-29"
    assert any(
        "Compared with 29 Oct 2026" in item.value for item in [*app.markdown, *app.html]
    )


def test_comparison_selection_updates_compact_url_value() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.selectbox(key="cmp").select("month_start").run()

    assert not app.exception
    assert app.query_params["cmp"] == "month_start"


def test_data_quality_page_shows_selected_date_checks() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/data_quality.py").run()

    assert not app.exception
    assert any("Overall status" in element.value for element in app.markdown)
    check_names = app.dataframe[0].value["Check"].tolist()
    assert "Total deposits equal Conventional + Islamic" in check_names


def test_home_page_renders_twelve_kpis_in_requested_order() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    assert len(app.get("plotly_chart")) == 1
    assert any(button.label == "Top 20 Depositors" for button in app.button)
    card_html = [
        element.value
        for element in app.html
        if isinstance(element.value, str) and 'class="kpi-card"' in element.value
    ]
    assert len(card_html) == 12
    titles = [
        next(title for title in EXPECTED_CARD_TITLES if escape(title) in html)
        for html in card_html
    ]
    assert titles == EXPECTED_CARD_TITLES
    assert not any("Bank-wide indicators" in element.value for element in app.markdown)


def test_overview_has_one_animated_title_above_kpis() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    titles = [item.value for item in app.html if 'class="animated-page-title' in item.value]
    assert len(titles) == 1
    assert ">Executive Overview</span>" in titles[0]
    content = list(app.main)
    title_index = next(i for i, item in enumerate(content) if item.type == "html" and item.value == titles[0])
    assert not any(item.type == "html" and 'class="mb-topnav"' in item.value for item in content)
    summary = content[title_index + 1].value
    assert 'class="dist-meta"' in summary
    assert "Selected parameter: All" in summary
    assert "As on " in summary
    assert "BDT Crore" not in summary
    heading_index = next(
        i for i, item in enumerate(content)
        if item.type == "markdown" and "Key performance indicators" in item.value
    )
    assert heading_index > title_index + 1


def test_channel_table_has_difference_column_and_total_row() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception
    table = next(
        item.value for item in app.html if 'class="channel-table"' in item.value
    )
    headers = ["SL", "Channel", "Deposited Amount", "Withdrawn Amount", "Difference"]
    positions = [table.index(f"<th>{header}</th>") for header in headers]
    assert positions == sorted(positions)
    assert 'class="ch-total"' in table
    assert table.index(">TOTAL<") > table.index(">ATM<")


@pytest.mark.parametrize("scope", ["All", "Islamic"])
def test_removed_home_sections_are_absent(scope: str) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = scope
    app.run()

    assert not app.exception
    labels = {section.label for section in app.expander}
    assert "Capital and profitability" not in labels
    assert "Key insights" not in labels
    assert not any(
        "Portfolio and balance-sheet position" in item.value for item in app.markdown
    )


def test_overview_kpis_follow_selected_scope() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    all_scope_deposit = next(
        element.value
        for element in app.html
        if isinstance(element.value, str)
        and "class=\"kpi-card\"" in element.value
        and "Total Deposit" in element.value
    )
    app.selectbox(key="scope").select("Islamic").run()

    assert not app.exception
    islamic_deposit = next(
        element.value
        for element in app.html
        if isinstance(element.value, str)
        and "class=\"kpi-card\"" in element.value
        and "Total Deposit" in element.value
    )
    assert all_scope_deposit != islamic_deposit


def test_kpi_cards_link_to_detail_pages() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    deposit_card = next(
        element.value
        for element in app.html
        if isinstance(element.value, str)
        and "class=\"kpi-card\"" in element.value
        and "Total Deposit" in element.value
    )
    assert 'href="/deposit_distribution' in deposit_card
    assert 'class="kpi-link"' in deposit_card


def test_bankwide_kpi_is_unavailable_for_individual_scope() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    all_scope_bond = next(
        element.value
        for element in app.html
        if isinstance(element.value, str)
        and "class=\"kpi-card\"" in element.value
        and "Gov. Bill/Bond (Except Repo)" in element.value
    )
    app.selectbox(key="scope").select("Islamic").run()

    assert not app.exception
    islamic_scope_bond = next(
        element.value
        for element in app.html
        if isinstance(element.value, str)
        and "class=\"kpi-card\"" in element.value
        and "Gov. Bill/Bond (Except Repo)" in element.value
    )
    assert 'class="kpi-value">N/A' not in all_scope_bond
    assert 'class="kpi-value">N/A' in islamic_scope_bond

    conventional_app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    conventional_app.query_params["scope"] = "Conventional"
    conventional_app.run()
    assert not conventional_app.exception
    conventional_bond = next(card for card in _kpi_cards(conventional_app) if "Gov. Bill/Bond" in card)
    assert 'class="kpi-value">N/A' in conventional_bond


def test_deposits_page_renders_scoped_analysis_and_export() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/deposits.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) == 4
    assert any(element.label == "Cost of deposit" for element in app.metric)
    assert len(app.dataframe) >= 1
    assert len(app.download_button) == 1


@pytest.mark.parametrize("scope", ["All", "Conventional", "Islamic"])
def test_deposits_summary_matches_nature_distribution(scope: str) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = scope
    app.run()
    app.switch_page("pages/deposits.py").run()

    assert not app.exception
    summary = next(item.value for item in app.html if 'class="dist-meta"' in item.value)
    assert f"Selected parameter: {scope}" in summary
    assert not any("Deposit portfolio" in item.value for item in app.markdown)

    distribution = _open_distribution_view(scope, "deposit_distribution")
    assert not distribution.exception
    distribution_summary = next(
        item.value for item in distribution.html if 'class="dist-meta"' in item.value
    )
    assert summary == distribution_summary


def test_deposits_page_updates_with_scope_and_corporate_drilldown() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/deposits.py").run()
    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    assert any("Islamic" in element.value for element in app.markdown)
    app.toggle(key="deposit_corporate_drill").set_value(True).run()

    assert not app.exception
    assert any("Corporate unit detail" in element.value for element in app.markdown)


def test_loans_page_renders_analysis_and_scoped_export() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/loan_analysis.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 3
    assert any(element.label == "Yield on finance" for element in app.metric)
    assert any(element.label == "Yield on investment" for element in app.metric)
    assert len(app.dataframe) == 1
    assert len(app.download_button) == 1
    assert any("SME and Agri Banking" in item.value for item in app.markdown)


@pytest.mark.parametrize("scope", ["All", "Conventional", "Islamic"])
def test_loan_analysis_compact_summary_matches_loan_distribution(scope: str) -> None:
    app = _open_distribution_view(scope, "loan_analysis")
    distribution = _open_distribution_view(scope, "loans")

    assert not app.exception
    assert not distribution.exception
    summary = next(item.value for item in app.html if 'class="dist-meta"' in item.value)
    distribution_summary = next(
        item.value for item in distribution.html if 'class="dist-meta"' in item.value
    )
    assert summary == distribution_summary
    assert f"Selected parameter: {scope}" in summary
    assert not any("Loan portfolio" in item.value for item in app.markdown)


@pytest.mark.parametrize(
    ("page", "detail_label"),
    [("deposits", "Deposit detail"), ("loan_analysis", "Loan detail")],
)
def test_analysis_details_start_collapsed_and_preserve_scope(
    page: str, detail_label: str
) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = "Islamic"
    app.run()
    app.switch_page(f"pages/{page}.py").run()

    assert not app.exception
    sections = {section.label: section for section in app.expander}
    detail = sections[detail_label]
    assert not detail.proto.expanded
    assert set(detail.dataframe[0].value["Type"]) == {"Islamic"}
    assert len(detail.get("download_button")) == 1
    if page == "deposits":
        insights = sections["Deposit insights"]
        assert not insights.proto.expanded
        assert len(insights.markdown) == 4


def test_loans_page_responds_to_scope_and_display_mode() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/loan_analysis.py").run()
    app.segmented_control(key="loan_display_mode").select("% of scope total").run()
    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    assert any("Selected parameter: Islamic" in element.value for element in app.html)
    assert app.segmented_control(key="loan_display_mode").value == "% of scope total"


@pytest.mark.parametrize(
    "page",
    ["asset_quality", "maturity_liquidity", "non_funded", "investments", "trends", "export"],
)
def test_pages_no_longer_show_portfolio_banner(page: str) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    app.switch_page(f"pages/{page}.py").run()

    assert not app.exception
    assert not any("overview-hero" in item.value for item in app.markdown)


def test_asset_quality_page_renders_npl_analysis() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/asset_quality.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 5
    assert any(
        "Non-performing loans" in item.value for item in [*app.markdown, *app.html]
    )
    assert any(
        "NPL = (SS+DF+BL) / Total Loans" in item.value for item in app.caption
    )
    assert any("Conventional vs Islamic" in item.value for item in app.markdown)
    assert any(
        "kpi-sparkline" in item.value for item in [*app.markdown, *app.html]
    )


def test_asset_quality_page_updates_for_single_scope() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/asset_quality.py").run()
    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert chart["layout"]["title"]["text"] == "Islamic loan classification"
    assert not any("Conventional vs Islamic" in item.value for item in app.markdown)


def test_maturity_liquidity_page_renders_scoped_ladders_and_bankwide_cards() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/maturity_liquidity.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 5
    assert len(app.dataframe) == 1
    assert any("Liquidity balances" in item.value for item in app.markdown)
    assert any("0–1M maturity is unavailable" in item.value for item in app.caption)


def test_maturity_liquidity_page_updates_for_single_scope() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/maturity_liquidity.py").run()
    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert [trace["name"] for trace in chart["data"]] == ["Time deposits", "Loans"]
    assert any("type heatmap is shown in All scope" in item.value for item in app.info)
    cards = _kpi_cards(app)
    assert len(cards) == 4
    assert all('class="kpi-value">N/A' in card for card in cards)


def test_non_funded_page_renders_bankwide_totals_and_placeholder() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/non_funded.py").run()

    assert not app.exception
    assert any("reported bank-wide" in item.value for item in app.markdown)
    assert any("Not available in BI_MASTER_DATA" in item.value for item in app.info)


@pytest.mark.parametrize(
    ("page", "expected_cards"),
    [("non_funded", 6), ("investments", 4)],
)
def test_bankwide_only_pages_show_na_for_individual_scope(
    page: str, expected_cards: int
) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()
    app.switch_page(f"pages/{page}.py").run()
    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    cards = _kpi_cards(app)
    assert len(cards) == expected_cards
    assert all('class="kpi-value">N/A' in card for card in cards)
    assert not app.get("plotly_chart")


def test_investments_page_renders_balances_and_map_placeholder() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/investments.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 1
    assert any("Not available in BI_MASTER_DATA" in item.value for item in app.info)


def test_trends_page_renders_default_range_charts() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/trends.py").run()

    assert not app.exception
    assert len(app.get("plotly_chart")) >= 2


def test_export_page_offers_csv_downloads_and_email_placeholder() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    app.switch_page("pages/export.py").run()

    assert not app.exception
    assert any("Not available in BI_MASTER_DATA" in item.value for item in app.info)
    assert any("Scheduled email" in item.value for item in app.markdown)


def test_total_deposit_card_and_next_button_open_distribution_page() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30).run()

    assert not app.exception

    app.switch_page("pages/deposit_distribution.py").run()

    assert not app.exception
    assert not any("MEGHNA BANK PLC" in item.value for item in app.markdown)
    assert any("Selected parameter: All" in item.value for item in app.html)


def _open_distribution_view(scope: str, url_path: str) -> AppTest:
    """Open a distribution nav entry using its registered URL path."""
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = scope
    app.run()
    app._page_hash = next(
        page_hash
        for page_hash, info in app._registered_pages.items()
        if info.get("url_pathname") == url_path
    )
    return app.run()


@pytest.mark.parametrize(
    ("url_path", "expected_title"),
    [
        ("deposit_distribution_segment", "Deposit Distribution"),
        ("deposit_distribution_maturity", "Deposit Distribution"),
        ("loans_segment", "Loans &amp; Advances"),
        ("loans_division", "Loans &amp; Advances"),
    ],
)
def test_distribution_views_use_one_master_animated_title(
    url_path: str, expected_title: str
) -> None:
    app = _open_distribution_view("Islamic", url_path)

    assert not app.exception
    titles = [item.value for item in app.html if 'class="animated-page-title' in item.value]
    assert len(titles) == 1
    assert f">{expected_title}</span>" in titles[0]
    content = list(app.main)
    assert not any(item.type == "html" and 'class="mb-topnav"' in item.value for item in content)


def test_deposit_navigation_opens_nature_view_directly() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = "Islamic"
    app.run()

    assert not app.exception
    nav = next(item.value for item in app.html if 'class="mb-topnav"' in item.value)
    assert "<details" not in nav
    link = next(part for part in nav.split("</a>") if ">Deposit Distribution" in part)
    assert 'href="/deposit_distribution?' in link
    assert "scope=Islamic" in link


@pytest.mark.parametrize(
    "url_path",
    ["deposit_distribution_segment", "deposit_distribution_maturity"],
)
def test_deposit_navigation_is_a_direct_link(url_path: str) -> None:
    app = _open_distribution_view("Islamic", url_path)

    assert not app.exception
    nav = next(item.value for item in app.html if 'class="mb-topnav"' in item.value)
    assert "<details" not in nav
    link = next(part for part in nav.split("</a>") if ">Deposit Distribution" in part)
    assert 'href="/deposit_distribution?' in link
    assert "scope=Islamic" in link
    assert 'aria-current="page"' in link


def test_distribution_page_shows_scope_and_both_views() -> None:
    nature = _open_distribution_view("Islamic", "deposit_distribution")

    assert not nature.exception
    assert any("Selected parameter: Islamic" in item.value for item in nature.html)
    assert len(_kpi_cards(nature)) == 0
    assert nature.button(key="dist_view_nature").label == "Nature Wise Deposit"
    assert nature.button(key="dist_view_segment").label == "Business Segment Wise Deposit"

    segment = _open_distribution_view("Islamic", "deposit_distribution_segment")

    assert not segment.exception
    assert len(_kpi_cards(segment)) == 0
    assert segment.button(key="dist_view_segment").label == "Business Segment Wise Deposit"


def test_deposit_segment_next_links_to_maturity_with_filters() -> None:
    segment = _open_distribution_view("Islamic", "deposit_distribution_segment")

    next_link = next(
        link for link in segment.get("page_link") if link.proto.label == "Next"
    )
    assert next_link.proto.page == "deposit_distribution_maturity"
    assert "scope=Islamic" in next_link.proto.query_string
    assert "date=" in next_link.proto.query_string
    assert "cmp=" in next_link.proto.query_string


@pytest.mark.parametrize(
    ("url_path", "active_key", "back_path"),
    [
        ("deposit_distribution", "dist_view_nature", "home"),
        ("deposit_distribution_segment", "dist_view_segment", "deposit_distribution"),
        ("deposit_distribution_maturity", "dist_view_maturity", "deposit_distribution_segment"),
    ],
)
def test_deposit_view_buttons_and_back_link(
    url_path: str, active_key: str, back_path: str
) -> None:
    app = _open_distribution_view("Islamic", url_path)

    assert not app.exception
    for key in ("dist_view_nature", "dist_view_segment", "dist_view_maturity"):
        assert app.button(key=key).disabled == (key == active_key)
    assert app.button(key="dist_view_nature").label == "Nature Wise Deposit"
    assert not any(button.key == "dist_view_back" for button in app.button)
    back = next(link for link in app.get("page_link") if link.proto.label == "Back")
    assert back.proto.page == back_path
    assert "scope=Islamic" in back.proto.query_string


@pytest.mark.parametrize(
    "source_path", ["deposit_distribution_segment", "deposit_distribution_maturity"]
)
def test_nature_button_switches_from_other_deposit_views(source_path: str) -> None:
    app = _open_distribution_view("Islamic", source_path)
    app.button(key="dist_view_nature").click().run()

    assert not app.exception
    assert app.button(key="dist_view_nature").disabled
    assert len(_kpi_cards(app)) == 0
    assert app.session_state["scope"] == "Islamic"


def test_deposit_maturity_switch_and_navigation() -> None:
    app = _open_distribution_view("Islamic", "deposit_distribution_segment")
    assert app.session_state["scope"] == "Islamic"
    assert app.button(key="dist_view_maturity").label == "Maturity Buckets: Time Deposit"

    app.button(key="dist_view_maturity").click().run()

    assert not app.exception
    assert app.button(key="dist_view_maturity").disabled
    assert len(_kpi_cards(app)) == 0
    assert app.session_state["scope"] == "Islamic"
    links = {link.proto.label: link.proto for link in app.get("page_link")}
    assert links["Back"].page == "deposit_distribution_segment"
    assert links["Next"].page == "loans"
    assert "scope=Islamic" in links["Next"].query_string

    app.button(key="dist_view_segment").click().run()
    assert not app.exception
    assert app.button(key="dist_view_segment").disabled


def test_distribution_table_toggle_hides_and_shows_table() -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["scope"] = "Islamic"
    app.run()
    app.switch_page("pages/deposit_distribution.py").run()

    def has_table() -> bool:
        return any('class="dist-table"' in item.value for item in app.html)

    assert has_table()

    app.button(key="show_distribution_table_toggle").click().run()
    assert not app.exception
    assert not has_table()

    app.button(key="show_distribution_table_toggle").click().run()
    assert has_table()


def test_loans_nav_opens_distribution_with_both_views() -> None:
    nature = _open_distribution_view("All", "loans")

    assert not nature.exception
    assert any("Selected parameter: All" in item.value for item in nature.html)
    assert len(_kpi_cards(nature)) == 5
    assert nature.button(key="loan_view_nature").disabled
    assert not nature.button(key="loan_view_segment").disabled

    segment = _open_distribution_view("All", "loans_segment")

    assert not segment.exception
    assert len(_kpi_cards(segment)) == 7
    assert segment.button(key="loan_view_segment").disabled
    assert not segment.button(key="loan_view_nature").disabled


def test_loan_distribution_back_links_preserve_scope() -> None:
    segment = _open_distribution_view("Islamic", "loans_segment")
    segment_back = next(link for link in segment.get("page_link") if link.proto.label == "Back")
    assert segment_back.proto.page == "loans"
    assert "scope=Islamic" in segment_back.proto.query_string

    nature = _open_distribution_view("Islamic", "loans")
    nature_back = next(link for link in nature.get("page_link") if link.proto.label == "Back")
    assert nature_back.proto.page == "deposit_distribution_maturity"
    assert "scope=Islamic" in nature_back.proto.query_string


@pytest.mark.parametrize(
    ("url_path", "active_key", "card_count", "previous_path", "next_path"),
    [
        ("loans_division", "loan_view_division", 9, "loans_segment", "loans_classification"),
        ("loans_classification", "loan_view_classification", 5, "loans_division", "loans_maturity"),
        ("loans_maturity", "loan_view_maturity", 5, "loans_classification", None),
    ],
)
def test_new_loan_views_render_and_navigate(
    url_path: str, active_key: str, card_count: int,
    previous_path: str, next_path: str | None,
) -> None:
    app = _open_distribution_view("Islamic", url_path)
    assert not app.exception
    assert len(_kpi_cards(app)) == card_count
    assert app.button(key=active_key).disabled
    assert all(
        app.button(key=key).disabled == (key == active_key)
        for key in (
            "loan_view_nature", "loan_view_segment", "loan_view_division",
            "loan_view_classification", "loan_view_maturity",
        )
    )
    links = {link.proto.label: link.proto for link in app.get("page_link")}
    assert links["Back"].page == previous_path
    assert "scope=Islamic" in links["Back"].query_string
    if next_path is None:
        assert "Next" not in links
    else:
        assert links["Next"].page == next_path
        assert "scope=Islamic" in links["Next"].query_string


@pytest.mark.parametrize(
    "target_key",
    ["loan_view_division", "loan_view_classification", "loan_view_maturity"],
)
def test_loan_view_button_switch_preserves_filters(target_key: str) -> None:
    app = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=30)
    app.query_params["date"] = "2026-10-30"
    app.query_params["scope"] = "Islamic"
    app.query_params["cmp"] = "custom"
    app.query_params["compare_date"] = "2026-10-29"
    app.run()
    app._page_hash = next(
        page_hash for page_hash, info in app._registered_pages.items()
        if info.get("url_pathname") == "loans_segment"
    )
    app.run()

    app.button(key=target_key).click().run()

    assert not app.exception
    assert app.button(key=target_key).disabled
    assert app.session_state["date"] == "2026-10-30"
    assert app.session_state["compare_date"] == "2026-10-29"
    assert app.session_state["scope"] == "Islamic"
    assert app.session_state["cmp"] == "custom"


def test_distribution_charts_use_pie_for_nature_and_bar_for_segments() -> None:
    def chart_traces(app: AppTest, index: int = -1) -> list[dict]:
        charts = app.get("plotly_chart")
        return json.loads(charts[index].proto.spec)["data"]

    nature_app = _open_distribution_view("All", "deposit_distribution")
    nature = chart_traces(nature_app, 0)
    assert not nature_app.exception
    charts = nature_app.get("plotly_chart")
    assert len(charts) == 2
    assert json.loads(charts[1].proto.spec)["data"][0]["type"] == "bar"
    pie_spec = json.loads(charts[0].proto.spec)
    assert pie_spec["layout"]["height"] == json.loads(charts[1].proto.spec)["layout"]["height"]
    annotations = [item["text"] for item in pie_spec["layout"]["annotations"]]
    assert not any("Other Deposit" in text for text in annotations)
    assert any("Positive Balance" in text for text in annotations)
    assert nature[0]["type"] == "sunburst"
    assert nature[0]["labels"] == [
        "Total CASA", "FDR", "Scheme",
        "Positive Balance (Loans & Credit Card)", "Other Deposit",
    ]
    assert nature[0]["ids"] == nature[0]["labels"]
    assert nature[0]["parents"] == [""] * 5
    assert "Conv:" in nature[0]["text"][0] and "Isl:" in nature[0]["text"][0]
    assert "Scheme" in nature[0]["text"][2]
    assert "Conv:" in nature[0]["customdata"][2]
    assert nature[0]["text"][4] == "Other<br>Deposit"
    assert "Other Deposit" in nature[0]["customdata"][4]
    assert not any(item.value == "Total Deposit" for item in nature_app.caption)
    assert not any(
        "**Total Deposit**" in item.value for item in nature_app.markdown
    )
    assert not any(item.label == "Explore a category" for item in nature_app.selectbox)
    assert not any("Hover over a slice" in item.value for item in nature_app.caption)

    segment_app = _open_distribution_view("All", "deposit_distribution_segment")
    segment = chart_traces(segment_app, 0)
    assert not segment_app.exception
    assert segment[0]["type"] == "sunburst"
    assert segment[0]["labels"] == [
        "Corporate", "Liability and Wealth", "Treasury",
        "Agent Banking", "Retail", "Other",
    ]
    assert segment[0]["text"][1] == "Liability<br>and Wealth"
    assert "Liability and Wealth" in segment[0]["customdata"][1]
    bar = chart_traces(segment_app, 1)
    assert bar[0]["orientation"] == "h"
    assert len(bar[0]["y"]) == 6
    table = next(item.value for item in segment_app.html if 'class="dist-table"' in item.value)
    assert "Unit 5 (PPP)" in table and "Unit 7 (Cash Management)" in table
    assert table.count('class="dist-unit"') == 7


def test_segment_pie_corporate_drilldown_and_back() -> None:
    app = _open_distribution_view("All", "deposit_distribution_segment")
    app.session_state["segment_pie_path"] = ("Corporate",)
    app.run()
    assert not app.exception
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
    assert chart["labels"] == [
        "Unit 1", "Unit 2", "Unit 3", "Unit 4",
        "Unit 5 (PPP)", "Unit 6", "Unit 7 (Cash Management)",
    ]
    assert len(chart["marker"]["colors"]) == 7
    next(button for button in app.button if button.label == "Back one level").click().run()
    assert app.session_state["segment_pie_path"] == ()


def test_maturity_pie_shows_buckets_and_drilldown() -> None:
    app = _open_distribution_view("All", "deposit_distribution_maturity")
    assert not app.exception
    assert len(_kpi_cards(app)) == 0
    charts = app.get("plotly_chart")
    assert len(charts) == 2
    pie = json.loads(charts[0].proto.spec)["data"][0]
    bar = json.loads(charts[1].proto.spec)["data"][0]
    assert pie["type"] == "sunburst"
    assert pie["labels"] == ["0-1M", "2-3M", "4-6M", "7-12M", "Above 12M"]
    assert bar["type"] == "bar" and len(bar["y"]) == 5
    assert any('class="dist-table"' in item.value for item in app.html)

    app.session_state["maturity_pie_path"] = ("0-1M",)
    app.run()
    assert not app.exception
    pie = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
    assert pie["labels"] == ["Conventional", "Islamic"]
    assert any("of maturity bucket total" in item.value for item in app.markdown)
    next(button for button in app.button if button.label == "Back one level").click().run()
    assert app.session_state["maturity_pie_path"] == ()


def test_nature_pie_drilldown_and_navigation() -> None:
    app = _open_distribution_view("All", "deposit_distribution")

    app.session_state["nature_pie_path"] = ("Total CASA",)
    app.run()
    assert not app.exception
    assert app.session_state["nature_pie_path"] == ("Total CASA",)
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
    assert chart["labels"] == ["Current", "Savings", "SND"]
    assert len(app.dataframe) == 0
    assert len(app.get("plotly_chart")) == 2

    app.session_state["nature_pie_path"] = ("Total CASA", "Current")
    app.run()
    assert app.session_state["nature_pie_path"] == ("Total CASA", "Current")
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
    assert chart["labels"] == ["Conventional", "Islamic"]
    next(button for button in app.button if button.label == "Back one level").click().run()
    assert app.session_state["nature_pie_path"] == ("Total CASA",)
    next(button for button in app.button if button.label == "Main deposit chart").click().run()
    assert app.session_state["nature_pie_path"] == ()
    assert any("Distribution table" in item.value for item in app.markdown)


def test_nature_pie_resets_on_scope_change() -> None:
    app = _open_distribution_view("All", "deposit_distribution")
    app.session_state["nature_pie_path"] = ("FDR",)
    app.run()

    app.session_state["scope"] = "Islamic"
    app.run()

    assert not app.exception
    assert app.session_state["nature_pie_path"] == ()
    chart = json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]
    assert chart["labels"][1] == "FDR"


def _kpi_cards(app: AppTest) -> list[str]:
    return [
        element.value
        for element in app.html
        if isinstance(element.value, str) and 'class="kpi-card"' in element.value
    ]
