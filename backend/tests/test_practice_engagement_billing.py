"""O-02-T10 — billing: a completed engagement becomes one draft invoice in the practice's billing
organisation with the snapshot lines; status billed; the link kept.

Acceptance: invoice totals = the snapshot; a second bill is refused.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from numo9.ledger.template import load_template
from numo9.practice import catalogue
from numo9.practice.billing import bill
from numo9.practice.engagements import LineInput, create_engagement, total
from numo9.practice.models import Engagement, EngagementStatus
from numo9.practice.states import InvalidTransition, transition
from numo9.sales.models import Invoice, InvoiceLine
from numo9.tenancy.context import org_context
from tests.practice_helpers import EngagementWorld

pytestmark = pytest.mark.django_db
S = EngagementStatus


@pytest.fixture
def w(monkeypatch: pytest.MonkeyPatch) -> EngagementWorld:
    monkeypatch.setattr(catalogue, "today", lambda: dt.date(2026, 12, 6))
    world = EngagementWorld()
    load_template(world.books, "ON")
    return world


def _completed(w: EngagementWorld) -> Engagement:
    engagement = create_engagement(
        w.firm,
        w.maple,
        user=w.sam,
        lines=[
            LineInput(w.year_end, unit_price="1500", override_reason="First-year rate"),
            LineInput(w.bookkeeping, quantity="3"),
        ],
    )
    transition(engagement, S.ENGAGED, user=w.sam, reason="Paper letter")
    for status in (S.IN_PROGRESS, S.IN_REVIEW, S.COMPLETED):
        transition(engagement, status, user=w.sam)
    return engagement


def test_bill_once_with_the_snapshot(w: EngagementWorld) -> None:
    engagement = _completed(w)
    invoice = bill(engagement, user=w.admin_user)
    engagement.refresh_from_db()
    assert engagement.status == S.BILLED and engagement.invoice_id == invoice.public_id
    assert engagement.billed_at is not None
    with org_context(w.books):
        stored = Invoice.objects.get(pk=invoice.pk)
        lines = list(InvoiceLine.objects.filter(document=stored).order_by("position"))
    assert stored.contact.display_name == "Maple & Pine Supply Co."
    assert stored.subtotal == total(engagement) == Decimal("2550.00")
    assert stored.tax_total == Decimal("331.50")  # HST ON 13 %
    assert [(x.description, x.quantity, x.unit_price) for x in lines] == [
        ("T2 year-end package", Decimal("1.00"), Decimal("1500.00")),
        ("Monthly bookkeeping", Decimal("3.00"), Decimal("350.00")),
    ]
    assert stored.reference.startswith("ENG-0001")
    with pytest.raises(ValidationError) as again:
        bill(engagement, user=w.admin_user)
    assert again.value.code == "practice.engagement.already_billed"


def test_only_completed_engagements_are_billed(w: EngagementWorld) -> None:
    engagement = create_engagement(w.firm, w.maple, user=w.sam, lines=[LineInput(w.year_end)])
    with pytest.raises(InvalidTransition):
        bill(engagement, user=w.admin_user)
    with org_context(w.books):
        assert not Invoice.objects.exists()


def test_no_billing_organisation(w: EngagementWorld) -> None:
    from numo9.practice.settings import set_billing_organisation

    engagement = _completed(w)
    set_billing_organisation(w.firm, None)
    with pytest.raises(ValidationError) as refused:
        bill(engagement, user=w.admin_user)
    assert refused.value.code == "practice.engagement.no_billing_org"
