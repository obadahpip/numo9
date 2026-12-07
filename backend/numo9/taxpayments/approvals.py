"""Approval of tax payments (G-09-T13, A-03).

``request_payment(obligation, user, **options)`` — starts the payment (``payments.start_payment``)
**initiated** when the amount is within the person's approval limit for *tax payments*
(``rbac.approvals.can_approve(user, "tax_payment", amount)``), otherwise **awaiting approval**:
no money moves until someone approves it. The person needs ``tax.payments.initiate``.

A payment at or above ``NUMO9_TAXPAY_STEP_UP_THRESHOLD`` also needs a fresh TOTP code
(``totp_code``; ``403 step_up_required`` otherwise — ``numo9.taxpayments.stepup``, G-09-T14).

``approve(payment, approver)`` — awaiting approval → initiated, with ``approved_by`` /
``approved_at`` and the event (by the approver). Refused:

- by the person who started it — **self-approval is impossible** (A-03-T08
  ``assert_not_creator`` on ``initiated_by``: ``403 approval.self_approval``);
- without ``tax.payments.approve`` (``taxpayments.approval.permission``);
- above the approver's own limit (A-03-T07 ``assert_can_approve`` — ``403
  approval.limit_exceeded`` naming the next eligible approvers, the initiator never suggested);
- when the payment isn't awaiting approval (the state machine, G-09-T10).

The provider route (G-09-T15) sends an approved (initiated) payment.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.rbac.approvals import assert_can_approve, can_approve
from numo9.rbac.duties import assert_not_creator
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context

from .models import EventSource, PaymentStatus, TaxObligation, TaxPayment, TaxPaymentError
from .payments import Started, start_payment
from .permissions import PAYMENTS_APPROVE, PAYMENTS_INITIATE
from .states import transition
from .stepup import require_step_up

DOC_TYPE = "tax_payment"


def _require(user: Any, organisation: Any, key: str, code: str, message: str) -> None:
    if not (getattr(user, "is_authenticated", False) and has_perm(user, organisation, key)):
        raise TaxPaymentError.on("user", message, code)


def request_payment(
    obligation: TaxObligation, user: Any, *, totp_code: str | None = None, **options: Any
) -> Started:
    """Start a payment, waiting for approval above the person's limit (module docstring); a
    payment at or above the step-up threshold needs a fresh TOTP code (G-09-T14)."""
    _require(
        user,
        obligation.organisation,
        PAYMENTS_INITIATE.key,
        "taxpayments.payment.permission",
        _("You can't pay taxes in this organisation."),
    )
    amount = options.get("amount")
    value = obligation.balance if amount is None else amount
    require_step_up(user, value, totp_code)
    within = can_approve(user, DOC_TYPE, value, organisation=obligation.organisation)
    status = PaymentStatus.INITIATED if within else PaymentStatus.AWAITING_APPROVAL
    started = start_payment(obligation, user=user, status=status, **options)
    if started.created and started.payment.status == PaymentStatus.AWAITING_APPROVAL:
        from .notices import needs_approval

        needs_approval(started.payment)  # G-09-T33: the approvers are told
    return started


def approve(payment: TaxPayment, approver: Any) -> TaxPayment:
    """Awaiting approval → initiated (module docstring)."""
    organisation = payment.organisation
    with org_context(organisation), transaction.atomic():
        current: TaxPayment = TaxPayment.objects.select_for_update().get(pk=payment.pk)
        assert_not_creator(
            approver, current, fields=("initiated_by",), record=str(_("tax payment"))
        )
        _require(
            approver,
            organisation,
            PAYMENTS_APPROVE.key,
            "taxpayments.approval.permission",
            _("You can't approve tax payments in this organisation."),
        )
        exclude = [current.initiated_by] if current.initiated_by_id else []
        assert_can_approve(
            approver, DOC_TYPE, current.amount, organisation=organisation, exclude=exclude
        )
        return transition(
            current,
            PaymentStatus.INITIATED,
            source=EventSource.PERSON,
            actor=approver,
            note=str(_("Approved")),
            data={"approved_by": str(approver.public_id)},
            approved_by=approver,
            approved_at=timezone.now(),
        )
