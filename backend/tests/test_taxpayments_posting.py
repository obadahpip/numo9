"""G-09-T17 — posting on confirmation: Dr the liability (per type) / Cr the source bank, dated the
payment date, book both, linked to the payment; the obligation's amount paid updated. Acceptance:
1,234.56 posts exactly; the trial balance stays balanced."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.corptax.models import InstalmentPayment
from numo9.ledger.models import JournalEntry
from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh as refresh_remittance
from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.obligations import refresh
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.posting import post_payment
from numo9.taxpayments.provider_route import send
from numo9.taxpayments.status_updates import confirm
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.models import StubSettings
from numo9.taxproviders.poller import poll_due
from numo9.tenancy.context import org_context
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile
from tests.taxpayment_helpers import D, confirmed_computation, period, registration, tax_return
from tests.taxprovider_helpers import route

pytestmark = pytest.mark.django_db


def lines(entry: JournalEntry | None) -> list[tuple[str, str, str, str]]:
    assert entry is not None
    with org_context(entry.organisation):
        return [
            (
                line.account.system_role or line.account.code,
                f"{line.debit:.2f}",
                f"{line.credit:.2f}",
                line.book,
            )
            for line in entry.lines.select_related("account").order_by("line_no")
        ]


def balanced(org: Any) -> bool:
    from django.db.models import Sum

    from numo9.ledger.models import JournalLine

    with org_context(org):
        totals = JournalLine.objects.aggregate(d=Sum("debit"), c=Sum("credit"))
    return bool(totals["d"] == totals["c"])


def stub(org: Any, bank: Any) -> None:
    route(org, "provider", "stub", source_account=bank)
    with org_context(org):
        StubSettings.objects.update_or_create(
            organisation=org, defaults={"forced_outcome": "pending"}
        )


def test_gst_1234_56_posts_exactly_and_tb_balances() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        org = chart_org()
        bank = chequing(org)
        stub(org, bank)
        rt = registration(org)
        tax_return(period(rt, D(2026, 8, 15)), {"113C": "1234.56"}, "filed")
        [obl] = refresh(org, ["sales_tax"])
        pay = send(start_payment(obl).payment)
        with org_context(org):
            StubTaxPaymentProvider().force(pay.provider_ref, "confirm")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
    with org_context(org):
        pay.refresh_from_db()
        obl = TaxObligation.objects.get(pk=obl.pk)
    entry = pay.journal
    assert entry is not None
    assert lines(entry) == [
        ("gst_hst_payable", "1234.56", "0.00", "both"),
        ("1010", "0.00", "1234.56", "both"),
    ]
    assert (entry.date, entry.type, entry.source_type, entry.source_id) == (
        dt.date(2026, 10, 20),
        "payment",
        "taxpayments.payment",
        str(pay.public_id),
    )
    assert pay.confirmation_no in entry.narration
    assert (obl.amount_paid, obl.balance, obl.status) == (
        Decimal("1234.56"),
        Decimal("0.00"),
        "paid",
    )
    assert balanced(org)
    again = post_payment(pay)  # a replayed confirmation posts nothing more
    assert again.journal_id == entry.pk
    with org_context(org):
        assert JournalEntry.objects.filter(source_type="taxpayments.payment").count() == 1


def test_payroll_remittance_posts_through_n07_mark_paid() -> None:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, "regular")
        post(approved_run(org, team), team["dana"])
        rem = refresh_remittance(org, PAY_DATE)
        assert rem is not None
        bank = chequing(org)
        [obl] = refresh(org, ["payroll"])
        pay = start_payment(obl, source_account=bank).payment
        confirmed = confirm(pay, "4418-0153")
    with org_context(org):
        confirmed.refresh_from_db()
        rem.refresh_from_db()
        obl.refresh_from_db()
    assert lines(confirmed.journal) == [
        ("cpp_payable", "573.08", "0.00", "both"),
        ("ei_payable", "204.62", "0.00", "both"),
        ("income_tax_withheld", "764.20", "0.00", "both"),
        ("1010", "0.00", "1541.90", "both"),
    ]
    assert confirmed.journal is not None
    assert confirmed.journal.source_type == "remittances.payment"
    assert (rem.status, rem.paid_amount) == ("paid", Decimal("1541.90"))
    assert (obl.amount_paid, obl.paid_elsewhere, obl.status) == (
        Decimal("1541.90"),
        Decimal("0.00"),
        "paid",
    )
    refresh(org, ["payroll"])  # rebuilding never double counts what G-09 paid
    with org_context(org):
        obl.refresh_from_db()
    assert (obl.amount_paid, obl.paid_elsewhere, obl.balance) == (
        Decimal("1541.90"),
        Decimal("0.00"),
        Decimal("0.00"),
    )


def test_corporate_instalment_posts_to_income_tax_payable_and_feeds_g08() -> None:
    org = chart_org()
    bank = chequing(org)
    confirmed_computation(org)
    obl = [o for o in refresh(org, ["corporate"]) if o.kind == "corp_instalment"][0]
    pay = start_payment(obl, source_account=bank, payment_date=D(2027, 3, 31)).payment
    done = confirm(pay, "RC-CONF-1")
    with org_context(org):
        done.refresh_from_db()
        feed = InstalmentPayment.objects.get()
    assert [row[1:3] for row in lines(done.journal)] == [
        ("3000.00", "0.00"),
        ("0.00", "3000.00"),
    ]
    assert (feed.tax_year, feed.amount, feed.source) == (2027, Decimal("3000.00"), "tax_payments")
    refresh(org, ["corporate"])
    with org_context(org):
        obl.refresh_from_db()
    assert (obl.amount_paid, obl.paid_elsewhere, obl.status) == (
        Decimal("3000.00"),
        Decimal("0.00"),
        "paid",
    )


def test_no_bank_account_posts_nothing_and_says_why() -> None:
    org = chart_org()
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "100.00"}, "filed")
    [obl] = refresh(org, ["sales_tax"])
    done = confirm(start_payment(obl).payment, "X-1")
    with org_context(org):
        done.refresh_from_db()
    assert done.journal_id is None and "bank account" in done.details["posting_error"]
