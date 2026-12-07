"""P-03-T05 — the organisation's bill (E-02) from the practice's invoice, marked paid via the
Stripe Clearing / card account mapping; setting toggle. Acceptance: bill exists, paid, supplier =
practice.

Covers: Maple & Pine buys the T2 year-end package → one bill in its books from "Lakeview CPA"
(a supplier contact), the practice's invoice number as supplier invoice number, 1,850.00 on
"Accounting and bookkeeping fees" with purchase.ON.standard (ITC 240.50), total 2,090.50, posted
and paid in full from Stripe Clearing (status paid, AP back to 0); a replay makes no second bill;
the "paid from" setting pays from the chosen account; Quebec: purchase.QC.standard (GST + QST
recovered); the setting off → no bill (outcome disabled); an organisation without Accounting →
no bill (outcome no_accounting), the practice's side still recorded.
"""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from numo9.ledger.models import JournalLine
from numo9.orgsettings.service import get_settings
from numo9.payments.checkout import start_checkout
from numo9.payments.models import ServicePurchase
from numo9.practice import catalogue
from numo9.purchases.bill_payments import ap_account
from numo9.purchases.models import Bill, BillLine
from numo9.sales.models import Invoice
from numo9.tenancy.context import org_context, practice_context
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, gl_balance
from tests.shop_helpers import DAY, ShopWorld, checkout_event

pytestmark = pytest.mark.django_db
D = Decimal


class DenyBillsResolver:
    """Organisations named "Maple…" have no Accounting (their package lacks the bill features)."""

    def allows(self, organisation: Any, key: str) -> bool:
        return not (organisation is not None and organisation.name.startswith("Maple"))


@pytest.fixture(autouse=True)
def fake(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    FakeConnectGateway.reset()
    monkeypatch.setattr(catalogue, "today", lambda: DAY)
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


@pytest.fixture
def w() -> ShopWorld:
    return ShopWorld(client_books=True)


def bought(w: ShopWorld, organisation: Any, user: Any) -> ServicePurchase:
    purchase = start_checkout(w.year_end, organisation, user)
    checkout_event(w, purchase)
    checkout_event(w, purchase)
    with practice_context(w.firm):
        found: ServicePurchase = ServicePurchase.objects.get(pk=purchase.pk)
    return found


def test_a_paid_bill_from_the_practice(w: ShopWorld) -> None:
    purchase = bought(w, w.maple, w.ana)
    assert purchase.bill_outcome == "recorded" and purchase.bill_id is not None
    with org_context(w.books):
        invoice_number = Invoice.objects.get().number
    with org_context(w.maple):
        [bill] = Bill.objects.all()
        assert purchase.bill_id == bill.pk and purchase.bill_number == bill.number
        assert bill.contact.display_name == "Lakeview CPA" and "supplier" in bill.contact.roles
        assert bill.supplier_invoice_no == invoice_number == purchase.invoice_number
        assert (bill.subtotal, bill.tax_total, bill.total) == (
            D("1850.00"),
            D("240.50"),
            D("2090.50"),
        )
        assert bill.status == "paid" and bill.amount_paid == D("2090.50")
        [line] = BillLine.objects.filter(document=bill)
        assert line.account.name == "Accounting and bookkeeping fees"
        assert line.tax_code.code == "purchase.ON.standard"
        assert gl_balance(w.maple, ap_account()) == D("0.00")
        clearing = get_settings(w.maple).service_purchase_paid_from or None
        assert clearing is None
        payment_lines = JournalLine.objects.filter(
            entry__source_type="purchases.bill_payment"
        ).select_related("account")
        credited = {row.account.name for row in payment_lines if row.credit > 0}
        assert credited == {"Stripe Clearing"}


def test_paid_from_the_chosen_account(w: ShopWorld) -> None:
    from numo9.banking.services import create_bank_account

    card = create_bank_account(
        w.maple, type="credit_card", display_name="Visa business", user=w.ana
    )
    with org_context(w.maple):
        row = get_settings(w.maple)
        row.service_purchase_paid_from = card
        row.save()
    bought(w, w.maple, w.ana)
    with org_context(w.maple):
        lines = JournalLine.objects.filter(entry__source_type="purchases.bill_payment")
        assert {row.account_id for row in lines if row.credit > 0} == {card.gl_account_id}


def test_quebec_recovers_gst_and_qst(w: ShopWorld) -> None:
    purchase = bought(w, w.bleuet, w.lucie)
    with org_context(w.bleuet):
        bill = Bill.objects.get(pk=purchase.bill_id)
        [line] = BillLine.objects.filter(document=bill)
        assert line.tax_code.code == "purchase.QC.standard"
        assert (bill.tax_total, bill.total, bill.status) == (D("277.04"), D("2127.04"), "paid")


def test_setting_off_and_no_accounting(w: ShopWorld) -> None:
    with org_context(w.bleuet):
        row = get_settings(w.bleuet)
        row.service_purchase_bills = False
        row.save()
    assert bought(w, w.bleuet, w.lucie).bill_outcome == "disabled"
    with override_settings(
        NUMO9_ENTITLEMENT_RESOLVER="tests.test_payments_service_bill.DenyBillsResolver"
    ):
        purchase = bought(w, w.maple, w.ana)
    assert purchase.bill_outcome == "no_accounting" and purchase.bill_id is None
    assert purchase.status == "fulfilled" and purchase.invoice_id is not None
    for org in (w.maple, w.bleuet):
        with org_context(org):
            assert Bill.objects.count() == 0
