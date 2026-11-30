"""Credit notes API (D-06-T08), under ``/api/v1/o/<org>/``. Feature keys
``accounting.credit_notes.read`` / ``.write`` (Accounting: never a separate product, gap-06);
permissions ``sales.invoices.view`` / ``.write`` to see, enter, edit and apply credit notes, and
``sales.invoices.approve`` to approve one (it posts) and to refund one (it posts to a bank).

- ``GET credit-notes`` — the list: ``status`` (one or comma-separated), ``customer``, ``invoice``
  (the credit notes of an invoice), ``q`` (number, reference, customer name, total), ``page``;
  50 a page, newest first, with ``counts`` per status (the invoices list's Credit notes tab
  shows ``count``);
- ``POST credit-notes`` — a draft from scratch: ``customer``, ``date``, ``invoice`` (the invoice
  it credits, optional), ``reference``, ``tax_mode``, ship-to, discount, ``notes``, ``lines`` (the
  invoice grid); the figures are the server's;
- ``POST credit-notes/from-invoice`` ``{invoice, date?}`` — "Credit this invoice": a draft
  copying the invoice's current revision (D-06-T02), 201;
- ``GET`` / ``PATCH`` / ``DELETE credit-notes/<id>`` — a credit note with its applications and
  refunds; drafts are edited (409 on a stale ``version``) and deleted (soft);
- ``GET credit-notes/<id>/preview`` — the journal approval posts (Dr revenue, Dr each tax
  account, Cr AR) and the period ribbon of its date (AR lock, GST/HST period, filed or not);
- ``POST credit-notes/<id>/approve`` ``{late_adjustment?}`` — approve and post (D-06-T03); a
  date in a filed tax period is refused unless ``late_adjustment`` (D-06-T06);
- ``GET credit-notes/<id>/invoices`` — the customer's open invoices in its currency (the apply
  panel), each with what it still owes, and what the credit note has left;
- ``POST credit-notes/<id>/apply`` ``{date?, applications: [{invoice, amount}]}`` — apply to one
  or more invoices in one go (each ≤ the invoice's open balance, the total ≤ what is left,
  D-06-T04); all or nothing;
- ``POST credit-notes/<id>/refund`` ``{bank_account, date, amount, reference}`` — pay it back to
  the customer from a bank account (Dr AR / Cr bank, D-06-T05);
- ``GET credit-notes/<id>/pdf`` — the PDF (D-06-T07).

Refusals: ``400 {code, detail, params?}`` with the ``sales.credit_note.*`` code (a lock refused by
the posting engine keeps its own code). An organisation whose package doesn't include credit notes
gets the explicit ``402 entitlement.feature_not_in_package`` naming the feature, the product and
the packages with it — in place, never a redirect (gap-14).
"""

from __future__ import annotations

import contextlib
from decimal import Decimal
from typing import Any, cast

from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.documents.calculator import NONE
from numo9.documents.models import TaxMode
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import credit_notes as service
from .invoices_api import (
    DISCOUNTS,
    PAGE_SIZE,
    InvoiceLineSerializer,
    _money,
    _person,
    _refused,
    _resolve,
    _uuid,
    invoice_url,
    line_row,
    period_ribbon,
)
from .models import CreditNote, CreditNoteLine, CreditNoteStatus, Invoice
from .permissions import INVOICES_APPROVE, INVOICES_VIEW, INVOICES_WRITE

READ = "accounting.credit_notes.read"
WRITE = "accounting.credit_notes.write"


def credit_note_url(note: CreditNote) -> str:
    return f"/o/{note.organisation.public_id}/sales/credit-notes/{note.public_id}"


def credit_note_row(note: CreditNote) -> dict[str, Any]:
    return {
        "id": str(note.public_id),
        "number": note.number,
        "status": note.status,
        "status_label": str(CreditNoteStatus(note.status).label),
        "customer": {"id": str(note.contact.public_id), "name": note.contact.display_name},
        "invoice": None
        if note.invoice is None
        else {
            "id": str(note.invoice.public_id),
            "number": note.invoice.number,
            "url": invoice_url(note.invoice),
        },
        "reference": note.reference,
        "date": note.date.isoformat(),
        "currency": note.currency,
        "total": _money(note.total),
        "amount_applied": _money(note.amount_applied),
        "amount_refunded": _money(note.amount_refunded),
        "remaining": _money(note.remaining),
        "url": credit_note_url(note),
    }


