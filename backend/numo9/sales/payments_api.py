"""Payments received and customer credits API (D-05-T08), under ``/api/v1/o/<org>/``.

Feature keys ``accounting.payments_received.read`` (every ``GET``) / ``.write`` (the rest);
permissions ``sales.payments.view`` / ``.write`` (record, allocate, unallocate, reallocate, apply
a credit) / ``.delete`` (delete — void — a payment, refund a credit: both take money back out of
the books or the bank). The services are ``receipts`` (receive, apply, refund), ``allocations``
(auto-allocate, the open balances) and ``payment_changes`` (unallocate, reallocate, delete).

- ``GET payments-received`` — the list: ``status`` (``posted`` / ``void``, one or
  comma-separated), ``customer``, ``q`` (reference, customer name, amount), ``page``; 50 a page,
  newest first, with ``counts`` per status;
- ``POST payments-received`` ``{customer, bank_account, date, amount, reference,
  allocations?: [{invoice, amount}]}`` — record and post a payment (Dr bank / Cr AR). Without
  ``allocations`` (or ``null``) the payment is **auto-allocated** oldest due first; ``[]`` keeps
  it all as a credit. What no invoice takes is kept as a customer credit (an overpayment, or a
  prepayment when no invoice was paid): the answer's ``credit_created`` says how much (201);
  R-02: ``exchange_rate?`` (a foreign payment's rate; default the rate of its date), and for a
  cross-currency payment (USD invoices into a CAD account) ``currency`` and ``bank_amount?``
  (what the bank account received);
- ``GET payments-received/open-invoices?customer=&amount=`` — the customer's invoices with money
  owed, oldest due first (the allocation table), each with ``suggested`` (what auto-allocate
  gives it for ``amount``), plus ``credit_available`` (the customer's unused credits);
- ``GET payments-received/<id>`` — a payment with its allocations (removed ones too, dated) and
  the credit it left; ``reconciled`` names its reconciliation when it has one;
- ``DELETE payments-received/<id>`` ``{reason}`` (or ``?reason=``) — a posted payment is never
  removed: it is **voided** (allocations removed, credit withdrawn, journal reversed). 409
  ``sales.payment.reconciled`` names the reconciliation; 409 ``sales.payment.credit_used``,
  ``sales.payment.void``; 400 ``sales.payment.reason_required``;
- ``POST payments-received/<id>/allocate`` ``{allocations: [{invoice, amount}]}`` — allocate
  what the payment has unallocated (after an unallocation);
- ``POST payments-received/<id>/unallocate`` ``{allocation, reason}`` — remove one allocation;
- ``POST payments-received/<id>/reallocate`` ``{allocation, reason, allocations}`` — remove one
  and apply the plan in one transaction;
- ``GET credits`` — customer credits: ``customer``, ``status`` (``open`` — something left, the
  default — / ``used`` / ``all``), ``page``; with ``total_remaining``;
- ``GET credits/<id>`` — a credit with its applications and refunds;
- ``GET credits/<id>/invoices`` — the customer's invoices it can be applied to;
- ``POST credits/<id>/apply`` ``{date?, applications: [{invoice, amount}]}`` — apply to one or
  more invoices in one go (each ≤ the invoice's open balance, the total ≤ what is left);
- ``POST credits/<id>/refund`` ``{bank_account, date, amount, reference, override_reason?}`` —
  pay it back from a bank account (Dr AR / Cr bank; F-07's negative-balance answers apply).

Refusals: ``{code, detail, params?}`` — 400 for the rules (``sales.payment.*``,
``sales.allocation.*``, ``sales.credit.*``), the ``http_status`` of a ``PaymentChangeRefused``,
409 ``lock.violation`` from the bank / AR lock dates, 409 / 422 for a refund the cash policy
blocks or warns about (with ``shortfalls``).
"""

from __future__ import annotations

import contextlib
from decimal import Decimal
from typing import Any

