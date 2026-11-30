"""Supplier credits API (E-03-T07), under ``/api/v1/o/<org>/``. The bills' feature keys
(``accounting.bills.read`` / ``.write`` / ``.approve``) and permissions (``purchases.bills.view``
/ ``.write`` to enter, edit and apply credits; ``.approve`` to approve one — it posts — and to
record a refund — it posts to a bank account).

- ``GET supplier-credits`` — the list: ``status`` (one or comma-separated), ``supplier``, ``q``
  (the supplier's credit note number, reference, supplier name), ``page``; 50 a page, newest
  first, with ``counts`` per status;
- ``POST supplier-credits`` — a draft: ``supplier``, ``date``, ``supplier_reference`` (the
  supplier's credit note number), ``bill`` (the bill it credits, optional), ``reference``,
  ``tax_mode``, discount, ``notes``, ``lines`` (the bill's grid);
- ``GET`` / ``PATCH`` / ``DELETE supplier-credits/<id>`` — a credit with its applications and
  refunds; edit and delete drafts only (409 on a stale ``version``);
- ``GET supplier-credits/<id>/preview`` — the journal approval posts (Dr AP / Cr expense / Cr
  ITC);
- ``POST supplier-credits/<id>/approve`` — approve and post (E-03-T05);
- ``GET supplier-credits/<id>/bills`` — the supplier's bills it can be applied to (posted, owing
  money, oldest due first: the apply panel);
- ``POST supplier-credits/<id>/apply`` ``{date?, applications: [{bill, amount}]}`` — apply to one
  or more bills in one go (each ≤ the bill's open balance, the total ≤ what is left, E-03-T06);
- ``POST supplier-credits/<id>/refund`` ``{bank_account, date, amount, reference}`` — the
  supplier pays it back into a bank account (Dr bank / Cr AP).

Refusals: 400 ``{code, detail}`` with the ``purchases.supplier_credit.*`` code.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Count, Q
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
from numo9.documents.calculator import NONE
from numo9.documents.models import TaxMode
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import supplier_credits as service
from .api import (
    APPROVE,
    DISCOUNTS,
    PAGE_SIZE,
    READ,
    WRITE,
    BillLineSerializer,
    _money,
    _person,
    _refused,
    _resolve,
    _uuid,
    bill_url,
    line_row,
)
from .models import Bill, SupplierCredit, SupplierCreditLine, SupplierCreditStatus
from .permissions import BILLS_APPROVE, BILLS_VIEW, BILLS_WRITE


def credit_url(credit: SupplierCredit) -> str:
    return f"/o/{credit.organisation.public_id}/purchases/supplier-credits/{credit.public_id}"


def credit_row(credit: SupplierCredit) -> dict[str, Any]:
    return {
        "id": str(credit.public_id),
        "status": credit.status,
        "supplier": {"id": str(credit.contact.public_id), "name": credit.contact.display_name},
        "supplier_reference": credit.supplier_reference,
        "reference": credit.reference,
        "date": credit.date.isoformat(),
        "total": _money(credit.total),
        "amount_applied": _money(credit.amount_applied),
        "amount_refunded": _money(credit.amount_refunded),
        "remaining": _money(credit.remaining),
        "url": credit_url(credit),
    }


def _open_bill(bill: Bill) -> dict[str, Any]:
    return {
        "id": str(bill.public_id),
        "number": bill.number,
        "supplier_invoice_no": bill.supplier_invoice_no,
        "date": bill.date.isoformat(),
        "due_date": bill.due_date.isoformat() if bill.due_date else None,
        "total": _money(bill.total),
        "amount_due": _money(bill.amount_due),
        "url": bill_url(bill),
    }


def credit_detail(credit: SupplierCredit) -> dict[str, Any]:
    lines = credit.lines.select_related("account", "tax_code").order_by("position", "pk")
    applications = credit.applications.select_related("bill", "bill__organisation").order_by(
        "date", "pk"
    )
    refunds = credit.refunds.select_related("bank_account").order_by("date", "pk")
    org = credit.organisation.public_id
    return {
        **credit_row(credit),
        "bill": None if credit.bill is None else _open_bill(credit.bill),
        "currency": credit.currency,
        "tax_mode": credit.tax_mode,
        "discount_type": credit.discount_type,
        "discount_value": f"{credit.discount_value:.4f}",
        "notes": credit.notes,
        "subtotal": _money(credit.subtotal),
        "discount_total": _money(credit.discount_total),
        "tax_total": _money(credit.tax_total),
        "version": credit.version,
        "journal": None
        if credit.journal_entry is None
        else f"/o/{org}/accounting/journals/{credit.journal_entry.public_id}",
        "approved_at": credit.approved_at.isoformat() if credit.approved_at else None,
        "lines": [{k: v for k, v in line_row(line).items() if k != "po_line"} for line in lines],
        "applications": [
            {
                "id": str(a.public_id),
                "date": a.date.isoformat(),
                "amount": _money(a.amount),
                "bill": {"id": str(a.bill.public_id), "number": a.bill.number},
                "url": bill_url(a.bill),
            }
            for a in applications
        ],
        "refunds": [
            {
                "id": str(r.public_id),
                "date": r.date.isoformat(),
                "amount": _money(r.amount),
                "reference": r.reference,
                "bank_account": {
                    "id": str(r.bank_account.public_id),
                    "name": r.bank_account.display_name,
                },
                "journal": None
                if r.journal_entry_id is None or r.journal_entry is None
                else f"/o/{org}/accounting/journals/{r.journal_entry.public_id}",
            }
            for r in refunds
        ],
    }


def _credit(public_id: Any) -> SupplierCredit:
    found: SupplierCredit | None = (
        SupplierCredit.objects.select_related("contact", "organisation", "bill", "journal_entry")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no supplier credit with this id in this organisation."))
    return found


class SupplierCreditSerializer(serializers.Serializer[Any]):
    supplier = serializers.UUIDField()
    date = serializers.DateField()
    supplier_reference = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    bill = serializers.UUIDField(required=False, allow_null=True, default=None)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    tax_mode = serializers.ChoiceField(choices=TaxMode.choices, default=TaxMode.EXCLUSIVE)
    discount_type = serializers.ChoiceField(choices=DISCOUNTS, default=NONE)
    discount_value = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal("0"), default=Decimal("0")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = BillLineSerializer(many=True, max_length=500)  # type: ignore[call-arg]
    version = serializers.IntegerField(required=False, allow_null=True, default=None)


class SupplierCreditApplicationSerializer(serializers.Serializer[Any]):
    bill = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class SupplierCreditApplySerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False, allow_null=True, default=None)
    applications = SupplierCreditApplicationSerializer(many=True, min_length=1, max_length=200)  # type: ignore[call-arg]


class SupplierCreditRefundSerializer(serializers.Serializer[Any]):
    bank_account = serializers.UUIDField()
    date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)


HEADER = (
    "date",
    "supplier_reference",
    "reference",
    "tax_mode",
    "discount_type",
    "discount_value",
    "notes",
)


def _save(credit: SupplierCredit, values: dict[str, Any], records: dict[str, Any]) -> Any:
    credit.contact = records["supplier"]
    for field in HEADER:
        setattr(credit, field, values[field])
    credit.supplier_reference = " ".join(credit.supplier_reference.split())
    credit.bill = None
    if values.get("bill"):
        found = Bill.objects.filter(public_id=values["bill"], deleted_at__isnull=True).first()
        if found is None or found.contact_id != credit.contact.pk:
            raise serializers.ValidationError({"bill": [_("Choose one of this supplier's bills.")]})
        credit.bill = found
    if credit.pk:
        credit.version += 1
    credit.save()
    credit.lines.all().delete()
    for position, line in enumerate(records["lines"]):
        SupplierCreditLine(
            organisation=credit.organisation,
            document=credit,
            position=position,
            entered_unit=line.get("unit"),
            description=line["description"],
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            discount_type=line["discount_type"],
            discount_value=line["discount_value"],
            account=line["account"],
            tax_code=line["tax_code"],
            tracking=dict(line["tracking"] or {}),
        ).save()
    return service.recalculate(credit)


def _not_draft(code: str, detail: str) -> Response:
    return Response({"code": code, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _statuses(text: str | None) -> list[str]:
    wanted = [s.strip() for s in (text or "").split(",") if s.strip()]
    return [s for s in wanted if s in SupplierCreditStatus.values]


class CreditView(APIView):
    queryset = SupplierCredit._base_manager.none()


class SupplierCreditListView(CreditView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="supplier_credits_list",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("supplier", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        credits = SupplierCredit.objects.filter(deleted_at__isnull=True).select_related(
            "contact", "organisation"
        )
        counts = dict(
            credits.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
        )
        wanted = _statuses(query.get("status"))
        if wanted:
            credits = credits.filter(status__in=wanted)
        supplier = _uuid(query.get("supplier"))
        if supplier:
            credits = credits.filter(contact__public_id=supplier)
        text = (query.get("q") or "").strip()
        if text:
            credits = credits.filter(
                Q(supplier_reference__icontains=text)
                | Q(reference__icontains=text)
                | Q(contact__display_name__icontains=text)
            )
        page = shared.page_of(query.get("page"))
        total = credits.count()
        chunk = credits.order_by("-date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": {key: counts.get(key, 0) for key in SupplierCreditStatus.values},
                "results": [credit_row(c) for c in chunk],
            }
        )

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="supplier_credits_create",
        request=SupplierCreditSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = SupplierCreditSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        with transaction.atomic():
            draft = SupplierCredit(organisation=current_org(), created_by=_person(request.user))
            credit = _save(draft, values, records)
        return Response(credit_detail(_credit(credit.public_id)), status=status.HTTP_201_CREATED)


class SupplierCreditDetailView(CreditView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="supplier_credits_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(credit_detail(_credit(public_id)))

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="supplier_credits_update",
        request=SupplierCreditSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        if credit.status != SupplierCreditStatus.DRAFT:
            return _not_draft(
                "purchases.supplier_credit.not_editable",
                _("Only a draft supplier credit can be edited."),
            )
        incoming = SupplierCreditSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        if values.get("version") is not None and values["version"] != credit.version:
            return Response(
                {
                    "code": "purchases.supplier_credit.stale",
                    "detail": _(
                        "Someone else saved this supplier credit: reload it to see their changes."
                    ),
                    "version": credit.version,
                },
                status=status.HTTP_409_CONFLICT,
            )
        records = _resolve(values)
        with transaction.atomic():
            locked = SupplierCredit._base_manager.select_for_update().get(pk=credit.pk)
            _save(locked, values, records)
        return Response(credit_detail(_credit(public_id)))

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="supplier_credits_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        if credit.status != SupplierCreditStatus.DRAFT:
            return _not_draft(
                "purchases.supplier_credit.not_deletable",
                _("Only a draft supplier credit can be deleted."),
            )
        credit.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SupplierCreditPreviewView(CreditView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="supplier_credits_preview", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import LedgerError

        try:
            shown = service.supplier_credit_preview(_credit(public_id))
        except LedgerError as error:
            return Response(
                {"journal": {"lines": [], "complete": False, "problem": " ".join(error.messages)}}
            )
        return Response(
            {
                "total": _money(shown.result.total),
                "journal": {
                    "lines": [
                        {
                            "account": getattr(line.account, "code", ""),
                            "name": getattr(line.account, "name", ""),
                            "debit": _money(line.debit),
                            "credit": _money(line.credit),
                            "description": line.description,
                        }
                        for line in shown.lines
                    ],
                    "complete": shown.complete,
                },
            }
        )


class SupplierCreditApproveView(CreditView):
    @requires_permission(BILLS_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="supplier_credits_approve", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        try:
            service.approve(_credit(public_id), request.user)
        except service.SupplierCreditRefused as error:
            return _refused(error)
        return Response(credit_detail(_credit(public_id)))


class SupplierCreditBillsView(CreditView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="supplier_credits_bills", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        return Response(
            {
                "remaining": _money(credit.remaining),
                "results": [_open_bill(b) for b in service.open_bills(credit)],
            }
        )


class SupplierCreditApplyView(CreditView):
    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="supplier_credits_apply",
        request=SupplierCreditApplySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        credit = _credit(public_id)
        incoming = SupplierCreditApplySerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        wanted = [row["bill"] for row in data["applications"]]
        bills = {b.public_id: b for b in Bill.objects.filter(public_id__in=wanted)}
        missing = [str(w) for w in wanted if w not in bills]
        if missing:
            raise serializers.ValidationError(
                {"applications": [_("There's no bill with the id %(id)s.") % {"id": missing[0]}]}
            )
        plan = [(bills[row["bill"]], row["amount"]) for row in data["applications"]]
        try:
            service.apply_to_bills(credit, plan, request.user, date=data.get("date"))
        except service.SupplierCreditRefused as error:
            return _refused(error)
        return Response(credit_detail(_credit(public_id)))


class SupplierCreditRefundView(CreditView):
    @requires_permission(BILLS_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="supplier_credits_refund",
        request=SupplierCreditRefundSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.banking.models import BankAccount

        credit = _credit(public_id)
        incoming = SupplierCreditRefundSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        bank = BankAccount.objects.filter(public_id=data["bank_account"]).first()
        if bank is None:
            raise serializers.ValidationError(
                {"bank_account": [_("That bank account doesn't exist.")]}
            )
        try:
            service.refund(
                credit,
                bank,
                data["date"],
                data["amount"],
                request.user,
                reference=data["reference"],
            )
        except service.SupplierCreditRefused as error:
            return _refused(error)
        return Response(credit_detail(_credit(public_id)))
