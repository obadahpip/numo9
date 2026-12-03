"""FN-04-T06 — customer overdue-interest calculator (numo9.finance.credit_interest).

Acceptance fixture: 1,000.00 overdue 45 days at 1.5 % a month with a 15-day grace period →
1,000.00 × 18 % × 45 / 365 = 22.19 (interest runs from the due date once the grace period has
passed, actual/365). Also: nothing within the grace period; partial payments lower the balance
from their date (2,260.00 for 20 days + 1,660.00 for 20 days = 38.66); interest stops at payment;
the minimum charge; the next charge starts where the last ended; compound monthly and yearly;
from the books: a payment allocated across invoices, disputed invoices and opted-out customers
skipped with the reason, interest invoices never charged, the D-07 policy as fallback, and D-07
charging a monthly term at its annual equivalent. Property (Hypothesis): interest never falls as
days pass, for simple and compound terms with any payments.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.banking.services import create_bank_account
from numo9.contacts.models import PaymentTerm
from numo9.finance.credit_interest import (
    SKIP_DISPUTED,
    SKIP_GRACE,
    SKIP_INTEREST_INVOICE,
    SKIP_NO_RATE,
    SKIP_OPTED_OUT,
    InterestTerms,
    calculate,
    overdue_interest,
)
from numo9.sales.late_fees import late_fees
from numo9.sales.models import Invoice, LateFeeCharge, LateFeePolicy
from numo9.sales.posting import approve
from numo9.sales.receipts import receive_payment
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.sales_helpers import draft, sales_books

D = Decimal
DUE = dt.date(2026, 10, 16)
MONTHLY = InterestTerms(D("1.5"), "month", "simple", 15, D("0"))


def days(n: int) -> dt.date:
    return DUE + dt.timedelta(days=n)


# ---- the pure calculation ----------------------------------------------------------------------


def test_acceptance_fixture_1000_overdue_45_days() -> None:
    result = calculate(MONTHLY, D("1000.00"), [], DUE, days(45))
    assert result is not None
    assert (result.start, result.end, result.days) == (DUE, days(45), 45)
    assert result.amount == D("22.19")  # 1,000 × 18 % × 45 / 365 = 22.1918


def test_nothing_within_the_grace_period_then_from_the_due_date() -> None:
    assert calculate(MONTHLY, D("1000.00"), [], DUE, days(15)) is None
    result = calculate(MONTHLY, D("1000.00"), [], DUE, days(16))
    assert result is not None and (result.days, result.amount) == (16, D("7.89"))


def test_a_partial_payment_lowers_the_balance_from_its_date() -> None:
    result = calculate(MONTHLY, D("2260.00"), [(days(20), D("600.00"))], DUE, days(40))
    assert result is not None
    assert (result.days, result.balance, result.amount) == (40, D("1660.00"), D("38.66"))


def test_interest_stops_at_payment() -> None:
    paid = [(days(10), D("400.00")), (days(30), D("600.00"))]
    result = calculate(MONTHLY, D("1000.00"), paid, DUE, days(45))
    assert result is not None
    # 1,000 for 10 days + 600 for 20 days, nothing after the payment on day 30
    assert (result.end, result.days, result.amount) == (days(30), 30, D("10.85"))
    assert calculate(MONTHLY, D("1000.00"), [(DUE, D("1000.00"))], DUE, days(45)) is None


def test_the_minimum_charge() -> None:
    terms = InterestTerms(D("1.5"), "month", "simple", 15, D("5.00"))
    small = calculate(terms, D("80.00"), [], DUE, days(17))
    assert small is not None and (small.exact.quantize(D("0.01")), small.amount) == (
        D("0.67"),
        D("5.00"),
    )
    big = calculate(terms, D("1000.00"), [], DUE, days(45))
    assert big is not None and big.amount == D("22.19")


def test_the_next_charge_starts_where_the_last_ended() -> None:
    result = calculate(MONTHLY, D("1000.00"), [], DUE, days(75), charged_until=days(45))
    assert result is not None and (result.start, result.days, result.amount) == (
        days(45),
        30,
        D("14.79"),
    )
    assert calculate(MONTHLY, D("1000.00"), [], DUE, days(45), charged_until=days(45)) is None


def test_compound_interest() -> None:
    monthly = InterestTerms(D("1.5"), "month", "compound")
    yearly = InterestTerms(D("18"), "year", "compound")
    a_year = dt.date(2027, 10, 16)  # 365 days
    assert calculate(monthly, D("1000.00"), [], DUE, a_year).amount == D("195.62")  # type: ignore[union-attr]
    assert calculate(yearly, D("1000.00"), [], DUE, a_year).amount == D("180.00")  # type: ignore[union-attr]
    simple = calculate(InterestTerms(D("1.5"), "month"), D("1000.00"), [], DUE, a_year)
    assert simple is not None and simple.amount == D("180.00")


payments = st.lists(
    st.tuples(st.integers(min_value=0, max_value=400), st.integers(min_value=1, max_value=60000)),
    max_size=4,
)


@settings(max_examples=150, deadline=None)
@given(
    total=st.integers(min_value=1, max_value=10_000_000),
    rate=st.integers(min_value=1, max_value=8333),
    period=st.sampled_from(["month", "year"]),
    method=st.sampled_from(["simple", "compound"]),
    grace=st.integers(min_value=0, max_value=60),
    minimum=st.integers(min_value=0, max_value=2000),
    paid=payments,
    first=st.integers(min_value=0, max_value=400),
    extra=st.integers(min_value=0, max_value=400),
)
def test_interest_never_falls_as_days_pass(
    total: int,
    rate: int,
    period: str,
    method: str,
    grace: int,
    minimum: int,
    paid: list[tuple[int, int]],
    first: int,
    extra: int,
) -> None:
    terms = InterestTerms(D(rate) / 1000, period, method, grace, D(minimum) / 100)
    moves = [(days(n), D(cents) / 100) for n, cents in paid]
    amount = D(total) / 100

    def interest(n: int) -> Decimal:
        found = calculate(terms, amount, moves, DUE, days(n))
        return found.amount if found else D("0")

    assert interest(first) <= interest(first + extra)


# ---- from the books ----------------------------------------------------------------------------


@pytest.fixture
def ledger(db: Any) -> dict[str, Any]:
    books = sales_books()
    books.update(people(books["org"]))
    org = books["org"]
    with org_context(org):
        books["term"] = PaymentTerm.objects.create(
            organisation=org,
            name_i18n={"en-ca": "Net 30, 1.5 % a month"},
            days=30,
            late_interest_pct=D("1.5"),
            late_interest_period="month",
            late_interest_grace_days=15,
            late_interest_minimum=D("5.00"),
        )
    books["bank"] = create_bank_account(org, type="chequing", display_name="TD Chequing")
    return books


def invoice(books: dict[str, Any], price: str, due: dt.date, province: str = "ON") -> Invoice:
    made = draft(books, [("1", price, "")], province=province)  # no tax: total = price
    with org_context(books["org"]):
        made.due_date = due
        made.terms = books["term"]
        made.save(update_fields=["due_date", "terms"])
    return approve(made, books["owner"])


def by_number(lines: list[Any]) -> dict[str, Any]:
    return {line.number: line for line in lines}


@pytest.mark.django_db
def test_from_the_books_with_a_payment_across_invoices(ledger: dict[str, Any]) -> None:
    first = invoice(ledger, "1000.00", DUE)
    second = invoice(ledger, "2260.00", DUE)
    customer = ledger["customers"]["ON"]
    # one payment of 1,600.00 on day 20: oldest first — 1,000.00 to the first, 600.00 to the
    # second, so the first stops earning on day 20 and the second goes on at 1,660.00
    receive_payment(customer, ledger["bank"], days(20), D("1600.00"), ledger["owner"])
    found = by_number(overdue_interest(ledger["org"], days(40)))
    assert first.number not in found  # paid: no longer open
    line = found[second.number]
    assert (line.currency, line.balance, line.amount) == ("CAD", D("1660.00"), D("38.66"))
    assert line.calculation is not None and line.calculation.start == DUE


@pytest.mark.django_db
def test_skipped_invoices_carry_the_reason(ledger: dict[str, Any]) -> None:
    org = ledger["org"]
    disputed = invoice(ledger, "3390.00", DUE)
    recent = invoice(ledger, "450.00", days(35))
    opted_out = invoice(ledger, "800.00", DUE, province="BC")
    no_rate = invoice(ledger, "500.00", DUE, province="QC")
    with org_context(org):
        Invoice.objects.filter(pk=disputed.pk).update(disputed=True)
        Invoice.objects.filter(pk=no_rate.pk).update(terms=None)
        type(opted_out.contact).objects.filter(pk=opted_out.contact_id).update(
            reminders_opt_out=True
        )
    as_at = days(45)
    assert overdue_interest(org, as_at) == []
    found = by_number(overdue_interest(org, as_at, include_skipped=True))
    assert {n: line.skipped for n, line in found.items()} == {
        disputed.number: SKIP_DISPUTED,
        recent.number: SKIP_GRACE,
        opted_out.number: SKIP_OPTED_OUT,
        no_rate.number: SKIP_NO_RATE,
    }
    assert all(line.amount == D("0") for line in found.values())


@pytest.mark.django_db
def test_policy_fallback_and_no_interest_on_interest(ledger: dict[str, Any]) -> None:
    org = ledger["org"]
    plain = invoice(ledger, "1000.00", DUE)
    with org_context(org):
        Invoice.objects.filter(pk=plain.pk).update(terms=None)
        LateFeePolicy.objects.create(
            organisation=org, is_active=True, rate_pct=D("24"), grace_days=10, min_fee=D("0")
        )
    (line,) = overdue_interest(org, days(31))
    assert (line.terms.annual_pct, line.amount) == (D("24"), D("20.38"))  # type: ignore[union-attr]
    fee = invoice(ledger, "20.38", days(1))
    with org_context(org):
        LateFeeCharge.objects.create(
            organisation=org,
            invoice=plain,
            start=DUE,
            end=days(31),
            days=31,
            balance=D("1000.00"),
            rate_pct=D("24"),
            amount=D("20.38"),
            target="fee_invoice",
            fee_invoice=fee,
        )
    found = by_number(overdue_interest(org, days(61), include_skipped=True))
    assert found[fee.number].skipped == SKIP_INTEREST_INVOICE
    assert found[plain.number].calculation.start == days(31)
    assert found[plain.number].amount == D("19.73")  # 1,000 × 24 % × 30 / 365


@pytest.mark.django_db
def test_d07_charges_a_monthly_term_at_its_annual_rate(ledger: dict[str, Any]) -> None:
    org = ledger["org"]
    invoice(ledger, "1000.00", DUE)
    with org_context(org):
        LateFeePolicy.objects.create(
            organisation=org, is_active=True, rate_pct=D("5"), grace_days=15, min_fee=D("0")
        )
    (fee,) = late_fees(org, days(45))
    assert (fee.rate_pct, fee.amount) == (D("18.0"), D("22.19"))
