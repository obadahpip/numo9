"""Batch payments and cheques API (E-06-T11), under ``/api/v1/o/<org>/``. The bills' feature keys
and permissions: ``accounting.bills.read`` + ``purchases.bills.view`` to see; ``.write`` +
``purchases.bills.write`` to build, post, send and print (paying bills is part of entering them,
catalogue text "Enter and edit supplier bills and pay them"); ``.approve`` +
``purchases.bills.approve`` to void a cheque or cancel a batch (they reverse posted payments).

Payment batches:

- ``GET payment-batches`` — the list (``status``, ``method``, ``page``; 50 a page), with counts;
- ``GET payment-batches/candidates?bank_account=&method=`` — the bills the builder can pay
  (posted, owing money, oldest due first) with ``excluded`` (why a supplier can't be paid by EFT);
- ``POST payment-batches`` ``{bank_account, method, payment_date, reference, payments: [{bill,
  amount, discount}]}`` — a draft batch; ``GET`` / ``PATCH`` (draft: rebuild) one;
- ``POST payment-batches/<id>/generate`` — EFT: post and write the CPA 005 file (E-06-T04);
- ``GET payment-batches/<id>/file`` — download the file (``X-Checksum-SHA256``);
- ``POST payment-batches/<id>/mark-sent`` — the file went to the bank;
- ``POST payment-batches/<id>/confirm`` — the bank confirmed it (the clearing transfer);
- ``POST payment-batches/<id>/issue-cheques`` — cheques: post and number one cheque per supplier;
- ``POST payment-batches/<id>/post`` — bank payments: post and confirm;
- ``POST payment-batches/<id>/cancel`` ``{reason}`` — void its payments (reversed) and cheques.

Cheques (the register):

- ``GET cheques`` — ``status``, ``bank_account``, ``batch``, ``q`` (number or payee), ``page``;
  each row says whether it is ``stale`` (Issued/Printed and older than the organisation's
  ``cheque_stale_days``, default 180 — the daily job stale-dates them, E-06-T09);
- ``GET cheques/<id>``; ``GET cheques/<id>/pdf`` (preview, ``inline``); ``POST cheques/print``
  ``{cheques: [ids]}`` — the PDF of the run, issued cheques become Printed;
- ``POST cheques/<id>/void`` ``{reason, date?}`` — void and reverse its payments (E-06-T08);
- ``POST cheques/<id>/reprint`` ``{reason}`` — a new number, the old one voided;
- ``POST cheques/mark-cleared`` ``{cheques: [ids], cleared_on?}`` — bulk *Cleared*;
- ``POST cheques/<id>/stale`` — mark one stale-dated;
- ``GET cheques/positive-pay?bank_account=&preset=&date_from=&date_to=`` — the CSV (E-06-T10).

Settings:

- ``GET`` / ``PUT eft-settings/<bank account id>`` — the originator settings (E-06-T03; the
  originator ID and account numbers come back masked);
- ``GET`` / ``PUT suppliers/<contact id>/bank-details`` — a supplier's EFT details (masked).

Refusals: 400 ``{code, detail}`` with the rule's code.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from decimal import Decimal
from typing import Any, TypeVar

from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.banking.models import BankAccount
from numo9.catalogue.drf import requires_feature
from numo9.contacts.models import Contact
from numo9.documents import recurring_api as shared
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import batches, bill_payments, cheques, cpa005, originators, positive_pay
from .api import APPROVE, PAGE_SIZE, READ, WRITE, _money, _refused, _uuid, bill_url
from .models import (
    Bill,
    BillPaymentStatus,
    Cheque,
    ChequeStatus,
    PaymentBatch,
    PaymentBatchStatus,
    PaymentMethod,
    SupplierBankDetails,
)
from .permissions import BILLS_APPROVE, BILLS_VIEW, BILLS_WRITE


def _masked(value: Any) -> str:
    text = str(value or "")
    return f"••••{text[-4:]}" if text else ""


def _date(value: Any) -> str | None:
    return value.isoformat() if value else None


def _bank(public_id: Any) -> Any:
    found = BankAccount.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise serializers.ValidationError({"bank_account": [_("That bank account doesn't exist.")]})
    return found


def _batch(public_id: Any) -> PaymentBatch:
    found: PaymentBatch | None = (
        PaymentBatch.objects.select_related("bank_account", "organisation", "clearing_account")
        .filter(public_id=public_id)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no payment batch with this id in this organisation."))
    return found


def _cheque(public_id: Any) -> Cheque:
    found: Cheque | None = (
        Cheque.objects.select_related("bank_account", "organisation", "payee", "batch")
        .filter(public_id=public_id)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no cheque with this id in this organisation."))
    return found


def batch_url(batch: PaymentBatch) -> str:
    return f"/o/{batch.organisation.public_id}/purchases/payment-batches/{batch.public_id}"


def batch_row(batch: PaymentBatch) -> dict[str, Any]:
    return {
        "id": str(batch.public_id),
        "method": batch.method,
        "status": batch.status,
        "payment_date": batch.payment_date.isoformat(),
        "reference": batch.reference,
        "total": _money(batch.total),
        "bank_account": {
            "id": str(batch.bank_account.public_id),
            "name": batch.bank_account.display_name,
        },
        "file_name": batch.file_name,
        "file_sha256": batch.file_sha256,
        "file_creation_number": batch.file_creation_number,
        "url": batch_url(batch),
    }


def cheque_row(
    cheque: Cheque, today: dt.date | None = None, stale_days: int | None = None
) -> dict[str, Any]:
    today = today or timezone.localdate()
    days = stale_days if stale_days is not None else cheques.stale_days(cheque.organisation_id)
    return {
        "id": str(cheque.public_id),
        "number": str(cheque),
        "status": cheque.status,
        "stale": cheques.is_stale(cheque, today, days),
        "date": cheque.date.isoformat(),
        "amount": _money(cheque.amount),
        "currency": cheque.currency,
        "payee": {"id": str(cheque.payee.public_id), "name": cheque.payee_name},
        "memo": cheque.memo,
        "bank_account": {
            "id": str(cheque.bank_account.public_id),
            "name": cheque.bank_account.display_name,
        },
        "batch": None if cheque.batch is None else str(cheque.batch.public_id),
        "printed_at": _date(cheque.printed_at),
        "cleared_on": _date(cheque.cleared_on),
        "voided_at": _date(cheque.voided_at),
        "void_reason": cheque.void_reason,
        "reissue_of": None if cheque.reissue_of_id is None else str(cheque.reissue_of),
    }


def batch_detail(batch: PaymentBatch) -> dict[str, Any]:
    payments = batch.payments.select_related("bill", "contact", "cheque", "bill__organisation")
    batch_cheques = batch.cheques.select_related("payee", "bank_account", "batch")
    today = timezone.localdate()
    return {
        **batch_row(batch),
        "clearing_account": None
        if batch.clearing_account is None
        else {
            "id": str(batch.clearing_account.public_id),
            "name": batch.clearing_account.display_name,
        },
        "generated_at": _date(batch.generated_at),
        "sent_at": _date(batch.sent_at),
        "confirmed_at": _date(batch.confirmed_at),
        "cancelled_at": _date(batch.cancelled_at),
        "cancel_reason": batch.cancel_reason,
        "discount_total": _money(
            sum(
                (Decimal(p.discount) for p in payments if p.status != BillPaymentStatus.VOID),
                Decimal("0"),
            )
        ),
        "payments": [
            {
                "id": str(p.public_id),
                "status": p.status,
                "amount": _money(p.amount),
                "discount": _money(p.discount),
                "discount_source": p.discount_source,
                "discount_reason": p.discount_reason,
                "reference": p.reference,
                "supplier": {"id": str(p.contact.public_id), "name": p.contact.display_name},
                "bill": {
                    "id": str(p.bill.public_id),
                    "number": p.bill.number,
                    "supplier_invoice_no": p.bill.supplier_invoice_no,
                    "due_date": _date(p.bill.due_date),
                    "url": bill_url(p.bill),
                },
                "cheque": None if p.cheque is None else str(p.cheque),
                "void_reason": p.void_reason,
            }
            for p in payments.order_by("contact__display_name", "pk")
        ],
        "cheques": [
            cheque_row(c, today, days)
            for days in [cheques.stale_days(batch.organisation_id)]
            for c in batch_cheques.order_by("number")
        ],
    }


def discount_offer(bill: Bill, today: dt.date) -> dict[str, Any] | None:
    """The early-payment discount still open on a bill: the amount, the percent, the last day
    and the days left — ``None`` without one or once the window has passed (E-07-T08 fields)."""
    from numo9.documents.early_discount import discount_fields, document_terms

    fields = discount_fields(
        bill, Decimal(bill.amount_due), bill_payments.already_discounted(bill), today
    )
    terms = document_terms(bill)
    if fields["discount_available"] is None or terms is None:
        return None
    return {
        "amount": fields["discount_available"],
        "pct": f"{terms.pct:.2f}",
        "until": fields["discount_until"],
        "days_left": fields["discount_days_left"],
    }


def candidate_row(row: dict[str, Any], today: dt.date | None = None) -> dict[str, Any]:
    bill: Bill = row["bill"]
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "supplier_invoice_no": bill.supplier_invoice_no,
        "supplier": {"id": str(bill.contact.public_id), "name": bill.contact.display_name},
        "date": bill.date.isoformat(),
        "due_date": _date(bill.due_date),
        "total": _money(bill.total),
        "amount_due": _money(row["amount_due"]),
        "excluded": row["excluded"],
        "discount": discount_offer(bill, today or timezone.localdate()),
        "url": bill_url(bill),
    }


class BatchPaymentLineSerializer(serializers.Serializer[Any]):
    bill = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    #: Left out (or null): worked out from the payment term when the payment posts (E-07-T04).
    discount = serializers.DecimalField(
        max_digits=18,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
        default=None,
    )
    #: Apply or skip the early-payment discount, with the reason (E-07-T06).
    discount_override = serializers.ChoiceField(
        choices=[("apply", "apply"), ("skip", "skip")],
        required=False,
        allow_blank=True,
        default="",
    )
    discount_reason = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=500
    )


class PaymentBatchSerializer(serializers.Serializer[Any]):
    bank_account = serializers.UUIDField()
    method = serializers.ChoiceField(choices=PaymentMethod.choices)
    payment_date = serializers.DateField()
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=100)
    payments = BatchPaymentLineSerializer(many=True, min_length=1, max_length=500)  # type: ignore[call-arg]


class VoidReasonSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500)
    date = serializers.DateField(required=False, allow_null=True, default=None)


class ChequeReprintSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ChequeIdsSerializer(serializers.Serializer[Any]):
    cheques = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=500)
    cleared_on = serializers.DateField(required=False, allow_null=True, default=None)


class EftSettingsSerializer(serializers.Serializer[Any]):
    originator_id = serializers.CharField(required=False, allow_blank=True, max_length=20)
    data_centre = serializers.CharField(required=False, allow_blank=True, max_length=10)
    short_name = serializers.CharField(required=False, allow_blank=True, max_length=40)
    long_name = serializers.CharField(required=False, allow_blank=True, max_length=60)
    return_institution = serializers.CharField(required=False, allow_blank=True, max_length=10)
    return_transit = serializers.CharField(required=False, allow_blank=True, max_length=10)
    return_account = serializers.CharField(required=False, allow_blank=True, max_length=20)
    transaction_code = serializers.CharField(required=False, allow_blank=True, max_length=3)
    eft_clearing_account = serializers.UUIDField(required=False, allow_null=True)


class SupplierBankSerializer(serializers.Serializer[Any]):
    institution = serializers.CharField(max_length=10)
    transit = serializers.CharField(max_length=10)
    account_number = serializers.CharField(max_length=20)


def _plan(rows: list[dict[str, Any]]) -> list[tuple[Bill, Decimal, Decimal | None]]:
    wanted = [row["bill"] for row in rows]
    found = {b.public_id: b for b in Bill.objects.filter(public_id__in=wanted)}
    missing = [str(w) for w in wanted if w not in found]
    if missing:
        raise serializers.ValidationError(
            {"payments": [_("There's no bill with the id %(id)s.") % {"id": missing[0]}]}
        )
    return [(found[row["bill"]], row["amount"], row["discount"]) for row in rows]


def _overrides(rows: list[dict[str, Any]], plan: list[Any]) -> dict[int, Any]:
    return {
        bill.pk: (row["discount_override"], row["discount_reason"], row.get("discount"))
        for row, (bill, _a, _d) in zip(rows, plan, strict=True)
        if row.get("discount_override")
    }


def _statuses(text: str | None, choices: Any) -> list[str]:
    wanted = [s.strip() for s in (text or "").split(",") if s.strip()]
    return [s for s in wanted if s in choices.values]


class BatchView(APIView):
    queryset = PaymentBatch._base_manager.none()

    def act(self, request: Request, public_id: Any, action: Any) -> Response:
        try:
            action(_batch(public_id))
        except LedgerError as error:
            return _refused(error)
        return Response(batch_detail(_batch(public_id)))


class PaymentBatchListView(BatchView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payment_batches_list",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("method", str),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        rows = PaymentBatch.objects.select_related("bank_account", "organisation")
        counts = dict(rows.values_list("status").annotate(n=Count("pk")).values_list("status", "n"))
        wanted = _statuses(query.get("status"), PaymentBatchStatus)
        if wanted:
            rows = rows.filter(status__in=wanted)
        if query.get("method") in PaymentMethod.values:
            rows = rows.filter(method=query["method"])
        page = shared.page_of(query.get("page"))
        total = rows.count()
        chunk = rows.order_by("-payment_date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": {key: counts.get(key, 0) for key in PaymentBatchStatus.values},
                "results": [batch_row(b) for b in chunk],
            }
        )

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payment_batches_create",
        request=PaymentBatchSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = PaymentBatchSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        plan = _plan(data["payments"])
        try:
            made = batches.build(
                _bank(data["bank_account"]),
                data["method"],
                data["payment_date"],
                [
                    (b, a, None if data["payments"][i].get("discount_override") else d)
                    for i, (b, a, d) in enumerate(plan)
                ],
                request.user,
                reference=data["reference"],
                overrides=_overrides(data["payments"], plan),
            )
        except LedgerError as error:
            return _refused(error)
        return Response(batch_detail(_batch(made.public_id)), status=status.HTTP_201_CREATED)


class PaymentBatchCandidatesView(BatchView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payment_batches_candidates",
        parameters=[
            OpenApiParameter("bank_account", OpenApiTypes.UUID),
            OpenApiParameter("method", str),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        bank = _uuid(query.get("bank_account"))
        method = query.get("method") or PaymentMethod.CHEQUE
        account = _bank(bank) if bank else None
        rows = batches.candidates(account, method)
        return Response(
            {
                "method": method,
                "today": timezone.localdate().isoformat(),
                "results": [candidate_row(r, timezone.localdate()) for r in rows],
            }
        )


class PaymentBatchDetailView(BatchView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payment_batches_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(batch_detail(_batch(public_id)))

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payment_batches_update",
        request=PaymentBatchSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        current = _batch(public_id)
        incoming = PaymentBatchSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        plan = _plan(data["payments"])
        try:
            batches.build(
                _bank(data["bank_account"]),
                data["method"],
                data["payment_date"],
                [
                    (b, a, None if data["payments"][i].get("discount_override") else d)
                    for i, (b, a, d) in enumerate(plan)
                ],
                request.user,
                reference=data["reference"],
                batch=current,
                overrides=_overrides(data["payments"], plan),
            )
        except LedgerError as error:
            return _refused(error)
        return Response(batch_detail(_batch(public_id)))


F = TypeVar("F", bound=Callable[..., Any])


def _action(
    operation: str, permission: Any, feature: str, serializer: Any = None
) -> Callable[[F], F]:
    """The schema and access decorators of a batch or cheque action."""

    def wrap(method: Any) -> Any:
        method = extend_schema(
            operation_id=operation, request=serializer, responses={200: OpenApiTypes.OBJECT}
        )(method)
        return requires_permission(permission.key)(requires_feature(feature)(method))

    return wrap


class PaymentBatchGenerateView(BatchView):
    @_action("payment_batches_generate", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, lambda b: cpa005.generate(b, request.user))


class PaymentBatchMarkSentView(BatchView):
    @_action("payment_batches_mark_sent", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, lambda b: batches.mark_sent(b, request.user))


class PaymentBatchConfirmView(BatchView):
    @_action("payment_batches_confirm", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, lambda b: bill_payments.confirm_batch(b, request.user))


class PaymentBatchIssueChequesView(BatchView):
    @_action("payment_batches_issue_cheques", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, lambda b: batches.issue_cheques(b, request.user))


class PaymentBatchPostView(BatchView):
    @_action("payment_batches_post", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(request, public_id, lambda b: batches.post_bank_batch(b, request.user))


class PaymentBatchCancelView(BatchView):
    @_action("payment_batches_cancel", BILLS_APPROVE, APPROVE, VoidReasonSerializer)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        _batch(public_id)  # another organisation's batch: 404 before anything else
        incoming = VoidReasonSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        reason = incoming.validated_data["reason"]
        return self.act(
            request, public_id, lambda b: batches.cancel(b, request.user, reason=reason)
        )


class PaymentBatchFileView(BatchView):
    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payment_batches_file", responses={(200, "text/plain"): OpenApiTypes.BINARY}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse | Response:
        batch = _batch(public_id)
        if not batch.file_content:
            return Response(
                {"code": "purchases.eft.no_file", "detail": _("This batch has no EFT file yet.")},
                status=status.HTTP_404_NOT_FOUND,
            )
        response = HttpResponse(batch.file_content.encode("ascii"), content_type="text/plain")
        response["Content-Disposition"] = f'attachment; filename="{batch.file_name}"'
        response["X-Checksum-SHA256"] = batch.file_sha256
        response["Cache-Control"] = "private, no-store"
        return response


# ---- cheques ---------------------------------------------------------------------------------


class ChequeView(APIView):
    queryset = Cheque._base_manager.none()

    def act(self, public_id: Any, action: Any) -> Response:
        try:
            done = action(_cheque(public_id))
        except LedgerError as error:
            return _refused(error)
        return Response(cheque_row(_cheque(done.public_id)))


class ChequeListView(ChequeView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="cheques_list",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("bank_account", OpenApiTypes.UUID),
            OpenApiParameter("batch", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        rows = Cheque.objects.select_related("bank_account", "payee", "batch", "reissue_of")
        counts = dict(rows.values_list("status").annotate(n=Count("pk")).values_list("status", "n"))
        wanted = _statuses(query.get("status"), ChequeStatus)
        if wanted:
            rows = rows.filter(status__in=wanted)
        for name, field in (("bank_account", "bank_account"), ("batch", "batch")):
            value = _uuid(query.get(name))
            if value:
                rows = rows.filter(**{f"{field}__public_id": value})
        text = (query.get("q") or "").strip()
        if text:
            match = Q(payee_name__icontains=text)
            if text.isdigit():
                match |= Q(number=int(text))
            rows = rows.filter(match)
        page = shared.page_of(query.get("page"))
        total = rows.count()
        chunk = rows.order_by("-date", "-number")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        today = timezone.localdate()
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": {key: counts.get(key, 0) for key in ChequeStatus.values},
                "presets": [
                    {"key": p.key, "label": str(p.label)} for p in positive_pay.PRESETS.values()
                ],
                "results": [
                    cheque_row(c, today, days)
                    for days in [cheques.stale_days(current_org())]
                    for c in chunk
                ],
            }
        )


class ChequeDetailView(ChequeView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="cheques_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        cheque = _cheque(public_id)
        payments = cheque.payments.select_related("bill", "bill__organisation")
        return Response(
            {
                **cheque_row(cheque),
                "payments": [
                    {
                        "id": str(p.public_id),
                        "status": p.status,
                        "amount": _money(p.amount),
                        "discount": _money(p.discount),
                        "bill": {"id": str(p.bill.public_id), "number": p.bill.number},
                        "url": bill_url(p.bill),
                    }
                    for p in payments.order_by("pk")
                ],
            }
        )


def _pdf(content: bytes, name: str) -> HttpResponse:
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="{name}"'
    response["Cache-Control"] = "private, no-store"
    return response


class ChequePdfView(ChequeView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="cheques_pdf", responses={(200, "application/pdf"): bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse | Response:
        from .cheque_pdf import render_cheque_pdf

        cheque = _cheque(public_id)
        try:
            content = render_cheque_pdf(cheque)
        except LedgerError as error:
            return _refused(error)
        return _pdf(content, f"cheque-{cheque}.pdf")


def _cheques_of(ids: list[Any]) -> list[Cheque]:
    found = {c.public_id: c for c in Cheque.objects.filter(public_id__in=ids)}
    missing = [str(i) for i in ids if i not in found]
    if missing:
        raise serializers.ValidationError(
            {"cheques": [_("There's no cheque with the id %(id)s.") % {"id": missing[0]}]}
        )
    return [found[i] for i in ids]


class ChequePrintView(ChequeView):
    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="cheques_print",
        request=ChequeIdsSerializer,
        responses={(200, "application/pdf"): bytes},
    )
    def post(self, request: Request, org: Any) -> HttpResponse | Response:
        from .cheque_pdf import print_cheques

        incoming = ChequeIdsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        rows = _cheques_of(incoming.validated_data["cheques"])
        try:
            content = print_cheques(rows, request.user)
        except LedgerError as error:
            return _refused(error)
        return _pdf(content, f"cheques-{rows[0]}-{rows[-1]}.pdf")


class ChequeVoidView(ChequeView):
    @_action("cheques_void", BILLS_APPROVE, APPROVE, VoidReasonSerializer)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        _cheque(public_id)  # another organisation's cheque: 404 before anything else
        incoming = VoidReasonSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        return self.act(
            public_id,
            lambda c: cheques.void_cheque(
                c, request.user, reason=data["reason"], date=data["date"]
            ),
        )


class ChequeReprintView(ChequeView):
    @_action("cheques_reprint", BILLS_WRITE, WRITE, ChequeReprintSerializer)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        _cheque(public_id)
        incoming = ChequeReprintSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        reason = incoming.validated_data["reason"]
        return self.act(public_id, lambda c: cheques.reprint(c, request.user, reason=reason))


class ChequeStaleView(ChequeView):
    @_action("cheques_stale", BILLS_WRITE, WRITE)
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(
            public_id, lambda c: cheques.change_status(c, ChequeStatus.STALE, request.user)
        )


class ChequeMarkClearedView(ChequeView):
    @_action("cheques_mark_cleared", BILLS_WRITE, WRITE, ChequeIdsSerializer)
    def post(self, request: Request, org: Any) -> Response:
        from django.db import transaction

        incoming = ChequeIdsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        rows = _cheques_of(data["cheques"])
        try:
            with transaction.atomic():
                done = [
                    cheques.change_status(
                        c, ChequeStatus.CLEARED, request.user, cleared_on=data["cleared_on"]
                    )
                    for c in rows
                ]
        except LedgerError as error:
            return _refused(error)
        return Response({"results": [cheque_row(_cheque(c.public_id)) for c in done]})


class PositivePayView(ChequeView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="cheques_positive_pay",
        parameters=[
            OpenApiParameter("bank_account", OpenApiTypes.UUID),
            OpenApiParameter("preset", str),
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
        ],
        responses={(200, "text/csv"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any) -> HttpResponse | Response:
        query = request.query_params
        try:
            date_from = dt.date.fromisoformat(query.get("date_from") or "")
            date_to = dt.date.fromisoformat(query.get("date_to") or "")
        except ValueError:
            raise serializers.ValidationError(
                {"date_from": [_("Give the dates as YYYY-MM-DD.")]}
            ) from None
        bank = _bank(_uuid(query.get("bank_account")))
        try:
            made = positive_pay.export(
                bank, query.get("preset") or "generic", date_from, date_to, user=request.user
            )
        except LedgerError as error:
            return _refused(error)
        response = HttpResponse(made.content, content_type="text/csv")
        response["Content-Disposition"] = f'attachment; filename="{made.name}"'
        response["Cache-Control"] = "private, no-store"
        return response


# ---- settings ----------------------------------------------------------------------------------


def eft_settings_row(bank: Any) -> dict[str, Any]:
    row = originators.originator_for(bank)
    clearing = row.eft_clearing_account if row else None
    return {
        "bank_account": {"id": str(bank.public_id), "name": bank.display_name},
        "originator_id": _masked(row.originator_id if row else ""),
        "data_centre": row.data_centre if row else "",
        "short_name": row.short_name if row else "",
        "long_name": row.long_name if row else "",
        "return_institution": row.return_institution if row else "",
        "return_transit": row.return_transit if row else "",
        "return_account": _masked(row.return_account if row else ""),
        "transaction_code": row.transaction_code if row else "450",
        "eft_clearing_account": None
        if clearing is None
        else {"id": str(clearing.public_id), "name": clearing.display_name},
        "missing": originators.ready_for_eft(row),
    }


class EftSettingsView(APIView):
    queryset = BankAccount._base_manager.none()

    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="eft_settings_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(eft_settings_row(_bank_or_404(public_id)))

    @requires_permission(BILLS_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="eft_settings_update",
        request=EftSettingsSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        bank = _bank_or_404(public_id)  # looked up before the payload is checked
        incoming = EftSettingsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        for secret in ("originator_id", "return_account"):  # a masked value sent back: unchanged
            if str(values.get(secret, "")).startswith("••••"):
                values.pop(secret)
        try:
            originators.save_originator(bank, values, request.user)
        except LedgerError as error:
            return _refused(error)
        return Response(eft_settings_row(bank))


def _bank_or_404(public_id: Any) -> Any:
    found = BankAccount.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise NotFound(_("There's no bank account with this id in this organisation."))
    return found


def _supplier(public_id: Any) -> Any:
    found = Contact.objects.filter(public_id=public_id).first()
    if found is None:
        raise NotFound(_("There's no contact with this id in this organisation."))
    return found


def supplier_bank_row(contact: Any) -> dict[str, Any]:
    row = SupplierBankDetails.objects.filter(contact=contact).first()
    return {
        "supplier": {"id": str(contact.public_id), "name": contact.display_name},
        "institution": row.institution if row else "",
        "transit": row.transit if row else "",
        "account_number": row.masked if row else "",
        "eft_ready": row is not None,
    }


class SupplierBankDetailsView(APIView):
    queryset = Contact._base_manager.none()

    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="supplier_bank_details", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(supplier_bank_row(_supplier(public_id)))

    @requires_permission(BILLS_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="supplier_bank_details_update",
        request=SupplierBankSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any, public_id: Any) -> Response:
        contact = _supplier(public_id)
        incoming = SupplierBankSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        try:
            originators.save_supplier_bank(
                contact, data["institution"], data["transit"], data["account_number"], request.user
            )
        except LedgerError as error:
            return _refused(error)
        return Response(supplier_bank_row(contact))
