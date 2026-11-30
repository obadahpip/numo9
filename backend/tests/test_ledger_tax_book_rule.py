"""K-07-T03 — tax-only lines (``book = tax``) only on journals that may post the tax book.

ADR-0008 §1: a tax adjustment journal, a Closing or Depreciation journal, an opening balance, or a
system process that posts the tax book (``year_end``, ``conversion``, ``recode``, ``cca``,
``corporate_tax``). An invoice, a bill or a general journal is the same fact in both books: a line
with ``book = tax`` on it is refused (``ledger.journal.tax_book_type``), naming the line.
Accounting-only lines stay allowed on any journal; the database keeps ``book`` ∈ {both,
accounting, tax}.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.ledger.models import Account, JournalCategory, JournalType
from numo9.ledger.policy import JournalRuleError, may_post_tax_book
from numo9.ledger.services import post_entry, post_journal, save_draft
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 6, 15)


@pytest.fixture
def org() -> Organisation:
    organisation = Organisation.objects.create(name="Maple Bakery Inc.")
    with org_context(organisation):
        account(organisation, "1200", "Receivables", subtype="current_asset")
        account(organisation, "1550", "Accumulated CCA", subtype="accumulated_amortisation")
        account(organisation, "4000", "Sales", subtype="revenue")
        account(organisation, "5400", "Amortization")
    return organisation


def _lines(book: str) -> tuple[LineSpec, ...]:
    category = "cca" if book == "tax" else None  # K-07-T04
    return (
        LineSpec(
            Account.objects.get(code="5400"),
            debit=Decimal("100.00"),
            book=book,
            tax_category=category,
        ),
        LineSpec(Account.objects.get(code="1550"), credit=Decimal("100.00"), book=book),
    )


def test_invoice_line_in_the_tax_book_is_refused(org: Organisation) -> None:
    with org_context(org), pytest.raises(JournalRuleError) as raised:
        post_journal(
            JournalSpec(
                date=DAY,
                type=JournalType.SALES,
                source_type="sales.Invoice",
                source_id="inv-1",
                lines=(
                    LineSpec(Account.objects.get(code="1200"), debit=Decimal("50.00")),
                    LineSpec(Account.objects.get(code="4000"), credit=Decimal("50.00")),
                    *_lines("tax"),
                ),
            ),
            user=None,
        )
    codes = [e.code for e in raised.value.error_list]  # type: ignore[attr-defined]
    assert codes == ["ledger.journal.tax_book_type"] * 2
    assert raised.value.messages[0].startswith("Line 3 (5400")


def test_general_journal_in_the_tax_book_is_refused_and_its_draft_too(org: Organisation) -> None:
    with org_context(org):
        with pytest.raises(JournalRuleError) as raised:
            post_journal(JournalSpec(date=DAY, lines=_lines("tax")), user=None)
        assert "tax adjustment" in raised.value.messages[0]
        # A draft keeps any lines (C-03: the rules apply when posting); posting it is refused.
        draft = save_draft(JournalSpec(date=DAY, lines=_lines("tax")), user=None)
        with pytest.raises(JournalRuleError) as again:
            post_entry(draft, user=None)
        assert [e.code for e in again.value.error_list] == ["ledger.journal.tax_book_type"] * 2


def test_accounting_only_lines_are_allowed_on_any_journal(org: Organisation) -> None:
    with org_context(org):
        entry = post_journal(JournalSpec(date=DAY, lines=_lines("accounting")), user=None)
    assert entry.book_scope == "accounting"


@pytest.mark.parametrize(
    ("journal_type", "type_", "caller"),
    [
        (JournalCategory.TAX_ADJUSTMENT, JournalType.MANUAL, None),
        (JournalCategory.ADJUSTING, JournalType.OPENING, "conversion"),
        (JournalCategory.GENERAL, JournalType.ADJUSTMENT, "cca"),
        (JournalCategory.GENERAL, JournalType.ADJUSTMENT, "corporate_tax"),
        (JournalCategory.DEPRECIATION, JournalType.ADJUSTMENT, "depreciation"),
    ],
)
def test_allowed_tax_book_postings(
    org: Organisation, journal_type: str, type_: str, caller: str | None
) -> None:
    spec = JournalSpec(date=DAY, lines=(), journal_type=journal_type, type=type_)
    assert may_post_tax_book(spec, caller)
    with org_context(org):
        entry = post_journal(
            JournalSpec(date=DAY, lines=_lines("tax"), journal_type=journal_type, type=type_),
            user=None,
            caller=caller,
        )
    assert entry.book_scope == "tax"


def test_general_journal_without_a_process_may_not(org: Organisation) -> None:
    for journal_type in (JournalCategory.GENERAL, JournalCategory.ADJUSTING, "reclass"):
        spec = JournalSpec(date=DAY, lines=(), journal_type=journal_type)
        assert not may_post_tax_book(spec, None)
        assert not may_post_tax_book(spec, "payroll")


def test_database_refuses_an_unknown_book(org: Organisation) -> None:
    with org_context(org):
        entry = save_draft(JournalSpec(date=DAY, lines=_lines("both")), user=None)
        with pytest.raises(IntegrityError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO ledger_journalline (organisation_id, entry_id, line_no, account_id,"
                " debit, credit, book, tracking, description, tax_code)"
                " VALUES (%s, %s, 9, %s, 1, 0, 'books', '{}', '', '')",
                [org.pk, entry.pk, Account.objects.get(code="5400").pk],
            )
