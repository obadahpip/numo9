"""Seed v3 — a demo's receivables and payables are real invoices and bills (test run of
24 Dec 2026, items 1, 2 and 80).

Acceptance (data validation): in a new demo the ledger and the document lists agree — the
nightly integrity checks pass (AR = open invoice revisions, AR/AP = aging sub-ledger, inventory
GL = valuation, trial balance), the dates are recent (overdue, due soon and this month), and a
template older than a month is rebuilt so they stay recent.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from numo9.accounts.models import User
from numo9.demo.cloning import TEMPLATE_MAX_AGE_DAYS, create_demo, template_for
from numo9.demo.models import DemoTemplate
from numo9.demo.seeders import load_seed, relative_seed
from numo9.support.integrity import OK, SKIPPED, check_organisation, checked_organisations
from numo9.tenancy.context import org_context
from numo9.tenancy.models import OrganisationMember

pytestmark = [pytest.mark.django_db, pytest.mark.data_validation]

LEDGER_CHECKS = ["trial_balance", "ar_ap_subledger", "ar_open_revisions", "inventory_valuation"]


def test_a_new_demo_passes_the_integrity_checks_with_recent_documents() -> None:
    from numo9.banking.models import BankTransaction
    from numo9.ledger.models import JournalLine
    from numo9.purchases.models import Bill
    from numo9.sales.models import Invoice

    demo = create_demo()
    results = {r.check: r for r in check_organisation(demo, LEDGER_CHECKS)}
    assert {code: r.status for code, r in results.items() if r.status not in (OK, SKIPPED)} == {}
    today = timezone.localdate()
    with org_context(demo):
        invoices = list(Invoice.objects.order_by("date"))
        assert len(invoices) == 5 and Bill.objects.count() == 3
        overdue = [i for i in invoices if i.due_date and i.due_date < today]
        assert len(overdue) == 3  # three ages of overdue on the dashboard, backed by the list
        assert any(i.date >= today - dt.timedelta(days=10) for i in invoices)
        # Receivables in the ledger are exactly the invoices' totals.
        ar = JournalLine.objects.filter(account__code="1100")
        assert sum((line.debit - line.credit for line in ar), Decimal("0")) == sum(
            (i.total for i in invoices), Decimal("0")
        )
        # The sample bank transactions are recent too (dashboard: cash in and out).
        newest = BankTransaction.objects.order_by("-date").values_list("date", flat=True).first()
        assert newest is not None and (today - newest).days <= 7


def test_seed_dates_follow_the_day_the_seed_is_built() -> None:
    seed = load_seed()
    day = dt.date(2027, 6, 15)
    moved = relative_seed(seed, day)
    written = dt.date.fromisoformat(seed["as_of"])
    first = dt.date.fromisoformat(seed["banking"]["transactions"][0]["date"])
    assert dt.date.fromisoformat(moved["banking"]["transactions"][0]["date"]) == day - (
        written - first
    )
    assert seed["banking"]["transactions"][0]["date"] == first.isoformat()  # the cache is untouched


def test_a_template_older_than_a_month_is_rebuilt() -> None:
    template = template_for()
    assert template_for().pk == template.pk
    DemoTemplate.objects.filter(pk=template.pk).update(
        built_at=timezone.now() - dt.timedelta(days=TEMPLATE_MAX_AGE_DAYS + 1)
    )
    fresh = template_for()
    assert fresh.pk != template.pk and fresh.organisation_id != template.organisation_id
    assert DemoTemplate.objects.count() == 1


def test_integrity_runs_leave_out_demos_nobody_belongs_to() -> None:
    template = template_for()
    demo = create_demo()
    assert demo.pk not in set(checked_organisations().values_list("pk", flat=True))
    user = User.objects.create_user("visitor@demo.example", password=None)
    OrganisationMember.objects.create(organisation=demo, user=user, role="owner")
    checked = set(checked_organisations().values_list("pk", flat=True))
    assert demo.pk in checked and template.organisation_id not in checked
