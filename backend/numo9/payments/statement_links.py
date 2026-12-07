"""Statement pay links (D-08-T07): one link per contact and currency that pays the contact's
open invoices **oldest due first** — the "Pay now" of the statement email (B-02).

- ``open_items(contact, currency)`` — the open invoices (approved / sent / partially paid) with a
  balance, **oldest due first** (due date, invoice date, posting order — D-05's auto-allocate
  order, ``sales.allocations.open_invoices``) and their current-revision balance
  (``sales.current.open_balance``, as P-02);
- ``oldest_first(items, amount)`` — the allocation plan: each invoice takes what it owes until the
  amount runs out;
- ``issue_statement_link`` / ``statement_url`` / ``find_statement_link`` — the link (token derived
  like a chain link's, ``chain.derived_token``; only its hash stored), at most one active per
  contact and currency;
- ``statement_pay_url(contact, document)`` — the ``contacts.statements.STATEMENT_PAY_URLS``
  provider: the URL when online payments are active, the statement's currency is the account's
  settlement currency, the contact's pay-link setting is on (T06) and something is owed;
- ``resolve_statement(token)`` → ``StatementState`` for the public page;
- ``prepare_statement_intent`` — one PaymentIntent (the P-02-T05 path: direct charge, idempotency
  key ``<org>:stmt:<link>:<snapshot hash>``) for the whole balance or a part of it; the snapshot
  of (invoice, revision, balance) is kept on the payment and re-checked right before the payer
  confirms (``check_statement``, as P-02-T06);
- on success ``invoice_payments.record_success`` posts ONE D-05 payment allocated by
  ``oldest_first`` over the invoices open **then** (a part payment pays the oldest first; anything
  left over is the customer's credit).

The ``OnlinePayment`` of a statement keeps the oldest open invoice as its ``invoice`` (receipts,
PAD notices and the invoice page list it there) and ``statement_link`` / ``statement_items``.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils.translation import gettext_lazy as _

from numo9.i18n.errors import CatalogueError
from numo9.tenancy.context import org_context

from .chain import _derive, derived_token
from .models import OnlinePayment, OnlinePaymentStatus, StatementPayLink
from .paylinks import hash_token

SALT = "numo9.payments.statement-link"
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
Item = tuple[Any, Decimal]


@dataclass
class StatementState:
    state: str  # not_found | revoked | paid | payable
    link: StatementPayLink | None = None
    contact: Any = None
    items: list[Item] = field(default_factory=list)
    currency: str = "CAD"

    @property
    def payable(self) -> bool:
        return self.state == "payable"

    @property
    def balance(self) -> Decimal:
        return sum((balance for _invoice, balance in self.items), ZERO)


def open_items(contact: Any, currency: str) -> list[Item]:
    from numo9.sales.allocations import open_invoices
    from numo9.sales.current import open_balance

    items = []
    for invoice in open_invoices(contact):
        if invoice.currency != currency or not invoice.current_revision_id:
            continue
        balance = open_balance(invoice)
        if balance > ZERO:
            items.append((invoice, balance))
    return items


def oldest_first(items: list[Item], amount: Decimal) -> list[Item]:
    left, plan = Decimal(amount).quantize(CENT), []
    for invoice, balance in items:
        if left <= ZERO:
            break
        take = min(left, balance)
        plan.append((invoice, take))
        left -= take
    return plan


def statement_token(link: StatementPayLink) -> str | None:
    return derived_token(link, SALT)


def statement_url(link: StatementPayLink) -> str:
    token = statement_token(link)
    return f"{settings.FRONTEND_URL}/pay/statement/{token}" if token else ""


def find_statement_link(token: str) -> StatementPayLink | None:
    if not token or len(token) < 20 or len(token) > 100:
        return None
    found: StatementPayLink | None = (
        StatementPayLink._base_manager.select_related("organisation", "contact")
        .filter(token_hash=hash_token(token), deleted_at__isnull=True)
        .first()
    )
    return found


def _active(contact: Any, currency: str) -> StatementPayLink | None:
    found: StatementPayLink | None = StatementPayLink.objects.filter(
        contact=contact, currency=currency, revoked_at__isnull=True, deleted_at__isnull=True
    ).first()
    return found


def issue_statement_link(contact: Any, currency: str) -> StatementPayLink:
    with org_context(contact.organisation):
        existing = _active(contact, currency)
        if existing is not None:
            return existing
        public_id = uuid.uuid4()
        token = _derive(public_id, salt=SALT)
        link = StatementPayLink(
            organisation=contact.organisation,
            public_id=public_id,
            contact=contact,
            currency=currency,
            token_hash=hash_token(token),
            token_hint=token[-4:],
        )
        try:
            with transaction.atomic():
                link.save()
        except IntegrityError:
            raced = _active(contact, currency)
            if raced is None:
                raise
            return raced
        return link


def statement_pay_url(contact: Any, document: Any) -> str:
    """``STATEMENT_PAY_URLS`` provider (module docstring)."""
    from .intents import payable_gateway
    from .preferences import pay_link_setting

    organisation = contact.organisation
    gateway = payable_gateway(organisation)
    currency = str(getattr(document, "currency", "") or "CAD")
    if gateway is None or currency != gateway.default_currency:
        return ""
    if not pay_link_setting(organisation, contact=contact)["effective"]:
        return ""
    with org_context(organisation):
        if not open_items(contact, currency):
            return ""
        return statement_url(issue_statement_link(contact, currency))


def state_of(link: StatementPayLink) -> StatementState:
    with org_context(link.organisation):
        if link.is_revoked:
            return StatementState("revoked", link, link.contact, currency=link.currency)
        items = open_items(link.contact, link.currency)
        state = "payable" if items else "paid"
        return StatementState(state, link, link.contact, items, link.currency)


def resolve_statement(token: str) -> StatementState:
    link = find_statement_link(token)
    return StatementState("not_found") if link is None else state_of(link)


def _snapshot(items: list[Item]) -> list[dict[str, str]]:
    return [
        {
            "invoice": str(invoice.public_id),
            "revision": str(invoice.current_revision.public_id),
            "balance": f"{balance:.2f}",
        }
        for invoice, balance in items
    ]


def _digest(snapshot: list[dict[str, str]], amount: Decimal) -> str:
    text = ";".join(f"{i['revision']}={i['balance']}" for i in snapshot) + f"|{amount:.2f}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _locked_items(contact: Any, currency: str) -> list[Item]:
    from numo9.sales.models import Invoice

    ids = [invoice.pk for invoice, _balance in open_items(contact, currency)]
    list(Invoice.objects.select_for_update(of=("self",)).filter(pk__in=ids).order_by("pk"))
    return open_items(contact, currency)


def prepare_statement_intent(
    state: StatementState, amount: Decimal | None = None
) -> tuple[OnlinePayment, str]:
    from .config import application_fee
    from .gateway import gateway_for
    from .intents import AMOUNT_INVALID, NOT_PAYABLE, UNAVAILABLE, methods_for, payable_gateway

    if not state.payable or state.link is None:
        raise CatalogueError(NOT_PAYABLE, reason=state.state)
    link = state.link
    organisation = link.organisation
    gateway = payable_gateway(organisation)
    if gateway is None:
        raise CatalogueError(UNAVAILABLE)
    stripe = gateway_for(gateway)
    with org_context(organisation), transaction.atomic():
        items = _locked_items(link.contact, link.currency)
        total = sum((balance for _invoice, balance in items), ZERO)
        if total <= ZERO:
            raise CatalogueError(NOT_PAYABLE, reason="paid")
        wanted = total if amount is None else Decimal(amount).quantize(CENT)
        if wanted <= ZERO or wanted > total:
            raise CatalogueError(AMOUNT_INVALID, balance=f"{total:.2f}")
        methods = methods_for(gateway, link.currency)
        if not methods:
            raise CatalogueError(UNAVAILABLE)
        snapshot = _snapshot(items)
        base = f"{organisation.public_id}:stmt:{link.public_id}:{_digest(snapshot, wanted)}"
        key, attempt = base, 1
        existing = OnlinePayment.objects.filter(idempotency_key=key).first()
        while existing is not None and existing.status == OnlinePaymentStatus.CANCELED:
            attempt += 1
            key = f"{base}:{attempt}"
            existing = OnlinePayment.objects.filter(idempotency_key=key).first()
        if existing is not None:
            intent = stripe.retrieve_payment_intent(
                gateway.stripe_account_id, existing.payment_intent_id
            )
            return existing, str(intent.get("client_secret") or "")
        oldest = items[0][0]
        numbers = ", ".join(
            str(invoice.current_revision.number_display or invoice.number) for invoice, _b in items
        )
        cents = int((wanted * 100).to_integral_value())
        intent = stripe.create_payment_intent(
            gateway.stripe_account_id,
            amount=cents,
            currency=link.currency,
            methods=methods,
            metadata={
                "numo9_org": str(organisation.public_id),
                "numo9_statement": str(link.public_id),
                "numo9_invoices": numbers[:450],
                "numo9_key": key,
            },
            idempotency_key=f"numo9-pay-{key}",
            description=str(_("Statement — %(numbers)s") % {"numbers": numbers})[:200],
            application_fee=application_fee(cents),
        )
        payment = OnlinePayment.objects.create(
            organisation=organisation,
            gateway=gateway,
            invoice=oldest,
            revision=oldest.current_revision,
            statement_link=link,
            statement_items=snapshot,
            payment_intent_id=str(intent["id"]),
            idempotency_key=key,
            amount=wanted,
            currency=link.currency,
            balance_snapshot=total,
        )
        return payment, str(intent.get("client_secret") or "")


def check_statement(payment: OnlinePayment) -> OnlinePayment:
    """The open invoices, their revisions and balances unchanged since the intent, else cancel
    (no charge) and raise ``RevisionChanged`` (as P-02-T06)."""
    from .gateway import gateway_for
    from .intents import RevisionChanged

    with org_context(payment.organisation), transaction.atomic():
        row: OnlinePayment = OnlinePayment.objects.select_for_update().get(pk=payment.pk)
        link = row.statement_link
        if link is None:  # pragma: no cover - called for statement payments only
            raise ValueError("not a statement payment")
        items = _locked_items(link.contact, link.currency)
        if _snapshot(items) == row.statement_items:
            return row
        if row.status == OnlinePaymentStatus.REQUIRES_PAYMENT:
            gateway_for(row.gateway).cancel_payment_intent(
                row.gateway.stripe_account_id, row.payment_intent_id
            )
            row.status = OnlinePaymentStatus.CANCELED
            row.save(update_fields=["status", "updated_at"])
    raise RevisionChanged()


def statement_plan(payment: OnlinePayment) -> list[Item]:
    """The allocation of a succeeded statement payment: oldest due first over what is open now."""
    link = payment.statement_link
    if link is None:  # pragma: no cover - called for statement payments only
        raise ValueError("not a statement payment")
    return oldest_first(open_items(link.contact, link.currency), payment.amount)


def register() -> None:
    from numo9.contacts.statements import STATEMENT_PAY_URLS

    if statement_pay_url not in STATEMENT_PAY_URLS:
        STATEMENT_PAY_URLS.append(statement_pay_url)