from django.db.models import Count, DecimalField, F, Q, QuerySet, Sum, Value
from django.db.models.functions import Coalesce
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.documents import recurring_api as shared
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission

from . import allocations as allocating
from . import payment_changes as changes
from . import receipts
from .current import current_number
from .invoices_api import PAGE_SIZE, _money, _uuid, invoice_url
from .models import (
    CreditSource,
    CustomerCredit,
    CustomerPayment,
    Invoice,
    PaymentAllocation,
    PaymentStatus,
)
from .permissions import PAYMENTS_DELETE, PAYMENTS_VIEW, PAYMENTS_WRITE

READ = "accounting.payments_received.read"
WRITE = "accounting.payments_received.write"
CREDIT_STATUSES = ("open", "used", "all")


# ---- answers ------------------------------------------------------------------------------------


def payment_url(payment: CustomerPayment) -> str:
    return f"/o/{payment.organisation.public_id}/sales/payments/{payment.public_id}"


def credits_url(credit: CustomerCredit) -> str:
    return f"/o/{credit.organisation.public_id}/sales/customer-credits?credit={credit.public_id}"


def _journal(entry: Any) -> str | None:
    if entry is None:
        return None
    return f"/o/{entry.organisation.public_id}/accounting/journals/{entry.public_id}"


def _party(contact: Any) -> dict[str, str]:
    return {"id": str(contact.public_id), "name": contact.display_name}


def _bank(bank: Any) -> dict[str, str]:
    return {"id": str(bank.public_id), "name": bank.display_name}


def _invoice_ref(invoice: Invoice) -> dict[str, Any]:
    return {
        "id": str(invoice.public_id),
        "number": current_number(invoice),
        "url": invoice_url(invoice),
    }


def _credit_left(payment: CustomerPayment) -> Decimal:
    rows = CustomerCredit._base_manager.filter(payment_id=payment.pk, deleted_at__isnull=True)
    return Decimal(rows.aggregate(total=Sum("amount"))["total"] or 0)


def payment_row(payment: CustomerPayment) -> dict[str, Any]:
    return {
        "id": str(payment.public_id),
        "status": payment.status,
        "status_label": str(PaymentStatus(payment.status).label),
        "customer": _party(payment.contact),
        "bank_account": _bank(payment.bank_account),
        "date": payment.date.isoformat(),
        "amount": _money(payment.amount),
        "allocated": _money(payment.allocated),
        "credit": _money(_credit_left(payment)),
        "unallocated": _money(allocating.available(payment)),
        "currency": payment.currency,
        "exchange_rate": str(payment.exchange_rate),
        "bank_amount": None if payment.bank_amount is None else _money(payment.bank_amount),
        "reference": payment.reference,
        "url": payment_url(payment),
    }


def _allocation(row: PaymentAllocation) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "date": row.date.isoformat(),
        "amount": _money(row.amount),
        "invoice": _invoice_ref(row.invoice),
        "removed_at": row.reversed_at.isoformat() if row.reversed_at else None,
        # R-02-T04: the CAD it took off a foreign invoice and the realised gain (+) / loss (−)
        "base_amount": None if row.base_amount is None else _money(row.base_amount),
        "realised_fx": _money(row.realised_fx),
    }


def payment_detail(payment: CustomerPayment) -> dict[str, Any]:
    allocations = payment.allocations.select_related(
        "invoice", "invoice__organisation", "invoice__current_revision"
    ).order_by("date", "pk")
    credits = CustomerCredit._base_manager.filter(
        payment_id=payment.pk, deleted_at__isnull=True
    ).select_related("contact", "organisation", "payment")
    found = changes.reconciliation_of(payment) if payment.status == PaymentStatus.POSTED else None
    return {
        **payment_row(payment),
        "journal": _journal(payment.journal_entry),
        "version": payment.version,
        "allocations": [_allocation(a) for a in allocations],
        "credits": [credit_row(c) for c in credits],
        "reconciled": None
        if found is None
        else {"id": str(found.public_id), "bank_account": found.bank_account.display_name},
    }


