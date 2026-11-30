"""K-07-T07 — opening balances per book at conversion: the conversion lines gain a tax column
(empty = the accounting balance); finalising opens each book with its own balances, and the
tax-book opening trial balance balances.

Acceptance: a tax column different from the accounting balance opens the account as an
``accounting`` line and a ``tax`` line; an empty one as one ``both`` line; the tax book's opening
trial balance is zero; an unbalanced tax column, or a tax column on an AR / AP control line, is
refused; the API reads and writes the tax columns.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.test import Client

from numo9.conversion.difference import difference
from numo9.conversion.finalise import ConversionRefused, finalise
from numo9.conversion.services import set_line
from numo9.ledger import balances
from numo9.ledger.models import JournalLine
from numo9.tenancy.context import org_context
from tests.conversion_helpers import acct, conversion_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return conversion_books()


def two_book_lines(books: dict[str, Any]) -> None:
    """Chequing 5 000; furniture 12 000 (tax: 9 000 — more CCA claimed than amortisation);
    shares 100; retained earnings 16 900 (tax: 13 900)."""
    session = books["session"]
    set_line(session, acct(books, "1010"), debit="5000.00")
    set_line(session, acct(books, "1620"), debit="12000.00", tax_debit="9000.00")
    set_line(session, acct(books, "3000"), credit="100.00")
    set_line(session, acct(books, "3200"), credit="16900.00", tax_credit="13900.00")


def test_empty_tax_column_opens_both_books_alike(books: dict[str, Any]) -> None:
    session = books["session"]
    set_line(session, acct(books, "1010"), debit="5000.00")
    # Same as accounting: stored as no tax column.
    line = set_line(session, acct(books, "3200"), credit="5000.00", tax_credit="5000.00")
    assert not line.has_tax_column
    finalise(session, books["owner"])
    with org_context(books["org"]):
        assert set(JournalLine.objects.values_list("book", flat=True)) == {"both"}


def test_tax_column_opens_each_book_with_its_balance(books: dict[str, Any]) -> None:
    two_book_lines(books)
    found = difference(books["session"])
    assert found.tax_balanced and found.as_dict()["tax"] == {
        "debits": "14000.00",
        "credits": "14000.00",
        "difference": "0.00",
        "balanced": True,
    }
    finalise(books["session"], books["owner"])
    org = books["org"]
    with org_context(org):
        rows = sorted(
            (line.account.code, line.book, line.debit, line.credit)
            for line in JournalLine.objects.select_related("account")
        )
        assert rows == [
            ("1010", "both", Decimal("5000.00"), Decimal("0.00")),
            ("1620", "accounting", Decimal("12000.00"), Decimal("0.00")),
            ("1620", "tax", Decimal("9000.00"), Decimal("0.00")),
            ("3000", "both", Decimal("0.00"), Decimal("100.00")),
            ("3200", "accounting", Decimal("0.00"), Decimal("16900.00")),
            ("3200", "tax", Decimal("0.00"), Decimal("13900.00")),
        ]
        for book in balances.BOOKS:
            assert sum(balances.balances(book, organisation=org).values()) == Decimal("0")
        tax = balances.balances("tax", organisation=org)
        assert tax[acct(books, "1620").pk] == Decimal("9000.00")
        assert balances.balances("accounting", organisation=org)[acct(books, "1620").pk] == Decimal(
            "12000.00"
        )


def test_unbalanced_tax_column_refused(books: dict[str, Any]) -> None:
    session = books["session"]
    set_line(session, acct(books, "1010"), debit="5000.00")
    set_line(session, acct(books, "1620"), debit="1000.00", tax_debit="900.00")
    set_line(session, acct(books, "3200"), credit="6000.00")
    with pytest.raises(ConversionRefused) as caught:
        finalise(session, books["owner"])
    assert caught.value.code == "conversion.tax_unbalanced"
    assert "100.00" in caught.value.messages[0]


def test_tax_column_on_a_control_line_refused(books: dict[str, Any]) -> None:
    session = books["session"]
    set_line(session, acct(books, "1100"), debit="10.00", tax_debit="20.00")
    codes = {reason.code for reason in difference(session).reasons}
    assert "conversion.tax_control" in codes


def test_tax_amount_one_side_only(books: dict[str, Any]) -> None:
    from django.core.exceptions import ValidationError

    with pytest.raises(ValidationError) as caught:
        set_line(books["session"], acct(books, "1620"), debit="1.00", tax_debit="1", tax_credit="2")
    codes = {e.code for errors in caught.value.error_dict.values() for e in errors}
    assert "conversion.line.tax_amount" in codes


def test_api_reads_and_writes_the_tax_columns(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    base = f"/api/v1/o/{books['org'].public_id}/conversion/"
    rows = [
        {"account": str(acct(books, "1010").public_id), "debit": "5000"},
        {"account": str(acct(books, "1620").public_id), "debit": "12000", "tax_debit": "9000"},
        {"account": str(acct(books, "3000").public_id), "credit": "100"},
        {"account": str(acct(books, "3200").public_id), "credit": "16900", "tax_credit": "13900"},
    ]
    saved = client.put(f"{base}lines", {"lines": rows}, content_type="application/json")
    assert saved.status_code == 200, saved.content
    assert saved.json()["difference"]["tax"]["balanced"] is True
    lines = {row["account"]["code"]: row for row in client.get(f"{base}lines").json()["lines"]}
    assert lines["1620"]["tax_debit"] == "9000.00" and lines["1620"]["tax_credit"] == "0.00"
    assert lines["1010"]["tax_debit"] is None
