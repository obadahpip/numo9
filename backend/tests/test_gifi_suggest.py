"""G-07-T03 — GIFI auto-suggest for new accounts (type + keyword rules).

Acceptance: a new "Meals" expense suggests 8523. Also: template names suggest the template's
code; French names work; a keyword only applies when its code fits the account type; the
sub-type default is the last resort; every rule's code is on the list and assignable.
"""

from __future__ import annotations

import pytest

from numo9.ledger.models import SUBTYPE_TYPE, TYPE_GIFI_SECTIONS, GifiCode
from numo9.ledger.template import get_template
from numo9.tax.gifi_suggest import KEYWORD_RULES, SUBTYPE_DEFAULTS, suggest, suggest_for_account

from .asset_helpers import org_with_chart
from .gifi_helpers import new_account

pytestmark = pytest.mark.django_db


def test_new_meals_expense_suggests_8523() -> None:
    first = suggest("Meals", "operating_expense")[0]
    assert (first.code, first.rule, first.matched) == ("8523", "keyword", "meal")
    assert first.description == "Meals and entertainment"


def test_new_account_suggestion() -> None:
    org = org_with_chart()
    meals = new_account(org, "6015", "Meals – client lunches", "operating_expense")
    assert meals.gifi_id is None
    assert suggest_for_account(meals)[0].code == "8523"


@pytest.mark.parametrize(
    ("name", "subtype", "code", "rule"),
    [
        ("Meals and entertainment", "operating_expense", "8523", "template"),
        ("Repas d'affaires", "operating_expense", "8523", "keyword"),
        ("Frais bancaires", "operating_expense", "8715", "keyword"),
        ("Interest on loan", "operating_expense", "8710", "keyword"),
        ("Interest earned", "other_income", "8094", "keyword"),
        ("Rent", "operating_expense", "8911", "template"),
        ("Office rent", "operating_expense", "8911", "keyword"),
        ("Rental income", "other_income", "8141", "keyword"),
        ("Car lease", "operating_expense", "9281", "keyword"),
        ("Credit card fees", "operating_expense", "9270", "type"),  # "card" isn't "car"
        ("Delivery truck", "fixed_asset", "1742", "keyword"),
        ("TD Visa", "current_liability", "2960", "type"),
        ("Miscellaneous", "operating_expense", "9270", "type"),
        ("Dividends paid", "dividends", "3700", "keyword"),
        ("Sous-traitants", "cost_of_sales", "8360", "keyword"),
    ],
)
def test_rules(name: str, subtype: str, code: str, rule: str) -> None:
    first = suggest(name, subtype)[0]
    assert (first.code, first.rule) == (code, rule), suggest(name, subtype)


def test_at_most_three_distinct_codes_that_fit_the_type() -> None:
    found = suggest("Office rent and software", "operating_expense")
    assert len(found) == 3 and len({item.code for item in found}) == 3
    sections = TYPE_GIFI_SECTIONS["expense"]
    codes = {row.code: row for row in GifiCode.objects.filter(code__in=[f.code for f in found])}
    assert all(codes[item.code].section in sections for item in found)
    assert suggest("Anything", "no_such_subtype") == []


def test_every_rule_code_is_assignable_and_defaults_fit_their_type() -> None:
    codes = {row.code: row for row in GifiCode.objects.all()}
    for _keywords, code in KEYWORD_RULES:
        assert codes[code].is_assignable, code
    assert set(SUBTYPE_DEFAULTS) == set(SUBTYPE_TYPE)
    for subtype, code in SUBTYPE_DEFAULTS.items():
        assert codes[code].is_assignable, code
        assert codes[code].section in TYPE_GIFI_SECTIONS[SUBTYPE_TYPE[subtype]], subtype


def test_every_template_row_suggests_its_own_code() -> None:
    for row in get_template().accounts:
        assert suggest(row.name, row.subtype)[0].code == row.gifi, row.name