def credit_row(credit: CustomerCredit) -> dict[str, Any]:
    applied = credit.applied
    return {
        "id": str(credit.public_id),
        "source": credit.source,
        "source_label": str(CreditSource(credit.source).label),
        "customer": _party(credit.contact),
        "date": credit.date.isoformat(),
        "amount": _money(credit.amount),
        "applied": _money(applied),
        "refunded": _money(credit.amount_refunded),
        "remaining": _money(Decimal(credit.amount) - applied - Decimal(credit.amount_refunded)),
        "currency": credit.currency,
        "payment": None
        if credit.payment is None
        else {
            "id": str(credit.payment.public_id),
            "reference": credit.payment.reference,
            "url": payment_url(credit.payment),
        },
        "url": credits_url(credit),
    }


def credit_detail(credit: CustomerCredit) -> dict[str, Any]:
    applications = credit.allocations.select_related(
        "invoice", "invoice__organisation", "invoice__current_revision"
    ).order_by("date", "pk")
    refunds = credit.refunds.select_related("bank_account", "journal_entry").order_by("date", "pk")
    return {
        **credit_row(credit),
        "applications": [_allocation(a) for a in applications],
        "refunds": [
            {
                "id": str(r.public_id),
                "date": r.date.isoformat(),
                "amount": _money(r.amount),
                "reference": r.reference,
                "bank_account": _bank(r.bank_account),
                "journal": _journal(r.journal_entry),
            }
            for r in refunds
        ],
    }


def open_invoice_row(invoice: Invoice, suggested: Decimal | None = None) -> dict[str, Any]:
    return {
        "id": str(invoice.public_id),
        "number": current_number(invoice),
        "status": invoice.status,
        "reference": invoice.reference,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total": _money(invoice.total),
        "amount_due": _money(allocating.open_balance(invoice)),
        "suggested": _money(suggested or 0),
        "url": invoice_url(invoice),
        **_discount(invoice),
    }


def _discount(invoice: Invoice) -> dict[str, Any]:
    """The early-payment discount still offered (E-07-T10 badges, ``discount_fields``)."""
    from django.utils import timezone

    from numo9.documents.early_discount import discount_fields

    from .receipts import already_discounted

    return discount_fields(
        invoice,
        allocating.open_balance(invoice),
        already_discounted(invoice),
        timezone.localdate(),
    )


def _with_remaining(rows: QuerySet[CustomerCredit]) -> Any:
    """``rows`` with ``left``: what each credit has left (amount − applied − refunded)."""
    money = DecimalField(max_digits=18, decimal_places=2)
    applied = Coalesce(
        Sum("allocations__amount", filter=Q(allocations__reversed_at__isnull=True)),
        Value(Decimal("0")),
        output_field=money,
    )
    return rows.annotate(left=F("amount") - applied - F("amount_refunded"))


def credit_available(contact: Any) -> Decimal:
    rows = _with_remaining(CustomerCredit.objects.filter(contact=contact, deleted_at__isnull=True))
    return Decimal(rows.filter(left__gt=0).aggregate(total=Sum("left"))["total"] or 0)


# ---- lookups and refusals -----------------------------------------------------------------------


