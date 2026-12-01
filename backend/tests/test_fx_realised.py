"""R-02-T04 — realised exchange gain or loss on payment allocation, partial payments included.

Fixtures (USD; Bank of Canada 15 Jun 1.3684, 15 Jul 1.3500, 14 Aug 1.3800): an invoice of USD
1,000.00 + HST = USD 1,130.00 sits on AR at 1,546.29 CAD.

1. Paid in full on 15 Jul from a USD account: bank 1,525.50, AR −1,546.29, **loss 20.79**.
2. Partial payments at two rates: USD 500 on 15 Jul (bank 675.00, AR −684.20, loss 9.20) and
   USD 630 on 14 Aug (bank 869.40; it closes the invoice so AR takes the 862.09 left, gain 7.31):
   net loss 1.89 and AR exactly 0.00 CAD / 0.00 USD.
3. Overpayment USD 1,200 at 1.35: the USD 70 credit sits at 1.35 (94.50); applied later to an
   invoice of USD 70 (95.79) → loss 1.29 in an exchange journal; removing that allocation
   reverses it.
4. Voiding a payment reverses its journal and the realised loss with it.
5. A USD bill (AP 773.15) paid on 15 Jul at 1.35 (762.75): **gain 10.40**.
6. Credit note at 1.38 applied to the invoice at 1.3684: the difference is realised.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.banking.services import create_bank_account
from numo9.ledger.trial_balance import trial_balance
from numo9.purchases.bill_payments import pay_bill
from numo9.purchases.bill_posting import approve as approve_bill
from numo9.sales.models import CustomerCredit, PaymentAllocation
from numo9.sales.payment_changes import delete_payment, unallocate_payment
from numo9.sales.posting import approve
from numo9.sales.receipts import apply_credit, receive_payment
from numo9.tenancy.context import org_context
from tests.fx_helpers import DAY, D, enable, fx_books, ledger_lines, rate, role_balance
from tests.sales_helpers import draft

pytestmark = pytest.mark.django_db
HST = "sales.ON.standard"
JUL, AUG = dt.date(2026, 7, 15), dt.date(2026, 8, 14)


@pytest.fixture
def books() -> dict[str, Any]:
    books = fx_books()
    rate(DAY, "1.3684")
    rate(JUL, "1.3500")
    rate(AUG, "1.3800")
    books["usd_bank"] = create_bank_account(
        books["org"], type="chequing", display_name="TD USD", currency="USD"
    )
    return books


def usd_invoice(books: dict[str, Any], price: str = "1000.00", tax: str = HST) -> Any:
    return approve(draft(books, [("1", price, tax)], currency="USD"), books["owner"])


def receive(books: dict[str, Any], day: dt.date, amount: str, plan: Any = None) -> Any:
    return receive_payment(
        books["customer"], books["usd_bank"], day, D(amount), books["owner"], allocations=plan
    )


def fx_balance(books: dict[str, Any]) -> Decimal:
    return role_balance(books["org"], "fx_gain_loss")[0]


def test_paid_in_full_at_a_lower_rate_is_a_loss(books: dict[str, Any]) -> None:
    invoice = usd_invoice(books)
    payment = receive(books, JUL, "1130.00", [(invoice, D("1130.00"))])
    assert payment.exchange_rate == D("1.35")
    lines = {
        code: (debit, credit, foreign)
        for code, debit, credit, _currency, foreign in ledger_lines(
            payment.journal_entry, books["org"]
        )
    }
    assert lines[books["usd_bank"].gl_account.code] == (D("1525.50"), D("0"), D("1130.00"))
    assert lines["1100"] == (D("0"), D("1546.29"), D("-1130.00"))
    assert lines["4520"] == (D("20.79"), D("0"), None)
    with org_context(books["org"]):
        allocation = PaymentAllocation.objects.get(payment=payment)
        assert trial_balance("accounting").balanced
    assert (allocation.base_amount, allocation.realised_fx) == (D("1546.29"), D("-20.79"))
    assert allocation.fx_entry_id == payment.journal_entry_id
    assert role_balance(books["org"], "ar", books["customer"]) == (D("0"), D("0"))
    assert fx_balance(books) == D("20.79")


def test_partial_payments_at_two_rates_leave_nothing_on_ar(books: dict[str, Any]) -> None:
    invoice = usd_invoice(books)
    first = receive(books, JUL, "500.00", [(invoice, D("500.00"))])
    second = receive(books, AUG, "630.00", [(invoice, D("630.00"))])
    with org_context(books["org"]):
        one = PaymentAllocation.objects.get(payment=first)
        two = PaymentAllocation.objects.get(payment=second)
        invoice.refresh_from_db()
    assert (one.base_amount, one.realised_fx) == (D("684.20"), D("-9.20"))
    assert (two.base_amount, two.realised_fx) == (
        D("862.09"),
        D("7.31"),
    )  # closes: 1,546.29 − 684.20
    assert invoice.status == "paid"
    assert role_balance(books["org"], "ar", books["customer"]) == (D("0"), D("0"))
    assert fx_balance(books) == D("1.89")  # a net loss of 1.89


def test_overpayment_credit_applied_later_realises_its_own_difference(
    books: dict[str, Any],
) -> None:
    invoice = usd_invoice(books)
    payment = receive(books, JUL, "1200.00", [(invoice, D("1130.00"))])
    with org_context(books["org"]):
        credit = CustomerCredit.objects.get(payment=payment)
    assert (credit.amount, credit.exchange_rate) == (D("70.00"), D("1.35"))
    # bank 1,620.00 = AR 1,546.29 + credit 94.50 − loss 20.79
    assert role_balance(books["org"], "ar", books["customer"]) == (D("-94.50"), D("-70.00"))
    second = usd_invoice(books, "70.00", "")
    allocation = apply_credit(credit, second, D("70.00"), books["owner"], date=AUG)
    assert (allocation.base_amount, allocation.realised_fx) == (D("95.79"), D("-1.29"))
    assert allocation.fx_entry is not None
    assert ledger_lines(allocation.fx_entry, books["org"]) == [
        ("1100", D("0"), D("1.29"), "USD", D("0.00")),
        ("4520", D("1.29"), D("0"), None, None),
    ]
    assert role_balance(books["org"], "ar", books["customer"]) == (D("0"), D("0"))
    # removing it reverses the exchange journal: the invoice is owed again at 95.79
    unallocate_payment(allocation, books["owner"], reason="wrong invoice")
    assert role_balance(books["org"], "ar", books["customer"]) == (D("1.29"), D("0"))
    assert fx_balance(books) == D("20.79")


def test_voiding_a_payment_reverses_its_realised_loss(books: dict[str, Any]) -> None:
    invoice = usd_invoice(books)
    payment = receive(books, JUL, "1130.00", [(invoice, D("1130.00"))])
    delete_payment(payment, books["owner"], reason="bounced")
    assert fx_balance(books) == D("0")
    assert role_balance(books["org"], "ar", books["customer"]) == (D("1546.29"), D("1130.00"))
    with org_context(books["org"]):
        invoice.refresh_from_db()
    assert invoice.status in ("approved", "sent")


def test_credit_note_at_another_rate_realises_the_difference(books: dict[str, Any]) -> None:
    from numo9.sales.credit_notes import apply_credit_note
    from numo9.sales.credit_notes import approve as approve_note
    from tests.credit_note_helpers import credit_note

    invoice = usd_invoice(books, "100.00", "")  # 136.84
    note = approve_note(
        credit_note(
            books, [("1", "100.00", "")], currency="USD", contact=books["customer"], date=AUG
        ),
        books["owner"],
    )  # 138.00 at 1.38
    (application,) = apply_credit_note(note, [(invoice, D("100.00"))], books["owner"], date=AUG)
    assert (application.base_amount, application.realised_fx) == (D("136.84"), D("1.16"))
    assert role_balance(books["org"], "ar", books["customer"]) == (D("0"), D("0"))


def test_usd_bill_paid_at_a_lower_rate_is_a_gain() -> None:
    from numo9.orgsettings.models import TaxRegistration
    from tests.bill_helpers import DAY as BILL_DAY
    from tests.bill_helpers import bill, bill_books
    from tests.payment_helpers import fund

    books = bill_books()
    enable(books["org"])
    rate(BILL_DAY, "1.3684")
    rate(JUL, "1.3500")
    with org_context(books["org"]):
        TaxRegistration(
            organisation=books["org"],
            type="rt",
            number="123456782RT0001",
            effective_from=dt.date(2020, 1, 1),
        ).save()
    usd = create_bank_account(books["org"], type="chequing", display_name="USD", currency="USD")
    fund({**books, "bank": usd}, "5000.00")
    posted = approve_bill(
        bill(
            books,
            [("1", "500.00")],
            tax="purchase.ON.standard",
            currency="USD",
            supplier_invoice_no="U9",
        ),
        books["owner"],
    )
    payment = pay_bill(posted, usd, JUL, D("565.00"), books["owner"])
    assert (payment.exchange_rate, payment.base_amount, payment.realised_fx) == (
        D("1.35"),
        D("773.15"),
        D("10.40"),
    )
    lines = ledger_lines(payment.journal_entry, books["org"])
    assert lines[0][1:] == (D("773.15"), D("0"), "USD", D("565.00"))  # AP
    assert lines[1][1:] == (D("0"), D("762.75"), "USD", D("-565.00"))  # bank
    assert lines[2][1:] == (D("0"), D("10.40"), None, None)  # FX gain
    assert role_balance(books["org"], "ap", books["supplier"]) == (D("0"), D("0"))


def test_api_records_the_rate_and_shows_the_realised_loss(books: dict[str, Any]) -> None:
    from django.test import Client

    invoice = usd_invoice(books)
    client = Client()
    client.force_login(books["owner"])
    made = client.post(
        f"/api/v1/o/{books['org'].public_id}/payments-received",
        {
            "customer": str(books["customer"].public_id),
            "bank_account": str(books["usd_bank"].public_id),
            "date": JUL.isoformat(),
            "amount": "1130.00",
            "exchange_rate": "1.34",
            "allocations": [{"invoice": str(invoice.public_id), "amount": "1130.00"}],
        },
        content_type="application/json",
    )
    assert made.status_code == 201, made.content
    body = made.json()
    assert (body["currency"], D(body["exchange_rate"])) == ("USD", D("1.34"))
    (allocation,) = body["allocations"]
    # 1,130.00 × 1.34 = 1,514.20 against 1,546.29 on AR
    assert (allocation["base_amount"], allocation["realised_fx"]) == ("1546.29", "-32.09")
