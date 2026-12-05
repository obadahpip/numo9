"""K-10-T04 — adjustment validation: balanced, accounts active, book rules from K-07.

Acceptance: an unbalanced adjustment is refused (with the ledger's message naming the book and
the difference). Also: a valid adjustment passes in each book; every problem listed at once;
archived and parent accounts, fewer than two lines and a line on both sides refused; the K-07
book rules (tax-only ⇒ Tax adjustment, a Tax adjustment in the tax book only, its P&L lines need
a Schedule 1 category, never a bank account); the journal the adjustment becomes (type, book,
narration, source).
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.adjustments.validation import (
    SOURCE_TYPE,
    AdjustmentInvalid,
    journal_spec,
    problems,
    validate_adjustment,
)
from numo9.ledger.models import Account, TaxAdjustmentCategory
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.adjustment_helpers import YEAR_END, chart, make_adjustment
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Refined Interiors Inc.")


@pytest.fixture(autouse=True)
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def acc(org: Organisation) -> dict[str, Account]:
    return chart(org)


def codes(item: Any) -> list[str]:
    return [p["code"] for p in problems(item)]


def test_unbalanced_refused(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(org, [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "100.00")])
    with pytest.raises(AdjustmentInvalid) as raised:
        validate_adjustment(item)
    # once per book the adjustment touches (both books)
    assert [e.code for e in raised.value.error_list] == ["ledger.journal.unbalanced"] * 2
    messages = [p["message"] for p in problems(item)]
    assert "Debits 120.00 ≠ credits 100.00 in the accounting book (difference 20.00)." in messages
    accounting_only = make_adjustment(
        org, [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "100.00")], book="accounting"
    )
    assert codes(accounting_only) == ["ledger.journal.unbalanced"]


@pytest.mark.parametrize("book", ["both", "accounting"])
def test_balanced_passes(org: Organisation, acc: dict[str, Account], book: str) -> None:
    item = make_adjustment(
        org, [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "120.00")], book=book
    )
    checked = validate_adjustment(item)
    assert checked.book_scope == book
    assert problems(item) == []


def test_every_problem_listed(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(
        org, [(acc["prepaid"], "5.00", "5.00"), (acc["fees"], "", ""), (acc["travel"], "", "1.00")]
    )
    found = codes(item)
    assert found.count("ledger.journal.line_one_side") == 2
    assert "ledger.journal.unbalanced" in found  # 5.00 ≠ 6.00, listed with the line problems


def test_too_few_lines(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(org, [(acc["prepaid"], "5.00", "")])
    assert "ledger.journal.too_few_lines" in codes(item)


def test_archived_account_refused(org: Organisation, acc: dict[str, Account]) -> None:
    from numo9.ledger.archive import archive_account

    old = account(org, "5999", "Old expenses")
    item = make_adjustment(org, [(old, "5.00", ""), (acc["fees"], "", "5.00")])
    archive_account(old)
    assert codes(item) == ["ledger.account.archived"]
    assert "archived" in problems(item)[0]["message"]


def test_parent_account_refused(org: Organisation, acc: dict[str, Account]) -> None:
    account(org, "5591", "Licences", parent=acc["fees"])
    item = make_adjustment(org, [(acc["prepaid"], "5.00", ""), (acc["fees"], "", "5.00")])
    assert codes(item) == ["ledger.account.not_leaf"]


def test_tax_only_must_be_a_tax_adjustment(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(
        org, [(acc["prepaid"], "5.00", ""), (acc["shareholder"], "", "5.00")], book="tax"
    )
    assert codes(item) == ["ledger.journal.tax_book_type"] * 2


def test_tax_adjustment_in_the_tax_book_only(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(
        org,
        [(acc["prepaid"], "5.00", ""), (acc["shareholder"], "", "5.00")],
        book="both",
        journal_type="tax_adjustment",
    )
    assert codes(item) == ["ledger.journal.tax_adjustment_book"] * 2


def test_tax_adjustment_pl_line_needs_category(org: Organisation, acc: dict[str, Account]) -> None:
    lines = [(acc["travel"], "", "58.00"), (acc["shareholder"], "58.00", "")]
    item = make_adjustment(org, lines, book="tax", journal_type="tax_adjustment")
    assert codes(item) == ["ledger.journal.tax_category_required"]
    meals = TaxAdjustmentCategory.objects.get(key="meals_entertainment")
    good = make_adjustment(
        org, lines, book="tax", journal_type="tax_adjustment", tax_categories={1: meals}
    )
    assert problems(good) == []


def test_tax_adjustment_never_on_a_bank_account(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(
        org,
        [(acc["petty"], "5.00", ""), (acc["shareholder"], "", "5.00")],
        book="tax",
        journal_type="tax_adjustment",
    )
    assert codes(item) == ["ledger.journal.tax_adjustment_bank"]


def test_the_journal_it_becomes(org: Organisation, acc: dict[str, Account]) -> None:
    item = make_adjustment(
        org,
        [(acc["prepaid"], "120.00", ""), (acc["fees"], "", "120.00")],
        book="accounting",
        journal_type="reclass",
        description="Prepaid licence",
    )
    spec = journal_spec(item)
    assert (spec.type, spec.journal_type, spec.date) == ("manual", "reclass", YEAR_END)
    assert spec.narration == "AJE-1 · Prepaid licence"
    assert (spec.source_type, spec.source_id) == (SOURCE_TYPE, str(item.public_id))
    assert [line.book for line in spec.lines] == ["accounting", "accounting"]
    assert [(line.debit, line.credit) for line in spec.lines] == [
        (D("120.00"), D("0.00")),
        (D("0.00"), D("120.00")),
    ]
