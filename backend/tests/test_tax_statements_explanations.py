"""K-08-T09 — plain-language explanation strings per adjustment category: every Schedule 1
category of the K-07 seed, the one-book groups, the balance-sheet reasons and the computed lines
have a label and a sentence; the statements carry them on every explanation row."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.corptax.statement_builder import build
from numo9.corptax.statement_explanations import EXPLANATIONS, explain
from numo9.corptax.statements import TAX_BS, TAX_IS
from numo9.ledger.tax_categories import SEED

from .asset_helpers import org_with_chart
from .corptax_helpers import t2_books

BS_KEYS = (
    "capital_assets_at_ucc",
    "income_tax_payable",
    "income_tax_current_year",
    "income_tax_earlier_years",
    "one_book_entries",
)


def test_every_category_and_reason_has_a_sentence() -> None:
    keys = [key for key, *_rest in SEED]
    for key in (*keys, "accounting_only", "tax_only", *BS_KEYS, "income_tax"):
        label, text = EXPLANATIONS[key]
        assert str(label) and str(text).endswith("."), key
    assert "CCA" in str(EXPLANATIONS["amortization"][1])
    assert "half" in str(EXPLANATIONS["meals_entertainment"][1])


@pytest.mark.django_db
def test_explain_falls_back_to_the_category_description() -> None:
    from numo9.ledger.models import TaxAdjustmentCategory

    TaxAdjustmentCategory.objects.create(
        key="k08_custom",
        schedule1_line="999",
        direction="addition",
        name="Custom addition",
        description="A custom amount added back.",
        sort=999,
    )
    assert explain("k08_custom") == ("Custom addition", "A custom amount added back.")
    assert explain("nothing_like_it") == ("nothing_like_it", "")


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    t2_books(books)
    return books


@pytest.mark.django_db
def test_statements_carry_the_sentences(org: Any) -> None:
    income = build(org, TAX_IS, 2026, "side_by_side").extras
    meals = income["explanations"]["account:6010"][0]
    assert meals["label"] == "Meals and entertainment (50 %)" and meals["schedule1_line"] == "121"
    assert meals["text"].startswith("Only half of meals")
    assert income["explanations"]["account:6500"][0]["text"].startswith("Amortization in the books")
    assert income["explanations"]["income_tax"][0]["text"]
    assert income["explanations"]["net_income_for_tax"][0]["amount"] == "-1500.00"
    groups = {g["key"]: g for g in income["adjustments"]}
    assert groups["cca"]["explanation"].startswith("Tax allows capital cost allowance")
    balance = build(org, TAX_BS, 2026, "side_by_side").extras
    for entries in balance["explanations"].values():
        for entry in entries:
            assert entry["label"] and entry["text"], entry
    assert balance["explanations"]["account:1621"][0]["label"] == (
        "Assets at undepreciated capital cost"
    )
