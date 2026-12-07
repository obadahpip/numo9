"""G-09-T36 — deliverable acceptance, end to end through the API (phase plan G-09 card):

- a GST period with net tax 1,234.56 paid through the test (stub) provider posts exactly that to
  GST/HST payable and the chosen bank account, marks the period paid and stores the confirmation;
- a second "pay" for the same period is refused;
- the assisted route records the same posting;
- the payroll remittance calendar shows "paid" after confirmation.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.db.models import Sum
from django.test import Client
from freezegun import freeze_time

from numo9.ledger.models import JournalLine
from numo9.tax.models import FilingPeriod
from numo9.taxpayments.models import TaxPayment
from numo9.taxproviders.adapters.stub import StubTaxPaymentProvider
from numo9.taxproviders.poller import poll_due
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready

pytestmark = pytest.mark.django_db


def lines(org: Any, payment: TaxPayment) -> list[tuple[str, str, str, str]]:
    with org_context(org):
        return [
            (
                line.account.system_role or line.account.code,
                f"{line.debit:.2f}",
                f"{line.credit:.2f}",
                line.book,
            )
            for line in JournalLine.objects.filter(entry_id=payment.journal_id)
            .select_related("account")
            .order_by("line_no")
        ]


def browser(user: Any) -> Client:
    client = Client()
    client.force_login(user)
    return client


def test_gst_1234_56_through_the_stub_posts_exactly_marks_paid_and_refuses_a_second_pay() -> None:
    with freeze_time("2026-10-20 15:00:00", tick=True):
        ctx = ready()
        org, obl = ctx["org"], ctx["obl"]
        client = browser(ctx["owner"])
        base = f"/api/v1/o/{org.public_id}/tax-payments"
        body = {"obligation": str(obl.public_id), "source_account": str(ctx["bank"].public_id)}
        paid = client.post(f"{base}/payments/", body, "application/json")
        assert paid.status_code == 201
        ref = paid.json()["payment"]["provider_ref"]
        with org_context(org):
            StubTaxPaymentProvider().force(ref, "confirm")
    with freeze_time("2026-10-20 15:06:00", tick=True):
        poll_due()
        payment_id = paid.json()["payment"]["id"]
        shown = client.get(f"{base}/payments/{payment_id}").json()
        again = client.post(f"{base}/payments/", body, "application/json")
    with org_context(org):
        payment = TaxPayment.objects.get(public_id=payment_id)
        filing = FilingPeriod.objects.get(public_id=obl.source_ref)
        totals = JournalLine.objects.aggregate(d=Sum("debit"), c=Sum("credit"))
    assert payment.status == "confirmed" and payment.confirmation_no
    assert shown["confirmation_no"] == payment.confirmation_no
    assert lines(org, payment) == [
        ("gst_hst_payable", "1234.56", "0.00", "both"),
        ("1010", "0.00", "1234.56", "both"),
    ]
    assert totals["d"] == totals["c"]  # trial balance balanced
    assert filing.status == "paid"
    assert again.status_code == 400 and again.json()["code"] == "taxpayments.preflight"
    with org_context(org):
        assert TaxPayment.objects.filter(obligation=obl).count() == 1


def test_assisted_route_records_the_same_posting() -> None:
    with freeze_time("2026-10-25 15:00:00", tick=True):
        ctx = ready("Érable & Pin Ltée", route_kind="assisted")
        org, obl = ctx["org"], ctx["obl"]
        recorded = browser(ctx["owner"]).post(
            f"/api/v1/o/{org.public_id}/tax-payments/obligations/{obl.public_id}/record",
            {
                "paid_on": "2026-10-24",
                "confirmation_no": "CRA-5521",
                "source_account": str(ctx["bank"].public_id),
            },
            "application/json",
        )
    assert recorded.status_code == 201
    with org_context(org):
        payment = TaxPayment.objects.get(public_id=recorded.json()["id"])
        filing = FilingPeriod.objects.get(public_id=obl.source_ref)
    assert (payment.route, payment.status, payment.confirmation_no) == (
        "assisted",
        "confirmed",
        "CRA-5521",
    )
    assert lines(org, payment) == [
        ("gst_hst_payable", "1234.56", "0.00", "both"),
        ("1010", "0.00", "1234.56", "both"),
    ]
    assert filing.status == "paid"


def test_payroll_remittance_calendar_shows_paid_after_confirmation() -> None:
    from numo9.payroll.posting import post
    from numo9.remittances.aggregation import refresh as refresh_remittance
    from numo9.taxpayments.obligations import refresh
    from tests.loan_posting_helpers import chequing
    from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
    from tests.remittance_helpers import profile

    with freeze_time("2027-01-12 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, "regular")
        post(approved_run(org, team), team["dana"])
        rem = refresh_remittance(org, PAY_DATE)
        assert rem is not None
        bank = chequing(org)
        [obl] = refresh(org, ["payroll"])
        omar = team["omar"]
        client = browser(omar)
        recorded = client.post(
            f"/api/v1/o/{org.public_id}/tax-payments/obligations/{obl.public_id}/record",
            {
                "paid_on": "2027-01-12",
                "confirmation_no": "4418-0153",
                "source_account": str(bank.public_id),
            },
            "application/json",
        )
        calendar = client.get(f"/api/v1/o/{org.public_id}/payroll/remittances/").json()
    assert recorded.status_code == 201, recorded.json()
    row = next(r for r in calendar["remittances"] if r["id"] == str(rem.public_id))
    assert row["status"] == "paid"