def _open_invoice(invoice: Invoice) -> dict[str, Any]:
    from .allocations import open_balance

    return {
        "id": str(invoice.public_id),
        "number": invoice.number,
        "reference": invoice.reference,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total": _money(invoice.total),
        "amount_due": _money(open_balance(invoice)),
        "url": invoice_url(invoice),
    }


def _journal_url(note: CreditNote, entry: Any) -> str | None:
    if entry is None:
        return None
    return f"/o/{note.organisation.public_id}/accounting/journals/{entry.public_id}"


def credit_note_detail(note: CreditNote) -> dict[str, Any]:
    lines = note.lines.select_related("account", "tax_code", "item").order_by("position", "pk")
    applications = note.applications.select_related("invoice", "invoice__organisation").order_by(
        "date", "pk"
    )
    refunds = note.refunds.select_related("bank_account", "journal_entry").order_by("date", "pk")
    org = note.organisation.public_id
    return {
        **credit_note_row(note),
        "tax_mode": note.tax_mode,
        "ship_to_country": note.ship_to_country,
        "ship_to_province": note.ship_to_province,
        "discount_type": note.discount_type,
        "discount_value": f"{note.discount_value:.4f}",
        "notes": note.notes,
        "subtotal": _money(note.subtotal),
        "discount_total": _money(note.discount_total),
        "tax_total": _money(note.tax_total),
        "version": note.version,
        "journal": _journal_url(note, note.journal_entry),
        "approved_at": note.approved_at.isoformat() if note.approved_at else None,
        "approved_by": note.approved_by.get_full_name() if note.approved_by else "",
        "pdf": f"/api/v1/o/{org}/credit-notes/{note.public_id}/pdf",
        "lines": [line_row(cast(Any, line)) for line in lines],  # the shared grid's line
        "applications": [
            {
                "id": str(a.public_id),
                "date": a.date.isoformat(),
                "amount": _money(a.amount),
                "invoice": {"id": str(a.invoice.public_id), "number": a.invoice.number},
                "removed": a.reversed_at is not None,
                "url": invoice_url(a.invoice),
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
                "journal": _journal_url(note, r.journal_entry),
            }
            for r in refunds
        ],
    }


def _note(public_id: Any) -> CreditNote:
    found: CreditNote | None = (
        CreditNote.objects.select_related(
            "contact", "organisation", "invoice", "journal_entry", "approved_by"
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no credit note with this id in this organisation."))
    return found


class CreditNoteSerializer(serializers.Serializer[Any]):
    customer = serializers.UUIDField()
    date = serializers.DateField()
    invoice = serializers.UUIDField(required=False, allow_null=True, default=None)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    tax_mode = serializers.ChoiceField(choices=TaxMode.choices, default=TaxMode.EXCLUSIVE)
    ship_to_country = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=2
    )
    ship_to_province = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=2
    )
    discount_type = serializers.ChoiceField(choices=DISCOUNTS, default=NONE)
    discount_value = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal("0"), default=Decimal("0")
    )
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    lines = InvoiceLineSerializer(many=True, max_length=500)  # type: ignore[call-arg]
    version = serializers.IntegerField(required=False, allow_null=True, default=None)


class FromInvoiceSerializer(serializers.Serializer[Any]):
    invoice = serializers.UUIDField()
    date = serializers.DateField(required=False, allow_null=True, default=None)


class ApproveSerializer(serializers.Serializer[Any]):
    late_adjustment = serializers.BooleanField(required=False, default=False)


class ApplicationSerializer(serializers.Serializer[Any]):
    invoice = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)


class ApplySerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False, allow_null=True, default=None)
    applications = ApplicationSerializer(many=True, min_length=1, max_length=200)  # type: ignore[call-arg]


class RefundSerializer(serializers.Serializer[Any]):
    bank_account = serializers.UUIDField()
    date = serializers.DateField()
    amount = serializers.DecimalField(max_digits=18, decimal_places=2)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)


HEADER = (
    "date",
    "reference",
    "tax_mode",
    "ship_to_country",
    "ship_to_province",
    "discount_type",
    "discount_value",
    "notes",
)


