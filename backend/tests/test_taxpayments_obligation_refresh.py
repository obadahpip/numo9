"""G-09-T07 — obligation refresh on events (return marked filed, late adjustment, pay run posted,
G-08 confirmed) + nightly; a refresh never alters paid amounts. Acceptance: a late adjustment
updates the balance, the amount paid unchanged."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.conf import settings
from freezegun import freeze_time

from numo9.payroll.posting import post
from numo9.taxpayments.models import TaxObligation
from numo9.taxpayments.refresh import JOB, refresh_all
from numo9.taxpayments.tasks import refresh_obligations_job
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile
from tests.taxpayment_helpers import D, confirmed_computation, period, registration, tax_return

pytestmark = pytest.mark.django_db


def rows(org: Organisation, kind: str | None = None) -> list[TaxObligation]:
    with org_context(org):
        found = TaxObligation.objects.order_by("due_date")
        return list(found.filter(kind=kind) if kind else found)


def _journal(org: Organisation) -> Any:
    """A posted journal the late adjustments point at (G-03-T08 records one per document)."""
    from numo9.ledger.models import Account
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    with org_context(org):
        cash, revenue = Account.objects.get(code="1010"), Account.objects.get(code="4000")
    spec = JournalSpec(
        date=D(2026, 9, 20),
        lines=(
            LineSpec(account=cash, debit=Decimal("80.00")),
            LineSpec(account=revenue, credit=Decimal("80.00")),
        ),
    )
    return post_journal(spec, organisation=org, user=None)


def test_return_events_and_late_adjustment_keep_paid_unchanged() -> None:
    from numo9.tax.models import LateAdjustment, TaxReturn

    org = chart_org()
    rt = registration(org)
    q3 = period(rt, D(2026, 8, 15))
    draft = tax_return(q3, {"113C": "1234.56"})
    [row] = rows(org)  # built by the return's save — no explicit refresh
    assert (row.amount_due, row.return_filed) == (Decimal("1234.56"), False)
    with org_context(org):  # a tax payment of 500.00 was confirmed (G-09-T17 sets this)
        TaxObligation.objects.filter(pk=row.pk).update(amount_paid=Decimal("500.00"))
        TaxReturn.objects.filter(pk=draft.pk).update(
            status="filed", filed_on=D(2026, 10, 20), confirmation_no="GH-1"
        )
        draft.refresh_from_db()
        draft.save()  # marked filed
    [row] = rows(org)
    assert (row.return_filed, row.amount_paid, row.balance) == (
        True,
        Decimal("500.00"),
        Decimal("734.56"),
    )
    # a late adjustment changes what the next return carries (G-03-T08): the draft of Q4 now
    # holds it and the adjustment itself is recorded
    q4 = period(rt, D(2026, 11, 15))
    q4_return = tax_return(q4, {"113C": "300.00"})
    with org_context(org):
        TaxReturn.objects.filter(pk=q4_return.pk).update(lines={"113C": "380.00"})
        journal = _journal(org)
        LateAdjustment.objects.create(
            organisation=org,
            registration=rt,
            journal=journal,
            document_date=D(2026, 9, 20),
            filed_period=q3,
            target_period=q4,
            line="104",
            amount=Decimal("80.00"),
        )
        TaxObligation.objects.filter(natural_key=f"gst_hst:{q4.public_id}").update(
            amount_paid=Decimal("100.00")
        )
        LateAdjustment.objects.create(  # a second one triggers the rebuild again
            organisation=org,
            registration=rt,
            journal=_journal(org),
            document_date=D(2026, 9, 21),
            filed_period=q3,
            target_period=q4,
            line="104",
            amount=Decimal("0.01"),
        )
    q4_row = [r for r in rows(org) if r.period_start == D(2026, 10, 1)][0]
    assert (q4_row.amount_due, q4_row.amount_paid, q4_row.balance) == (
        Decimal("380.00"),
        Decimal("100.00"),
        Decimal("280.00"),
    )


def test_pay_run_posted_and_g08_confirmed_build_obligations() -> None:
    from numo9.remittances.aggregation import refresh_for_run

    with freeze_time("2027-01-12 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, "regular")
        run = post(approved_run(org, team), team["dana"]).run
        refresh_for_run(run)  # what N-07 runs when the posting commits (on_run_saved)
    [payroll] = rows(org, "payroll_remittance")
    assert payroll.amount_due == Decimal("1541.90")
    confirmed_computation(org)
    assert len(rows(org, "corp_instalment")) == 4
    assert len(rows(org, "corp_balance")) == 1


def test_nightly_rebuild_and_beat_entry() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    rt = registration(org)
    tax_return(period(rt, D(2026, 8, 15)), {"113C": "1234.56"})
    with org_context(org):
        TaxObligation.objects.all().delete()  # lost: the nightly job rebuilds it
    counts = refresh_all()
    assert counts["organisations"] >= 1 and counts["errors"] == 0
    assert [r.amount_due for r in rows(org)] == [Decimal("1234.56")]
    entry = settings.CELERY_BEAT_SCHEDULE[JOB]
    assert entry["task"] == JOB == refresh_obligations_job.name
