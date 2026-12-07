"""G-09-T10 — the state machine service (allowed transitions, guards). Acceptance: the
parameterised transition matrix passes."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import PaymentStatus, TaxPaymentError
from numo9.taxpayments.states import TRANSITIONS, can_move, transition
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import obligation, payment

pytestmark = pytest.mark.django_db

ALL = [s.value for s in PaymentStatus]
ALLOWED = {
    ("awaiting_approval", "initiated"),
    ("awaiting_approval", "cancelled"),
    ("scheduled", "initiated"),
    ("scheduled", "cancelled"),
    ("scheduled", "needs_review"),
    ("initiated", "submitted"),
    ("initiated", "confirmed"),
    ("initiated", "failed"),
    ("initiated", "cancelled"),
    ("initiated", "needs_review"),
    ("submitted", "confirmed"),
    ("submitted", "failed"),
    ("submitted", "cancelled"),
    ("submitted", "needs_review"),
    ("needs_review", "initiated"),
    ("needs_review", "submitted"),
    ("needs_review", "confirmed"),
    ("needs_review", "failed"),
    ("needs_review", "cancelled"),
}


def test_table_is_the_documented_one() -> None:
    assert {(a, b) for a, targets in TRANSITIONS.items() for b in targets} == ALLOWED
    assert set(TRANSITIONS) == set(ALL)


@pytest.mark.parametrize("start", ALL)
@pytest.mark.parametrize("to", ALL)
def test_transition_matrix(start: str, to: str) -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    extra: dict[str, Any] = {}
    if start == "confirmed":
        extra["confirmation_no"] = "4418015300"
    pay = payment(obligation(org), status=start, **extra)
    fields: dict[str, Any] = {"confirmation_no": "4418015300"} if to == "confirmed" else {}
    if start == to:
        assert transition(pay, to, **fields).status == start  # replay: no-op, no event
        assert timeline(pay) == []
    elif (start, to) in ALLOWED:
        moved = transition(pay, to, source="provider", **fields)
        assert moved.status == to and can_move(start, to)
        [event] = timeline(pay)
        assert (event.from_status, event.to_status, event.source) == (start, to, "provider")
    else:
        with pytest.raises(TaxPaymentError) as error:
            transition(pay, to, **fields)
        assert error.value.error_dict["status"][0].code == "taxpayments.payment.transition"
        assert timeline(pay) == []


def test_guards_and_stamps() -> None:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    pay = payment(obligation(org))
    with pytest.raises(TaxPaymentError) as error:
        transition(pay, "confirmed")
    assert error.value.error_dict["confirmation_no"][0].code == "taxpayments.payment.confirmation"
    submitted = transition(pay, "submitted", provider_ref="STUB-1")
    assert submitted.submitted_at is not None and submitted.provider_ref == "STUB-1"
    done = transition(submitted, "confirmed", confirmation_no="4418015300")
    assert done.confirmed_at is not None and done.is_final
    other = payment(obligation(org, natural_key="k2"))
    failed = transition(other, "failed")
    assert failed.failure_reason == "The payment didn't go through."
    assert [e.data for e in timeline(pay)] == [
        {"provider_ref": "STUB-1"},
        {"confirmation_no": "4418015300"},
    ]
