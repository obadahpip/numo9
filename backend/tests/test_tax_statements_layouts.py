"""K-08-T02 — statement layout definitions for the tax income statement and the tax balance sheet
(K-01 layout engine): both are registered reports, their layouts load, render in order and work
with K-01 layouts (save, rename, hide, reorder)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.corptax.statements import (
    BS_LAYOUT,
    IS_LAYOUT,
    TAX_BS,
    TAX_IS,
    Figures,
    default_layout,
    layout_of,
    render,
)
from numo9.reports.engine import ReportError, ReportResult, ReportRow, registry
from numo9.reports.layouts import apply_layout, save_draft

from .asset_helpers import org_with_chart

D = Decimal


def test_both_statements_are_registered_tax_reports() -> None:
    for report_id, slug in ((TAX_IS, "tax-income-statement"), (TAX_BS, "tax-balance-sheet")):
        report = registry.get(report_id)
        assert registry.get(slug) is report
        assert report.category == "tax"
        assert report.feature == "tax.corporate.read"
        assert report.permission == "tax.corporate.view"
        assert [p.name for p in report.params] == ["tax_year", "view"]


def test_params_need_a_tax_year_and_a_known_view() -> None:
    report = registry.get(TAX_IS)
    assert report.clean_params({"tax_year": "2026"}) == {"tax_year": 2026, "view": "tax"}
    assert isinstance(report.clean_params({})["tax_year"], int)  # generic runner: this year
    assert report.clean_params({"tax_year": 2026, "view": "side_by_side"})["view"] == (
        "side_by_side"
    )
    for raw, code in (
        ({"tax_year": "x"}, "reports.param.invalid"),
        ({"tax_year": "1200"}, "reports.param.invalid"),
        ({"tax_year": "2026", "view": "accounting"}, "reports.param.choice"),
        ({"tax_year": "2026", "book": "tax"}, "reports.param.unknown"),
    ):
        with pytest.raises(ReportError) as error:
            report.clean_params(raw)
        assert error.value.code == code


def test_layouts_have_unique_keys_and_the_computed_lines() -> None:
    for layout in (IS_LAYOUT, BS_LAYOUT):
        keys = [line.key for line in layout]
        assert len(keys) == len(set(keys))
        for line in layout:
            if line.total_of:
                assert line.total_of in keys
    is_keys = [line.key for line in IS_LAYOUT]
    assert is_keys[-3:] == ["net_income_for_tax", "income_tax", "net_income_after_tax"]
    bs_keys = [line.key for line in BS_LAYOUT]
    for key in (
        "section:capital_assets",
        "slot:ucc",
        "current_tax_payable",
        "retained_earnings",
        "current_year_earnings",
        "total:assets",
        "total:liabilities_and_equity",
    ):
        assert key in bs_keys
    with pytest.raises(ReportError):
        layout_of("profit_and_loss")


def test_render_follows_the_layout_and_sums_sections() -> None:
    figures = Figures(1)
    figures.accounts["section:revenue"] = [
        ReportRow("account:4000", "4000 · Sales", values=[D("100.00")], level=1),
        ReportRow("account:4010", "4010 · Service revenue", values=[D("50.00")], level=1),
    ]
    figures.values["net_income_for_tax"] = [D("150.00")]
    rows = render(IS_LAYOUT, figures)
    keys = [row.key for row in rows]
    # hide_zero sections without rows are left out with their totals
    assert "section:cost_of_sales" not in keys and "total:income_taxes" not in keys
    assert keys[:4] == ["section:revenue", "account:4000", "account:4010", "total:revenue"]
    by_key = {row.key: row for row in rows}
    assert by_key["total:revenue"].values == [D("150.00")]
    assert by_key["total:operating_expenses"].values == [D("0.00")]  # always shown
    assert keys.index("net_income_for_tax") < keys.index("income_tax")
    bs = render(BS_LAYOUT, Figures(3))
    assert [r.key for r in bs][:3] == [
        "section:assets",
        "section:current_assets",
        "total:current_assets",
    ]
    assert all(len(r.values) == 3 for r in bs if r.kind == "total")
    assert "current_tax_payable" not in [r.key for r in bs]  # a computed row nobody filled


@pytest.mark.django_db
def test_k01_layouts_load_for_both_statements() -> None:
    org = org_with_chart()
    for report_id in (TAX_IS, TAX_BS):
        config = default_layout(report_id)
        assert config["rows"][0]["key"] == layout_of(report_id)[0].key
        layout = save_draft(org, report_id, "Standard", params={"tax_year": 2026}, config=config)
        assert layout.report_id == report_id and layout.version == 1
    report = registry.get(TAX_IS)
    rows = render(IS_LAYOUT, Figures(1))
    result = ReportResult(report, {"tax_year": 2026, "view": "tax"}, [], rows, [])
    custom: dict[str, Any] = {
        "rows": [
            {"key": "net_income_for_tax", "label": "Taxable profit before tax"},
            {"key": "gross_profit", "hidden": True},
        ],
        "text_blocks": [{"after": "income_tax", "text": "Estimate for accountant review."}],
    }
    shown = apply_layout(result, custom)
    assert shown[0].key == "net_income_for_tax" and shown[0].label == "Taxable profit before tax"
    assert "gross_profit" not in [r.key for r in shown]
    at = [r.key for r in shown].index("income_tax")
    assert shown[at + 1].kind == "text"
    with pytest.raises(ReportError):
        save_draft(org, TAX_BS, "Broken", params={"tax_year": "soon"}, config={})
