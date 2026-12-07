"""Webhook event catalogue and the publish API of the public API (W-01-T21, ADR-0019 § Webhooks).

A business service tells the outside world about a change by publishing an event **inside the
transaction of the change**:

    from numo9.public_api.events import publish

    publish(invoice.organisation, "invoice.posted",
            key=f"invoice.posted:{invoice.public_id}",
            aggregate=("sales.invoice", str(invoice.public_id)),
            payload={...})

``publish`` checks the type against the catalogue below (an unknown type is a programming error),
refuses to run outside a transaction (``OutsideTransaction``: an event must exist **iff** its
change commits — the transactional outbox, ``numo9.jobs.outbox``), and stores one
``OutboxEvent`` per ``key`` (publishing the same key again returns the stored event). The relay
(W-01-T23) fans each committed event out to the organisation's webhook endpoints subscribed to its
type and signs every delivery.

The catalogue is the public contract (additive within v1): the developer portal, the OpenAPI
``webhooks`` section (T30) and the endpoint form's event picker (T28) are generated from it.
Payloads carry ids, numbers, amounts and statuses — **never** a SIN, a bank account number or a
personal address.

Producers:

=========================  ===========================================  =====================
type                       published by                                 on this branch
=========================  ===========================================  =====================
``invoice.posted``         ``numo9.sales.posting.approve``              yes (``invoice_posted``)
``invoice.revised``        ``numo9.sales.revise.emit_revised`` (D-03b)  yes
``invoice.voided``         ``numo9.sales.posting.void``                 yes (``invoice_voided``)
``payment.received``       ``numo9.sales.receipts.receive_payment``     yes (``payment_received``);
                           and P-02 online payments                     P-02 calls ``publish``
``payment.refunded``       ``numo9.sales.receipts.refund_credit``;      yes (``credit_refunded``);
                           P-05 card refunds                            P-05 calls ``publish``
``bill.approved``          ``numo9.purchases.bill_posting.approve``     yes (``bill_approved``)
``stock.moved``            ``numo9.inventory.movements.MovementService``  yes (``stock_moved``)
``payrun.posted``          ``numo9.payroll.posting.post``               yes (``payrun_posted``)
``tax_payment.confirmed``  G-09 tax payments                            G-09 calls
                                                                        ``tax_payment_confirmed``
``contact.updated``        contacts API (internal and public)           yes (``contact_updated``)
``webhook.test``           "Send test event" (T25)                      yes
=========================  ===========================================  =====================
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


class UnknownEventType(LookupError):
    """``publish`` was called with a type that is not in the catalogue."""


class OutsideTransaction(RuntimeError):
    """``publish`` was called outside a transaction: the event could outlive a rolled-back
    change (or a committed change could lose its event)."""


@dataclass(frozen=True)
class EventType:
    name: str
    aggregate: str  # the record type the event is about (``sales.invoice``)
    label: Promise
    description: Promise
    #: the payload's fields (name → JSON type) — documentation and the OpenAPI ``webhooks``.
    fields: Mapping[str, str]
    #: True: delivered to endpoints; False: internal (``webhook.test`` is sent directly).
    subscribable: bool = True


_MONEY = "string (decimal)"
_ID = "string (uuid)"
_DATE = "string (date)"

EVENT_TYPES: dict[str, EventType] = {
    e.name: e
    for e in (
        EventType(
            "invoice.posted",
            "sales.invoice",
            _("Invoice posted"),
            _("An invoice was approved: it has a number and is in the ledger."),
            {
                "invoice": _ID,
                "number": "string",
                "contact": _ID,
                "currency": "string",
                "date": _DATE,
                "due_date": f"{_DATE} | null",
                "total": _MONEY,
                "tax_total": _MONEY,
                "status": "string",
            },
        ),
        EventType(
            "invoice.revised",
            "sales.invoice",
            _("Invoice revised"),
            _("A posted invoice was changed: a new revision (101-1) supersedes the previous one."),
            {
                "invoice": _ID,
                "number": "string",
                "revision": "integer",
                "revision_id": _ID,
                "number_display": "string",
                "supersedes": "string",
                "contact": _ID,
                "currency": "string",
                "date": _DATE,
                "due_date": f"{_DATE} | null",
                "total": _MONEY,
                "tax_total": _MONEY,
                "previous_total": _MONEY,
                "reason": "string",
                "journal_reversal": f"{_ID} | null",
                "journal_post": f"{_ID} | null",
            },
        ),
        EventType(
            "invoice.voided",
            "sales.invoice",
            _("Invoice voided"),
            _("A posted invoice was voided: its journal is reversed, its number kept."),
            {
                "invoice": _ID,
                "number": "string",
                "contact": _ID,
                "currency": "string",
                "total": _MONEY,
                "status": "string",
                "voided_at": "string (date-time)",
            },
        ),
        EventType(
            "payment.received",
            "sales.payment",
            _("Payment received"),
            _("A customer payment was recorded and allocated (or kept as credit)."),
            {
                "payment": _ID,
                "contact": _ID,
                "date": _DATE,
                "amount": _MONEY,
                "currency": "string",
                "reference": "string",
                "unallocated": _MONEY,
                "allocations": "array of {invoice: uuid, amount: decimal}",
                "source": "string",
            },
        ),
        EventType(
            "payment.refunded",
            "sales.payment",
            _("Payment refunded"),
            _("Money was paid back to a customer (a credit refund or a card refund)."),
            {
                "refund": _ID,
                "payment": f"{_ID} | null",
                "contact": _ID,
                "date": _DATE,
                "amount": _MONEY,
                "currency": "string",
                "source": "string",
            },
        ),
        EventType(
            "bill.approved",
            "purchases.bill",
            _("Bill approved"),
            _("A supplier bill was approved and posted to accounts payable."),
            {
                "bill": _ID,
                "number": "string",
                "supplier_invoice_no": "string",
                "contact": _ID,
                "currency": "string",
                "date": _DATE,
                "due_date": f"{_DATE} | null",
                "total": _MONEY,
                "tax_total": _MONEY,
                "status": "string",
            },
        ),
        EventType(
            "stock.moved",
            "inventory.stock",
            _("Stock moved"),
            _("Stock of tracked items changed (receipt, sale, adjustment, transfer, reversal)."),
            {
                "source_type": "string",
                "source_id": "string",
                "date": _DATE,
                "movements": "array of {id, item, location, type, quantity, unit_cost}",
            },
        ),
        EventType(
            "payrun.posted",
            "payroll.payrun",
            _("Pay run posted"),
            _("A pay run was posted to the ledger (totals only: no SIN, no bank details)."),
            {
                "payrun": _ID,
                "number": "string",
                "run_type": "string",
                "period_start": _DATE,
                "period_end": _DATE,
                "pay_date": _DATE,
                "workers": "integer",
                "gross": _MONEY,
                "net": _MONEY,
                "employee_deductions": _MONEY,
                "employer_contributions": _MONEY,
                "journal": f"{_ID} | null",
            },
        ),
        EventType(
            "tax_payment.confirmed",
            "taxpayments.tax_payment",
            _("Tax payment confirmed"),
            _("A tax payment (GST/HST, payroll remittance, corporate tax…) was confirmed paid."),
            {
                "tax_payment": _ID,
                "obligation": "string",
                "period_start": f"{_DATE} | null",
                "period_end": f"{_DATE} | null",
                "amount": _MONEY,
                "currency": "string",
                "route": "string",
                "confirmed_at": "string (date-time)",
                "confirmation": "string",
                # G-09's detail (taxpayments.downstream.payload)
                "payment": _ID,
                "kind": "string",
                "agency": "string",
                "program_account": "string",
                "due_date": _DATE,
                "confirmation_no": "string",
                "payment_date": f"{_DATE} | null",
                "journal_number": "string | null",
                "obligation_status": "string",
                "obligation_balance": _MONEY,
                "deadline": "object",
            },
        ),
        EventType(
            "contact.updated",
            "contacts.contact",
            _("Contact updated"),
            _("A contact was created or changed (the fields that changed are named)."),
            {
                "contact": _ID,
                "display_name": "string",
                "external_id": "string",
                "roles": "array of string",
                "change": "string (created | updated)",
                "changed": "array of string",
            },
        ),
        EventType(
            "webhook.test",
            "public_api.webhook_endpoint",
            _("Test event"),
            _("Sent by “Send test event” to check an endpoint receives and verifies deliveries."),
            {"endpoint": _ID, "message": "string"},
            subscribable=False,
        ),
    )
}

#: The types an endpoint can subscribe to.
SUBSCRIBABLE: tuple[str, ...] = tuple(n for n, e in EVENT_TYPES.items() if e.subscribable)


def is_webhook_event(event_type: str) -> bool:
    """True for the catalogue's types (the outbox also holds internal events, e.g.
    ``payroll.remittance.deadline`` of N-07, which are never sent to webhooks)."""
    return event_type in EVENT_TYPES


def unknown(event_types: Iterable[str]) -> list[str]:
    return [t for t in event_types if t not in SUBSCRIBABLE]


def publish(
    organisation: Any,
    event_type: str,
    *,
    key: str,
    aggregate: tuple[str, str],
    payload: dict[str, Any],
    occurred_at: Any = None,
) -> Any:
    """Store a catalogue event in the outbox, in the caller's transaction (module docstring)."""
    if event_type not in EVENT_TYPES:
        raise UnknownEventType(event_type)
    if not transaction.get_connection().in_atomic_block:
        raise OutsideTransaction(
            f"publish({event_type!r}) must run inside the transaction of the change"
        )
    from numo9.jobs.outbox import emit

    return emit(
        organisation,
        event_type,
        key=key[:200],
        aggregate=aggregate,
        payload=payload,
        occurred_at=occurred_at,
    )