def _payment(public_id: Any) -> CustomerPayment:
    found: CustomerPayment | None = (
        CustomerPayment.objects.select_related(
            "contact", "organisation", "bank_account", "journal_entry"
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no payment with this id in this organisation."))
    return found


def _credit(public_id: Any) -> CustomerCredit:
    found: CustomerCredit | None = (
        CustomerCredit.objects.select_related("contact", "organisation", "payment")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no customer credit with this id in this organisation."))
    return found


def _customer(public_id: Any, field: str = "customer") -> Any:
    from numo9.contacts.models import Contact

    found = Contact.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise serializers.ValidationError({field: [_("Choose one of your customers.")]})
    return found


def _bank_account(public_id: Any) -> Any:
    from numo9.banking.models import BankAccount

    found = BankAccount.objects.pickable().filter(public_id=public_id).first()
    if found is None:
        raise serializers.ValidationError(
            {"bank_account": [_("Choose one of your active bank accounts.")]}
        )
    return found


def _plan(rows: list[dict[str, Any]], field: str = "allocations") -> allocating.Plan:
    wanted = [row["invoice"] for row in rows]
    found = {
        i.public_id: i
        for i in Invoice.objects.filter(public_id__in=wanted, deleted_at__isnull=True)
    }
    missing = [str(w) for w in wanted if w not in found]
    if missing:
        raise serializers.ValidationError(
            {field: [_("There's no invoice with the id %(id)s.") % {"id": missing[0]}]}
        )
    return [(found[row["invoice"]], row["amount"]) for row in rows]


def _allocation_of(source: CustomerPayment | CustomerCredit, public_id: Any) -> PaymentAllocation:
    found: PaymentAllocation | None = (
        PaymentAllocation.objects.select_related("invoice", "payment", "credit")
        .filter(public_id=public_id, **{_source_field(source): source})
        .first()
    )
    if found is None:
        raise serializers.ValidationError(
            {"allocation": [_("This payment has no allocation with that id.")]}
        )
    return found


def _source_field(source: CustomerPayment | CustomerCredit) -> str:
    return "payment" if isinstance(source, CustomerPayment) else "credit"


def _refused(error: LedgerError) -> Response:
    from numo9.ledger.policy import NegativeBalanceWarning, NegativeCash, shortfall_payload

    messages = getattr(error, "messages", None) or [str(error)]
    body: dict[str, Any] = {
        "code": getattr(error, "code", None) or "invalid",
        "detail": " ".join(str(m) for m in messages),
    }
    if isinstance(error, NegativeCash):
        body["code"] = error.error_list[0].code or "ledger.journal.negative_cash"
        body["adviser"] = error.adviser
        body["shortfalls"] = shortfall_payload(error.projections)
        code = 422 if isinstance(error, NegativeBalanceWarning) else 409
        return Response(body, status=code)
    params = getattr(error, "data", None) or getattr(error, "params", None)
    if params:
        body["params"] = params
    return Response(body, status=getattr(error, "http_status", status.HTTP_400_BAD_REQUEST))


# ---- requests -----------------------------------------------------------------------------------


class AllocationSerializer(serializers.Serializer[Any]):
    invoice = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class PaymentSerializer(serializers.Serializer[Any]):
    customer = serializers.UUIDField()
    bank_account = serializers.UUIDField()
    date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    allocations = AllocationSerializer(  # type: ignore[call-arg]
        many=True, required=False, allow_null=True, default=None, max_length=500
    )
    # R-02-T04: a foreign payment's rate; empty: the rate of its date.
    exchange_rate = serializers.DecimalField(
        max_digits=20,
        decimal_places=10,
        min_value=Decimal("0.0000000001"),
        required=False,
        allow_null=True,
        default=None,
    )
    # R-02-T05: a cross-currency payment — the invoices' currency (empty: the bank account's)
    # and what the base-currency bank account received.
    currency = serializers.RegexField(r"^[A-Za-z]{3}$", required=False, default="")
    bank_amount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0.01"),
        required=False,
        allow_null=True,
        default=None,
    )


class AllocateSerializer(serializers.Serializer[Any]):
    allocations = AllocationSerializer(many=True, min_length=1, max_length=500)  # type: ignore[call-arg]


class UnallocateSerializer(serializers.Serializer[Any]):
    allocation = serializers.UUIDField()
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)


class ReallocateSerializer(UnallocateSerializer):
    allocations = AllocationSerializer(many=True, min_length=1, max_length=500)  # type: ignore[call-arg]


class DeleteSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(required=False, allow_blank=True, default="", max_length=500)


class CreditApplySerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False, allow_null=True, default=None)
    applications = AllocationSerializer(many=True, min_length=1, max_length=200)  # type: ignore[call-arg]


