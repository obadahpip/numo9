"""G-09-T25 — downstream sync: N-07 remittance marked paid; O-04 deadline status paid (seam);
G-03 / G-04 period shows paid; ``tax_payment.confirmed`` events for W-01. Acceptance: the
remittance calendar shows "paid" after confirmation."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from freezegun import freeze_time

from numo9.jobs.models import OutboxEvent
from numo9.payroll.posting import post
from numo9.remittances.aggregation import refresh as refresh_remittance
from numo9.remittances.events import EVENT_TYPE as REMITTANCE_EVENT
from numo9.remittances.events import natural_key as remittance_key
from numo9.tax.models import FilingPeriod
from numo9.taxpayments import downstream
from numo9.taxpayments.assisted import record_payment
from numo9.taxpayments.obligations import refresh
from numo9.taxpayments.payments import start_payment
from numo9.taxpayments.status_updates import confirm
from numo9.tenancy.context import org_context
from tests.loan_posting_helpers import chequing
from tests.payroll_run_helpers import PAY_DATE, approved_run, chart_org, payroll_team
from tests.remittance_helpers import profile
from tests.taxpayment_flow_helpers import ready
from tests.taxpayment_helpers import D

pytestmark = pytest.mark.django_db


@pytest.fixture
def paid_hook() -> Any:
    seen: list[tuple[Any, dict[str, Any]]] = []

    def hook(obligation: Any, body: dict[str, Any]) -> None:
        seen.append((obligation, body))

    downstream.PAID_HOOKS.append(hook)
    yield seen
    downstream.PAID_HOOKS.remove(hook)


def test_payroll_remittance_calendar_shows_paid(paid_hook: list[Any]) -> None:
    with freeze_time("2027-01-12 17:00:00", tick=True):
        org = chart_org()
        team = payroll_team(org)
        profile(org, "regular")
        post(approved_run(org, team), team["dana"])
        rem = refresh_remittance(org, PAY_DATE)
        assert rem is not None
        bank = chequing(org)
        [obl] = refresh(org, ["payroll"])
        pay = confirm(start_payment(obl, source_account=bank).payment, "4418-0153")
        confirm(pay, "4418-0153")  # a replayed confirmation
    with org_context(org):
        rem.refresh_from_db()
        calendar = list(
            OutboxEvent.objects.filter(event_type=REMITTANCE_EVENT, aggregate_id=str(rem.public_id))
            .order_by("occurred_at", "pk")
            .values_list("payload", flat=True)
        )
        events = list(OutboxEvent.objects.filter(event_type=downstream.EVENT_TYPE))
    assert rem.status == "paid" and downstream.remittance_paid(pay)
    assert calendar[-1]["calendar_status"] == "paid"
    [event] = events  # once, despite the replay
    assert event.aggregate_type == "taxpayments.tax_payment"
    assert event.payload["kind"] == "payroll_remittance"
    assert event.payload["amount"] == "1541.90"
    assert event.payload["obligation_status"] == "paid"
    # O-04 seam: the deadline key equals N-07's own key for the remittance's deadline
    [(hooked, body)] = paid_hook
    assert hooked.pk == obl.pk
    assert body["deadline"] == {
        "natural_key": remittance_key(rem),
        "type": "payroll_remittance",
        "status": "paid",
    }


def test_gst_period_marked_paid_only_when_fully_paid(paid_hook: list[Any]) -> None:
    with freeze_time("2026-10-25 15:00:00", tick=True):
        ctx = ready()
        org, obl = ctx["org"], ctx["obl"]
        part = record_payment(
            obl,
            ctx["owner"],
            paid_on=D(2026, 10, 24),
            confirmation_no="CRA-1",
            source_account=ctx["bank"],
            amount=Decimal("1000.00"),
        )
        with org_context(org):
            period = FilingPeriod.objects.get(public_id=obl.source_ref)
            assert period.status != "paid"  # a part payment: not paid yet
            obl.refresh_from_db()
        assert not paid_hook
        rest = record_payment(
            obl,
            ctx["owner"],
            paid_on=D(2026, 10, 25),
            confirmation_no="CRA-2",
            source_account=ctx["bank"],
        )
    with org_context(org):
        period.refresh_from_db()
        events = {
            e.payload["payment"]: e.payload
            for e in OutboxEvent.objects.filter(event_type=downstream.EVENT_TYPE)
        }
    assert period.status == "paid"
    assert set(events) == {str(part.public_id), str(rest.public_id)}
    first, last = events[str(part.public_id)], events[str(rest.public_id)]
    assert (first["obligation_status"], first["deadline"]["status"]) == (
        "partly_paid",
        "partly_paid",
    )
    assert (last["obligation_status"], last["amount"], last["confirmation_no"]) == (
        "paid",
        "234.56",
        "CRA-2",
    )
    assert last["deadline"]["type"] == "gst_hst_payment"
    assert last["deadline"]["natural_key"] == (
        f"{org.public_id}:gst_hst_payment:{ctx['rt'].public_id}:2026-07-01"
    )
    assert last["journal_number"] is not None and last["route"] == "assisted"
    assert len(paid_hook) == 1