# ---- producers on this branch (one call each from the service, inside its transaction) ---------


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def _day(value: dt.date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _uuid(obj: Any) -> str | None:
    return str(obj.public_id) if obj is not None else None


def invoice_posted(invoice: Any) -> Any:
    return publish(
        invoice.organisation,
        "invoice.posted",
        key=f"invoice.posted:{invoice.public_id}",
        aggregate=("sales.invoice", str(invoice.public_id)),
        payload={
            "invoice": str(invoice.public_id),
            "number": invoice.number,
            "contact": str(invoice.contact.public_id),
            "currency": invoice.currency,
            "date": _day(invoice.date),
            "due_date": _day(invoice.due_date),
            "total": _money(invoice.total),
            "tax_total": _money(invoice.tax_total),
            "status": invoice.status,
        },
    )


def invoice_voided(invoice: Any) -> Any:
    return publish(
        invoice.organisation,
        "invoice.voided",
        key=f"invoice.voided:{invoice.public_id}",
        aggregate=("sales.invoice", str(invoice.public_id)),
        payload={
            "invoice": str(invoice.public_id),
            "number": invoice.number,
            "contact": str(invoice.contact.public_id),
            "currency": invoice.currency,
            "total": _money(invoice.total),
            "status": invoice.status,
            "voided_at": invoice.voided_at.isoformat() if invoice.voided_at else None,
        },
    )


def payment_received(
    payment: Any, allocations: Iterable[Any] = (), *, source: str = "manual"
) -> Any:
    """``source``: ``manual`` (recorded in Numo9 or through the API); P-02 passes ``online``."""
    rows = [
        {"invoice": _uuid(a.invoice), "amount": _money(a.amount)}
        for a in allocations
        if getattr(a, "invoice_id", None) is not None
    ]
    return publish(
        payment.organisation,
        "payment.received",
        key=f"payment.received:{payment.public_id}",
        aggregate=("sales.payment", str(payment.public_id)),
        payload={
            "payment": str(payment.public_id),
            "contact": str(payment.contact.public_id),
            "date": _day(payment.date),
            "amount": _money(payment.amount),
            "currency": payment.currency,
            "reference": payment.reference,
            "unallocated": _money(payment.unallocated),
            "allocations": rows,
            "source": source,
        },
    )


def credit_refunded(refund: Any) -> Any:
    credit = refund.credit
    return publish(
        refund.organisation,
        "payment.refunded",
        key=f"payment.refunded:{refund.public_id}",
        aggregate=(
            "sales.payment",
            str(credit.payment.public_id) if credit.payment_id else str(credit.public_id),
        ),
        payload={
            "refund": str(refund.public_id),
            "payment": _uuid(credit.payment) if credit.payment_id else None,
            "contact": str(credit.contact.public_id),
            "date": _day(refund.date),
            "amount": _money(refund.amount),
            "currency": credit.currency,
            "source": "credit_refund",
        },
    )


def bill_approved(bill: Any) -> Any:
    return publish(
        bill.organisation,
        "bill.approved",
        key=f"bill.approved:{bill.public_id}",
        aggregate=("purchases.bill", str(bill.public_id)),
        payload={
            "bill": str(bill.public_id),
            "number": bill.number,
            "supplier_invoice_no": bill.supplier_invoice_no,
            "contact": str(bill.contact.public_id),
            "currency": bill.currency,
            "date": _day(bill.date),
            "due_date": _day(bill.due_date),
            "total": _money(bill.total),
            "tax_total": _money(bill.tax_total),
            "status": bill.status,
        },
    )


def stock_moved(rows: list[Any]) -> Any:
    """One event per recorded batch of movements (a receipt, an invoice's issue, an adjustment)."""
    if not rows:
        return None
    first = rows[0]
    return publish(
        first.organisation,
        "stock.moved",
        key="stock.moved:" + ",".join(str(r.public_id) for r in rows[:1]) + f":{len(rows)}",
        aggregate=("inventory.stock", f"{first.source_type}:{first.source_id}"[:64]),
        payload={
            "source_type": first.source_type,
            "source_id": str(first.source_id),
            "date": _day(first.date),
            "movements": [
                {
                    "id": str(r.public_id),
                    "item": str(r.item.public_id),
                    "location": str(r.location.public_id),
                    "type": r.type,
                    "quantity": str(r.base_qty),
                    "unit_cost": str(r.unit_cost) if r.unit_cost is not None else None,
                }
                for r in rows
            ],
        },
    )


def payrun_posted(run: Any, entry: Any = None) -> Any:
    return publish(
        run.organisation,
        "payrun.posted",
        key=f"payrun.posted:{run.public_id}",
        aggregate=("payroll.payrun", str(run.public_id)),
        payload={
            "payrun": str(run.public_id),
            "number": run.number,
            "run_type": run.run_type,
            "period_start": _day(run.period_start),
            "period_end": _day(run.period_end),
            "pay_date": _day(run.pay_date),
            "workers": run.lines.count(),
            "gross": _money(run.gross),
            "net": _money(run.net),
            "employee_deductions": _money(run.employee_deductions),
            "employer_contributions": _money(run.employer_contributions),
            "journal": _uuid(entry),
        },
    )


def tax_payment_confirmed(
    organisation: Any,
    *,
    tax_payment_id: str,
    obligation: str,
    amount: Any,
    route: str,
    confirmed_at: dt.datetime,
    period_start: dt.date | None = None,
    period_end: dt.date | None = None,
    currency: str = "CAD",
    confirmation: str = "",
    detail: dict[str, Any] | None = None,
) -> Any:
    """G-09's call when a tax payment reaches ``confirmed``
    (``taxpayments.downstream.on_confirmed``, in its transaction); ``detail`` is G-09's payload,
    merged under the catalogue's own keys."""
    return publish(
        organisation,
        "tax_payment.confirmed",
        key=f"tax_payment.confirmed:{tax_payment_id}",
        aggregate=("taxpayments.tax_payment", str(tax_payment_id)),
        payload={
            **(detail or {}),
            "tax_payment": str(tax_payment_id),
            "obligation": obligation,
            "period_start": _day(period_start),
            "period_end": _day(period_end),
            "amount": _money(amount),
            "currency": currency,
            "route": route,
            "confirmed_at": confirmed_at.isoformat(),
            "confirmation": confirmation,
        },
    )


def contact_updated(contact: Any, changed: Iterable[str], *, created: bool = False) -> Any:
    """Published when a save changed something; the key carries the save time so two edits are
    two events and a no-op save publishes nothing (the caller skips it)."""
    names = sorted(set(changed))
    stamp = contact.updated_at.isoformat() if contact.updated_at else ""
    return publish(
        contact.organisation,
        "contact.updated",
        key=f"contact.updated:{contact.public_id}:{stamp}:{len(names)}",
        aggregate=("contacts.contact", str(contact.public_id)),
        payload={
            "contact": str(contact.public_id),
            "display_name": contact.display_name,
            "external_id": contact.external_id or "",
            "roles": list(contact.roles or []),
            "change": "created" if created else "updated",
            "changed": names,
        },
    )