class CreditRefundSerializer(serializers.Serializer[Any]):
    bank_account = serializers.UUIDField()
    date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    override_reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=500
    )


# ---- views --------------------------------------------------------------------------------------


class PaymentView(APIView):
    queryset = CustomerPayment._base_manager.none()


class CreditView(APIView):
    queryset = CustomerCredit._base_manager.none()


def _statuses(text: str | None) -> list[str]:
    wanted = [s.strip() for s in (text or "").split(",") if s.strip()]
    return [s for s in wanted if s in PaymentStatus.values]


class PaymentListView(PaymentView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_received_list",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("customer", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        payments = CustomerPayment.objects.filter(deleted_at__isnull=True).select_related(
            "contact", "organisation", "bank_account"
        )
        customer = _uuid(query.get("customer"))
        if customer:
            payments = payments.filter(contact__public_id=customer)
        counts = dict(
            payments.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
        )
        wanted = _statuses(query.get("status"))
        if wanted:
            payments = payments.filter(status__in=wanted)
        text = (query.get("q") or "").strip()
        if text:
            match = Q(reference__icontains=text) | Q(contact__display_name__icontains=text)
            with contextlib.suppress(ArithmeticError):
                match |= Q(amount=Decimal(text.replace(",", "").replace("$", "")))
            payments = payments.filter(match)
        page = shared.page_of(query.get("page"))
        total = payments.count()
        chunk = payments.order_by("-date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": {key: counts.get(key, 0) for key in PaymentStatus.values},
                "results": [payment_row(p) for p in chunk],
            }
        )

    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_received_create",
        request=PaymentSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PaymentSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        customer = _customer(data["customer"])
        bank = _bank_account(data["bank_account"])
        plan = None if data.get("allocations") is None else _plan(data["allocations"])
        try:
            made = receipts.receive_payment(
                customer,
                bank,
                data["date"],
                data["amount"],
                request.user,
                allocations=plan,
                reference=data["reference"],
                exchange_rate=data.get("exchange_rate"),
                currency=data.get("currency") or "",
                bank_amount=data.get("bank_amount"),
            )
        except LedgerError as error:
            return _refused(error)
        payment = _payment(made.public_id)
        body = payment_detail(payment)
        body["credit_created"] = body["credit"]
        return Response(body, status=status.HTTP_201_CREATED)