def _save(note: CreditNote, values: dict[str, Any], records: dict[str, Any]) -> CreditNote:
    note.contact = records["customer"]
    for field in HEADER:
        setattr(note, field, values[field])
    note.invoice = None
    if values.get("invoice"):
        found = Invoice.objects.filter(public_id=values["invoice"], deleted_at__isnull=True).first()
        if found is None or found.contact_id != note.contact.pk:
            raise serializers.ValidationError(
                {"invoice": [_("Choose one of this customer's invoices.")]}
            )
        note.invoice = found
        note.currency = found.currency
    if note.pk:
        note.version += 1
    note.save()
    note.lines.all().delete()
    for position, line in enumerate(records["lines"]):
        CreditNoteLine(
            organisation=note.organisation,
            document=note,
            position=position,
            item=line["item"],
            entered_unit=line.get("unit"),
            description=line["description"],
            quantity=line["quantity"],
            unit_price=line["unit_price"],
            discount_type=line["discount_type"],
            discount_value=line["discount_value"],
            account=line["account"],
            tax_code=line["tax_code"],
            tax_overridden=line["tax_overridden"],
            tracking=dict(line["tracking"] or {}),
        ).save()
    return service.recalculate(note)


def _bad(code: str, detail: str) -> Response:
    return Response({"code": code, "detail": detail}, status=status.HTTP_400_BAD_REQUEST)


def _statuses(text: str | None) -> list[str]:
    wanted = [s.strip() for s in (text or "").split(",") if s.strip()]
    return [s for s in wanted if s in CreditNoteStatus.values]


class CreditNoteView(APIView):
    queryset = CreditNote._base_manager.none()


