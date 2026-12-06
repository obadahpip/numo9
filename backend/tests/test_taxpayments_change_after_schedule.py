"""G-09-T21 — change after scheduling: the obligation's amount changes → the scheduled payment
goes to needs_review and people are notified. Acceptance: the flag is set and the payment is not
initiated on its date."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from freezegun import freeze_time

from numo9.notifications.models import Notification
from numo9.tax.models import TaxReturn
from numo9.taxpayments.history import timeline
from numo9.taxpayments.scheduling import run_due, schedule_payment
from numo9.tenancy.context import org_context
from tests.taxpayment_flow_helpers import ready

pytestmark = pytest.mark.django_db


def test_amount_change_flags_the_scheduled_payment_and_it_is_not_sent() -> None:
    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready()
        org, obl = ctx["org"], ctx["obl"]
        pay = schedule_payment(obl, ctx["owner"], dt.date(2026, 10, 30)).payment
        with org_context(org):  # a late adjustment re-states the return: 1,234.56 → 1,314.56
            current = TaxReturn.objects.get(period__start=obl.period_start)
            current.lines = {**current.lines, "113C": "1314.56"}
            current.save()  # the T07 hook rebuilds the obligation
            pay.refresh_from_db()
            obl.refresh_from_db()
        assert (obl.amount_due, pay.status) == (Decimal("1314.56"), "needs_review")
        event = timeline(pay)[-1]
        assert (event.from_status, event.to_status, event.data) == (
            "scheduled",
            "needs_review",
            {"old_amount": "1234.56", "new_amount": "1314.56"},
        )
        with org_context(org):
            assert Notification.objects.filter(title_key="notifications.tax.review").exists()
    with freeze_time("2026-10-30 14:00:00"):
        assert run_due()["initiated"] == 0
    with org_context(org):
        pay.refresh_from_db()
    assert pay.status == "needs_review"


def test_unchanged_rebuild_leaves_it_scheduled() -> None:
    from numo9.taxpayments.obligations import refresh

    with freeze_time("2026-10-20 15:00:00"):
        ctx = ready()
        pay = schedule_payment(ctx["obl"], ctx["owner"], dt.date(2026, 10, 30)).payment
        refresh(ctx["org"])
        with org_context(ctx["org"]):
            pay.refresh_from_db()
    assert pay.status == "scheduled"