class OpenInvoicesView(APIView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_received_open_invoices",
        parameters=[
            OpenApiParameter("customer", OpenApiTypes.UUID, required=True),
            OpenApiParameter("amount", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        wanted = _uuid(request.query_params.get("customer"))
        if not wanted:
            raise serializers.ValidationError({"customer": [_("Choose a customer.")]})
        customer = _customer(wanted)
        try:
            amount = Decimal(request.query_params.get("amount") or "0")
        except ArithmeticError:
            amount = Decimal("0")
        from django.utils import timezone

        from .receipts import discounted_plan

        # What a payment of ``amount`` today allocates: discounted invoices take their
        # discounted balance (E-07-T05), as receive_payment's auto-allocation does.
        plan = {
            inv.pk: take for inv, take in discounted_plan(customer, amount, timezone.localdate())
        }
        return Response(
            {
                "customer": _party(customer),
                "credit_available": _money(credit_available(customer)),
                "results": [
                    open_invoice_row(inv, plan.get(inv.pk))
                    for inv in allocating.open_invoices(customer)
                ],
            }
        )


class PaymentDetailView(PaymentView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payments_received_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(payment_detail(_payment(public_id)))

    @requires_permission(PAYMENTS_DELETE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_received_delete",
        request=DeleteSerializer,
        parameters=[OpenApiParameter("reason", str)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        data = request.data if isinstance(request.data, dict) else {}
        incoming = DeleteSerializer(
            data={"reason": data.get("reason") or request.query_params.get("reason") or ""}
        )
        incoming.is_valid(raise_exception=True)
        try:
            changes.delete_payment(payment, request.user, reason=incoming.validated_data["reason"])
        except LedgerError as error:
            return _refused(error)
        return Response(payment_detail(_payment(public_id)))


class PaymentAllocateView(PaymentView):
    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_received_allocate",
        request=AllocateSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        incoming = AllocateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        plan = _plan(incoming.validated_data["allocations"])
        try:
            allocating.allocate(payment, plan, request.user)
        except LedgerError as error:
            return _refused(error)
        return Response(payment_detail(_payment(public_id)))


class PaymentUnallocateView(PaymentView):
    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_received_unallocate",
        request=UnallocateSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        incoming = UnallocateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        allocation = _allocation_of(payment, data["allocation"])
        try:
            changes.unallocate_payment(allocation, request.user, reason=data["reason"])
        except LedgerError as error:
            return _refused(error)
        return Response(payment_detail(_payment(public_id)))


class PaymentReallocateView(PaymentView):
    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_received_reallocate",
        request=ReallocateSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        payment = _payment(public_id)
        incoming = ReallocateSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        allocation = _allocation_of(payment, data["allocation"])
        plan = _plan(data["allocations"])
        try:
            changes.reallocate_payment(allocation, plan, request.user, reason=data["reason"])
        except LedgerError as error:
            return _refused(error)
        return Response(payment_detail(_payment(public_id)))


class CreditListView(CreditView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="customer_credits_list",
        parameters=[
            OpenApiParameter("customer", OpenApiTypes.UUID),
            OpenApiParameter("status", str, enum=list(CREDIT_STATUSES)),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        credits = _with_remaining(
            CustomerCredit.objects.filter(deleted_at__isnull=True).select_related(
                "contact", "organisation", "payment", "payment__organisation"
            )
        )
        customer = _uuid(query.get("customer"))
        if customer:
            credits = credits.filter(contact__public_id=customer)
        wanted = query.get("status") or "open"
        if wanted == "open":
            credits = credits.filter(left__gt=0)
        elif wanted == "used":
            credits = credits.filter(left__lte=0)
        remaining = credits.filter(left__gt=0).aggregate(total=Sum("left"))["total"]
        page = shared.page_of(query.get("page"))
        total = credits.count()
        chunk = credits.order_by("-date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "total_remaining": _money(remaining),
                "results": [credit_row(c) for c in chunk],
            }
        )


class CreditDetailView(CreditView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="customer_credits_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(credit_detail(_credit(public_id)))


class CreditInvoicesView(CreditView):
    @requires_permission(PAYMENTS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="customer_credits_invoices", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        return Response(
            {
                "remaining": _money(credit.remaining),
                "results": [open_invoice_row(i) for i in allocating.open_invoices(credit.contact)],
            }
        )


class CreditApplyView(CreditView):
    @requires_permission(PAYMENTS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="customer_credits_apply",
        request=CreditApplySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from django.db import transaction

        credit = _credit(public_id)
        incoming = CreditApplySerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        plan = _plan(data["applications"], "applications")
        try:
            with transaction.atomic():  # all of them or none
                for invoice, amount in plan:
                    receipts.apply_credit(credit, invoice, amount, request.user, date=data["date"])
        except LedgerError as error:
            return _refused(error)
        return Response(credit_detail(_credit(public_id)))


class CreditRefundView(CreditView):
    @requires_permission(PAYMENTS_DELETE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="customer_credits_refund",
        request=CreditRefundSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        incoming = CreditRefundSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        bank = _bank_account(data["bank_account"])
        try:
            receipts.refund_credit(
                credit,
                bank,
                data["date"],
                data["amount"],
                request.user,
                reference=data["reference"],
                override_reason=data["override_reason"],
            )
        except LedgerError as error:
            return _refused(error)
        return Response(credit_detail(_credit(public_id)))