class CreditNoteListView(CreditNoteView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="credit_notes_list",
        parameters=[
            OpenApiParameter("status", str),
            OpenApiParameter("customer", OpenApiTypes.UUID),
            OpenApiParameter("invoice", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("page", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        query = request.query_params
        notes = CreditNote.objects.filter(deleted_at__isnull=True).select_related(
            "contact", "organisation", "invoice"
        )
        counts = dict(
            notes.values_list("status").annotate(n=Count("pk")).values_list("status", "n")
        )
        wanted = _statuses(query.get("status"))
        if wanted:
            notes = notes.filter(status__in=wanted)
        customer = _uuid(query.get("customer"))
        if customer:
            notes = notes.filter(contact__public_id=customer)
        invoice = _uuid(query.get("invoice"))
        if invoice:
            notes = notes.filter(invoice__public_id=invoice)
        text = (query.get("q") or "").strip()
        if text:
            match = (
                Q(number__icontains=text)
                | Q(reference__icontains=text)
                | Q(contact__display_name__icontains=text)
            )
            with contextlib.suppress(ArithmeticError):
                match |= Q(total=Decimal(text.replace(",", "").replace("$", "")))
            notes = notes.filter(match)
        raw = str(query.get("page") or "1")
        page = int(raw) if raw.isdigit() and int(raw) > 0 else 1
        total = notes.count()
        chunk = notes.order_by("-date", "-pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": {key: counts.get(key, 0) for key in CreditNoteStatus.values},
                "results": [credit_note_row(n) for n in chunk],
            }
        )

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_create",
        request=CreditNoteSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = CreditNoteSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        with transaction.atomic():
            draft = CreditNote(organisation=current_org(), created_by=_person(request.user))
            note = _save(draft, values, records)
        return Response(credit_note_detail(_note(note.public_id)), status=status.HTTP_201_CREATED)


class CreditNoteFromInvoiceView(CreditNoteView):
    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_from_invoice",
        request=FromInvoiceSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = FromInvoiceSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        invoice = Invoice.objects.filter(public_id=data["invoice"], deleted_at__isnull=True).first()
        if invoice is None:
            raise NotFound(_("There's no invoice with this id in this organisation."))
        try:
            note = service.credit_invoice(invoice, request.user, date=data.get("date"))
        except service.CreditNoteRefused as error:
            return _refused(error)
        return Response(credit_note_detail(_note(note.public_id)), status=status.HTTP_201_CREATED)


class CreditNoteDetailView(CreditNoteView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="credit_notes_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(credit_note_detail(_note(public_id)))

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_update",
        request=CreditNoteSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        note = _note(public_id)
        if note.status != CreditNoteStatus.DRAFT:
            return _bad(
                "sales.credit_note.not_editable",
                _("Only a draft credit note can be edited: apply or refund an approved one."),
            )
        incoming = CreditNoteSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        if values.get("version") is not None and values["version"] != note.version:
            return Response(
                {
                    "code": "sales.credit_note.stale",
                    "detail": _(
                        "Someone else saved this credit note: reload it to see their changes."
                    ),
                    "version": note.version,
                },
                status=status.HTTP_409_CONFLICT,
            )
        records = _resolve(values)
        with transaction.atomic():
            locked = CreditNote._base_manager.select_for_update().get(pk=note.pk)
            _save(locked, values, records)
        return Response(credit_note_detail(_note(public_id)))

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="credit_notes_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        note = _note(public_id)
        if note.status != CreditNoteStatus.DRAFT:
            return _bad(
                "sales.credit_note.not_deletable",
                _("Only a draft credit note can be deleted."),
            )
        note.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _journal_lines(lines: Any) -> list[dict[str, Any]]:
    return [
        {
            "account": getattr(line.account, "code", ""),
            "name": getattr(line.account, "name", ""),
            "debit": _money(line.debit),
            "credit": _money(line.credit),
            "description": line.description,
        }
        for line in lines
    ]


class CreditNotePreviewView(CreditNoteView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="credit_notes_preview", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        note = _note(public_id)
        journal: dict[str, Any]
        if note.journal_entry is not None:  # posted: what was posted
            rows = note.journal_entry.lines.select_related("account").order_by("line_no")
            journal = {"posted": True, "complete": True, "lines": _journal_lines(rows)}
        else:
            try:
                shown = service.credit_note_preview(note)
                journal = {
                    "posted": False,
                    "complete": shown.complete,
                    "lines": _journal_lines(shown.lines),
                }
            except LedgerError as error:
                journal = {
                    "posted": False,
                    "complete": False,
                    "lines": [],
                    "problem": " ".join(str(m) for m in error.messages),
                }
        # The ribbon reads only the document's organisation and date: the invoice's rule.
        return Response(
            {"journal": journal, "period": period_ribbon(cast(Any, note), request.user)}
        )


class CreditNoteApproveView(CreditNoteView):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_approve",
        request=ApproveSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        incoming = ApproveSerializer(data=request.data if isinstance(request.data, dict) else {})
        incoming.is_valid(raise_exception=True)
        try:
            service.approve(
                _note(public_id),
                request.user,
                late_adjustment=incoming.validated_data["late_adjustment"],
            )
        except LedgerError as error:
            return _refused(error)
        return Response(credit_note_detail(_note(public_id)))


class CreditNoteInvoicesView(CreditNoteView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="credit_notes_invoices", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .allocations import open_invoices

        note = _note(public_id)
        rows = [i for i in open_invoices(note.contact) if i.currency == note.currency]
        return Response(
            {
                "remaining": _money(note.remaining),
                "usable": note.status in service.USABLE,
                "results": [_open_invoice(i) for i in rows],
            }
        )


class CreditNoteApplyView(CreditNoteView):
    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_apply",
        request=ApplySerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        note = _note(public_id)
        incoming = ApplySerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        wanted = [row["invoice"] for row in data["applications"]]
        found = {
            i.public_id: i
            for i in Invoice.objects.filter(public_id__in=wanted, deleted_at__isnull=True)
        }
        missing = [str(w) for w in wanted if w not in found]
        if missing:
            raise serializers.ValidationError(
                {"applications": [_("There's no invoice with the id %(id)s.") % {"id": missing[0]}]}
            )
        plan = [(found[row["invoice"]], row["amount"]) for row in data["applications"]]
        try:
            service.apply_credit_note(note, plan, request.user, date=data.get("date"))
        except LedgerError as error:
            return _refused(error)
        return Response(credit_note_detail(_note(public_id)))


class CreditNoteRefundView(CreditNoteView):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="credit_notes_refund",
        request=RefundSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.banking.models import BankAccount

        note = _note(public_id)
        incoming = RefundSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = incoming.validated_data
        bank = BankAccount.objects.filter(public_id=data["bank_account"]).first()
        if bank is None:
            raise serializers.ValidationError(
                {"bank_account": [_("That bank account doesn't exist.")]}
            )
        try:
            service.refund_credit_note(
                note,
                bank,
                data["date"],
                data["amount"],
                request.user,
                reference=data["reference"],
            )
        except LedgerError as error:
            return _refused(error)
        return Response(credit_note_detail(_note(public_id)))


class CreditNotePdfView(CreditNoteView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="credit_notes_pdf", responses={(200, "application/pdf"): bytes})
    def get(self, request: Request, org: Any, public_id: Any) -> HttpResponse | Response:
        from .pdf import render_credit_note_pdf

        note = _note(public_id)
        try:
            data = render_credit_note_pdf(note)
        except LedgerError as error:
            return _refused(error)
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = (
            f'inline; filename="credit-note-{note.number or "draft"}.pdf"'
        )
        return response
