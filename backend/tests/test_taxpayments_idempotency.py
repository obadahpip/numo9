"""G-09-T12 — idempotency: key = org:obligation:amount_cents:attempt_no; a double submit returns
the existing payment. Acceptance: the second click is refused / returns the same payment (unit +
concurrency: a race past the in-flight check meets the database and still yields one payment)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from numo9.accounts.models import User
from numo9.taxpayments import payments
from numo9.taxpayments.history import timeline
from numo9.taxpayments.models import TaxPayment, TaxPaymentError
from numo9.taxpayments.payments import idempotency_key, start_payment
from numo9.taxpayments.states import transition
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.taxpayment_helpers import obligation

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    return {
        "org": org,
        "obl": obligation(org),
        "sara": User.objects.create_user("sara@maple.ca", name="Sara Martin"),
    }


def count(org: Organisation) -> int:
    with org_context(org):
        return TaxPayment.objects.count()


def test_key_formula_and_first_event(ctx: dict[str, Any]) -> None:
    obl = ctx["obl"]
    started = start_payment(obl, user=ctx["sara"], provider_key="stub")
    pay = started.payment
    assert started.created
    assert pay.idempotency_key == f"{ctx['org'].public_id}:{obl.public_id}:123456:1"
    assert pay.idempotency_key == idempotency_key(obl, Decimal("1234.56"), 1)
    assert (pay.amount, pay.status, pay.initiated_by) == (
        Decimal("1234.56"),
        "initiated",
        ctx["sara"],
    )
    [event] = timeline(pay)
    assert (event.from_status, event.to_status, event.source, event.actor) == (
        "",
        "initiated",
        "person",
        ctx["sara"],
    )


def test_double_submit_returns_the_existing_payment(ctx: dict[str, Any]) -> None:
    first = start_payment(ctx["obl"], user=ctx["sara"])
    second = start_payment(ctx["obl"], user=ctx["sara"])
    third = start_payment(ctx["obl"], amount=Decimal("100.00"), user=ctx["sara"])
    assert (second.created, third.created) == (False, False)
    assert first.payment.pk == second.payment.pk == third.payment.pk
    assert count(ctx["org"]) == 1


def test_retry_after_failure_gets_a_new_attempt_and_key(ctx: dict[str, Any]) -> None:
    first = start_payment(ctx["obl"]).payment
    transition(first, "failed", failure_reason="Rejected by the sandbox")
    retry = start_payment(ctx["obl"])
    assert retry.created and retry.payment.attempt_no == 2
    assert retry.payment.idempotency_key.endswith(":123456:2")


def test_refusals(ctx: dict[str, Any]) -> None:
    with pytest.raises(TaxPaymentError) as over:
        start_payment(ctx["obl"], amount=Decimal("2000.00"))
    assert over.value.error_dict["amount"][0].code == "taxpayments.payment.amount"
    nothing = obligation(ctx["org"], natural_key="refund", amount_due=Decimal("-5.00"))
    with pytest.raises(TaxPaymentError) as owing:
        start_payment(nothing)
    assert owing.value.error_dict["amount"][0].code == "taxpayments.payment.nothing_owing"
    assert count(ctx["org"]) == 0


def test_race_past_the_check_still_yields_one_payment(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    first = start_payment(ctx["obl"], user=ctx["sara"]).payment
    # The second request read "no payment in flight" before the first committed: simulate it by
    # hiding the first from the check — the database index refuses the insert.
    calls = {"n": 0}
    real = payments.in_flight

    def blind(obligation: Any) -> Any:
        calls["n"] += 1
        return None if calls["n"] == 1 else real(obligation)

    monkeypatch.setattr(payments, "in_flight", blind)
    monkeypatch.setattr(
        payments, "idempotency_key", lambda o, a, n: f"race:{o.public_id}:{n}"
    )  # a different key: only the partial unique index can catch it
    second = start_payment(ctx["obl"], user=ctx["sara"])
    assert (second.created, second.payment.pk) == (False, first.pk)
    assert count(ctx["org"]) == 1
