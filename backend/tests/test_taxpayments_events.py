"""G-09-T09 — TaxPaymentEvent, the append-only status history. Acceptance: every transition is
recorded (the history equals the transitions — the state machine of G-09-T10 writes through
log_event; here the history itself: recorded in order, never edited or deleted)."""

from __future__ import annotations

import pytest
from django.db import DatabaseError, transaction

from numo9.accounts.models import User
from numo9.taxpayments.history import log_event, timeline
from numo9.taxpayments.models import TaxPaymentEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.item_helpers import rls_flags
from tests.taxpayment_helpers import obligation, payment

pytestmark = pytest.mark.django_db


def test_history_in_order_with_source_actor_and_data() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sara = User.objects.create_user("sara@maple.ca", name="Sara Martin")
    pay = payment(obligation(org))
    log_event(pay, "", "initiated", source="person", actor=sara, note="Pay from Numo9")
    log_event(pay, "initiated", "submitted", source="provider", data={"ref": "STUB-1"})
    log_event(pay, "submitted", "confirmed", source="poller", data={"confirmation": "4418"})
    events = timeline(pay)
    assert [(e.from_status, e.to_status, e.source) for e in events] == [
        ("", "initiated", "person"),
        ("initiated", "submitted", "provider"),
        ("submitted", "confirmed", "poller"),
    ]
    assert (events[0].actor, events[0].note) == (sara, "Pay from Numo9")
    assert events[1].data == {"ref": "STUB-1"} and events[1].actor is None
    assert rls_flags("taxpayments_taxpaymentevent") == (True, True)


def test_append_only_update_and_delete_refused_by_the_database() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    pay = payment(obligation(org))
    event = log_event(pay, "", "initiated")
    with org_context(org):
        with pytest.raises(DatabaseError), transaction.atomic():
            TaxPaymentEvent.objects.filter(pk=event.pk).update(to_status="confirmed")
        with pytest.raises(DatabaseError), transaction.atomic():
            TaxPaymentEvent.objects.filter(pk=event.pk).delete()
        assert TaxPaymentEvent.objects.get(pk=event.pk).to_status == "initiated"
