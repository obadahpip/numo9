"""R-02-T01 — currency, rate and foreign amount on documents and journal lines.

Acceptance: the migration applies (the columns and checks exist) and the trial balance in CAD
balances with foreign-currency lines: ``debit`` / ``credit`` stay the CAD ledger amount, the
document's amount rides along in ``foreign_amount`` (signed like the line) with its currency and
rate. A reversal mirrors the foreign amount; the validation refuses a foreign amount without its
currency, the base currency as a "foreign" one, an amount on the wrong side or in fractions of a
cent, and a rate of zero; the database refuses a currency without an amount.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.ledger.models import Account, JournalEntry, JournalLine, JournalStatus
from numo9.ledger.services import post_journal, reverse
from numo9.ledger.trial_balance import trial_balance
from numo9.ledger.validation import JournalInvalid, JournalSpec, LineSpec
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account

pytestmark = pytest.mark.django_db

DATE = dt.date(2026, 11, 3)
RATE = Decimal("1.3684000000")


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple Exports Inc.")


@pytest.fixture
def _active(org: Organisation) -> Iterator[None]:
    with org_context(org):
        yield


@pytest.fixture
def acc(org: Organisation, _active: None) -> dict[str, Account]:
    return {
        "ar": account(org, "1100", "Accounts receivable", subtype="current_asset"),
        "sales": account(org, "4000", "Sales", subtype="revenue"),
    }


def usd_invoice(acc: dict[str, Account], **ar: object) -> JournalSpec:
    """USD 1,000.00 at 1.3684: Dr AR 1,368.40 (USD 1,000.00) / Cr Sales 1,368.40 (USD −1,000)."""
    return JournalSpec(
        date=DATE,
        type="sales",
        lines=(
            LineSpec(
                acc["ar"],
                debit=Decimal("1368.40"),
                currency="USD",
                foreign_amount=Decimal("1000.00"),
                exchange_rate=RATE,
                **ar,  # type: ignore[arg-type]
            ),
            LineSpec(
                acc["sales"],
                credit=Decimal("1368.40"),
                currency="USD",
                foreign_amount=Decimal("-1000.00"),
                exchange_rate=RATE,
            ),
        ),
    )


def _columns(table: str) -> dict[str, str]:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name, data_type FROM information_schema.columns WHERE table_name = %s",
            [table],
        )
        return dict(cursor.fetchall())


def test_migration_adds_the_columns() -> None:
    line = _columns("ledger_journalline")
    assert line["currency"] == "character varying"
    assert line["foreign_amount"] == "numeric"
    assert line["exchange_rate"] == "numeric"
    for table in (
        "sales_invoice",
        "sales_creditnote",
        "sales_quote",
        "purchases_bill",
        "purchases_suppliercredit",
        "purchases_purchaseorder",
    ):
        assert "exchange_rate" in _columns(table), table


def test_foreign_lines_post_and_the_cad_trial_balance_balances(
    acc: dict[str, Account],
) -> None:
    entry = post_journal(usd_invoice(acc))
    lines = list(JournalLine.objects.filter(entry=entry).order_by("line_no"))
    assert [(x.debit, x.credit) for x in lines] == [
        (Decimal("1368.40"), Decimal("0.00")),
        (Decimal("0.00"), Decimal("1368.40")),
    ]
    assert [(x.currency, x.foreign_amount, x.exchange_rate) for x in lines] == [
        ("USD", Decimal("1000.00"), RATE),
        ("USD", Decimal("-1000.00"), RATE),
    ]
    assert all(x.is_foreign for x in lines)
    tb = trial_balance("accounting")
    assert tb.balanced
    assert tb.total_debit == Decimal("1368.40")  # CAD — never the USD figure


def test_base_currency_lines_keep_the_fields_empty(acc: dict[str, Account]) -> None:
    spec = JournalSpec(
        date=DATE,
        lines=(
            LineSpec(acc["ar"], debit=Decimal("10.00")),
            LineSpec(acc["sales"], credit=Decimal("10.00")),
        ),
    )
    entry = post_journal(spec)
    line = JournalLine.objects.filter(entry=entry).first()
    assert line is not None
    assert (line.currency, line.foreign_amount, line.exchange_rate) == (None, None, None)
    assert not line.is_foreign


def test_reversal_mirrors_the_foreign_amount(acc: dict[str, Account]) -> None:
    entry = post_journal(usd_invoice(acc))
    reversal = reverse(entry)
    mirrored = list(JournalLine.objects.filter(entry=reversal).order_by("line_no"))
    assert [(x.credit, x.foreign_amount) for x in mirrored][0] == (
        Decimal("1368.40"),
        Decimal("-1000.00"),
    )
    assert [(x.debit, x.foreign_amount) for x in mirrored][1] == (
        Decimal("1368.40"),
        Decimal("1000.00"),
    )
    entry.refresh_from_db()
    assert entry.status == JournalStatus.REVERSED
    assert trial_balance("accounting").rows == ()


def test_post_audit_lists_the_foreign_amount(acc: dict[str, Account]) -> None:
    from numo9.audit.models import AuditEvent

    entry = post_journal(usd_invoice(acc))
    event = AuditEvent.objects.get(
        action="ledger.journalentry.posted", object_id=str(entry.public_id)
    )
    first = event.meta["lines"][0]
    assert (first["currency"], first["foreign_amount"]) == ("USD", "1000.00")


@pytest.mark.parametrize(
    ("ar", "code"),
    [
        ({"currency": "", "foreign_amount": Decimal("1")}, "foreign_currency_missing"),
        ({"currency": "CAD"}, "foreign_currency_base"),
        ({"currency": "US1"}, "foreign_currency_invalid"),
        ({"foreign_amount": Decimal("-1000.00")}, "foreign_amount_side"),
        ({"foreign_amount": Decimal("1000.001")}, "foreign_amount_invalid"),
        ({"foreign_amount": 1000.0}, "foreign_amount_invalid"),
        ({"exchange_rate": Decimal("0")}, "exchange_rate_invalid"),
    ],
)
def test_validation_refuses_bad_foreign_fields(
    acc: dict[str, Account], ar: dict[str, object], code: str
) -> None:
    spec = usd_invoice(acc)
    first = spec.lines[0]
    values = {
        "currency": first.currency,
        "foreign_amount": first.foreign_amount,
        "exchange_rate": first.exchange_rate,
        **ar,
    }
    bad = JournalSpec(
        date=DATE,
        lines=(LineSpec(acc["ar"], debit=Decimal("1368.40"), **values), spec.lines[1]),  # type: ignore[arg-type]
    )
    with pytest.raises(JournalInvalid) as raised:
        post_journal(bad)
    assert f"ledger.journal.{code}" in {e.code for e in raised.value.error_list}
    assert not JournalEntry.objects.exists()


def test_zero_foreign_amount_is_a_cad_only_adjustment(acc: dict[str, Account]) -> None:
    """A revaluation moves CAD on a foreign line without touching its foreign amount."""
    spec = JournalSpec(
        date=DATE,
        lines=(
            LineSpec(acc["ar"], debit=Decimal("5.00"), currency="USD", foreign_amount=Decimal(0)),
            LineSpec(acc["sales"], credit=Decimal("5.00")),
        ),
    )
    entry = post_journal(spec)
    line = JournalLine.objects.get(entry=entry, line_no=1)
    assert (line.currency, line.foreign_amount) == ("USD", Decimal("0.00"))


def test_database_refuses_a_currency_without_an_amount(
    org: Organisation, acc: dict[str, Account]
) -> None:
    entry = JournalEntry.objects.create(organisation=org, date=DATE)
    with pytest.raises(IntegrityError), transaction.atomic():
        JournalLine.objects.create(
            organisation=org,
            entry=entry,
            line_no=1,
            account=acc["ar"],
            debit=Decimal("1.00"),
            currency="USD",
        )


def test_document_exchange_rate_defaults_to_one_and_must_be_positive() -> None:
    from tests.sales_helpers import draft, sales_books  # noqa: PLC0415

    books = sales_books()
    invoice = draft(books, [("1", "100", "")])
    with org_context(books["org"]):
        invoice.refresh_from_db()
        assert invoice.exchange_rate == Decimal("1")
        invoice.exchange_rate = Decimal("0")
        with pytest.raises(IntegrityError), transaction.atomic():
            invoice.save(update_fields=["exchange_rate"])
