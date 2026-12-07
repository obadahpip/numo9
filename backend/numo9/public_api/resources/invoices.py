"""Invoices (W-01-T15, D-03a / D-03b): list, read, create drafts, change, approve, void and
revise — through the web app's sales services.

- ``GET /invoices`` (status, contact_id, updated_since) and ``GET /invoices/{id}`` with
  ``ETag: "v<version>"`` — the invoice's revision-aware version (D-03b-T06);
- ``POST /invoices`` — a draft (``numo9.sales.invoices_api._resolve`` / ``_save``: the server
  computes every figure);
- ``PATCH /invoices/{id}`` — a **draft** is edited in place (a full body as on create);
  a **posted** invoice is never mutated: the change becomes **revision n + 1** (``101`` →
  ``101-1``) through ``numo9.sales.revise.revise`` — reversal of the current journal and a new
  posting, ADR-0006 — and needs ``reason`` and ``If-Match``;
- ``GET /invoices/{id}/revisions`` and ``POST /invoices/{id}/revisions`` — the revision history
  and an explicit revision (same body as the web app's revision editor);
- ``POST /invoices/{id}/approve`` (approve and post, or route to approval under the A-03 limits)
  and ``POST /invoices/{id}/void``.

**Concurrency.** ``If-Match`` carries the ETag read (``"v7"``): a stale one → **412**
``precondition_failed`` with the current ``etag`` (a revision racing another one ends the same
way); a revision without it → **428** ``precondition_required``. Refusals of the posting rules
keep the services' codes (``sales.invoice.locked``, ``sales.revision.not_revisable``…).
"""

from __future__ import annotations

import re
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.ledger.models import LedgerError
from numo9.rbac.drf import requires_permission
from numo9.sales.invoices_api import InvoiceSerializer as InternalInvoiceIn
from numo9.sales.invoices_api import _attach, _resolve, _save
from numo9.sales.models import Invoice, InvoiceRevision, InvoiceStatus
from numo9.sales.permissions import INVOICES_APPROVE, INVOICES_VIEW, INVOICES_WRITE
from numo9.sales.revisions_api import RevisionSerializer, build_draft
from numo9.tenancy.context import current_org

from ..errors import PRECONDITION_FAILED, PRECONDITION_REQUIRED, catalogue_error, problem_response
from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, one, page_of

READ = "accounting.sales_invoices.read"
WRITE = "accounting.sales_invoices.write"
APPROVE = "accounting.sales_invoices.approve"
SCOPES = {"GET": "accounting:read", "POST": "accounting:write", "PATCH": "accounting:write"}
POSTED = {
    InvoiceStatus.APPROVED,
    InvoiceStatus.SENT,
    InvoiceStatus.PARTIALLY_PAID,
    InvoiceStatus.PAID,
}
FILTERS = Filters(
    statuses={value: Q(status=value) for value in InvoiceStatus.values},
    contact="contact__public_id",
)


class InvoiceLineSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    position = serializers.IntegerField()
    item_id = serializers.UUIDField(allow_null=True)
    description = serializers.CharField(allow_blank=True)
    quantity = serializers.CharField()
    unit_price = serializers.CharField()
    discount_type = serializers.CharField()
    discount_value = serializers.CharField()
    account_id = serializers.UUIDField(allow_null=True)
    tax_code = serializers.CharField(allow_blank=True)
    tracking = serializers.DictField(child=serializers.CharField())
    net = serializers.CharField()
    tax_amount = serializers.CharField()
    amount = serializers.CharField()


class InvoiceSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    number = serializers.CharField(allow_blank=True)
    number_display = serializers.CharField(allow_blank=True, help_text="With the revision: 101-1")
    revision = serializers.IntegerField(allow_null=True)
    status = serializers.ChoiceField(choices=InvoiceStatus.choices)
    contact_id = serializers.UUIDField()
    contact_name = serializers.CharField()
    reference = serializers.CharField(allow_blank=True)
    date = serializers.DateField()
    due_date = serializers.DateField(allow_null=True)
    currency = serializers.CharField()
    exchange_rate = serializers.CharField()
    tax_mode = serializers.CharField()
    subtotal = serializers.CharField()
    discount_total = serializers.CharField()
    tax_total = serializers.CharField()
    total = serializers.CharField()
    amount_paid = serializers.CharField()
    amount_due = serializers.CharField()
    version = serializers.IntegerField()
    approved_at = serializers.DateTimeField(allow_null=True)
    voided_at = serializers.DateTimeField(allow_null=True)
    lines = InvoiceLineSerializer(many=True)
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()


class RevisionRowSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    revision = serializers.IntegerField()
    number_display = serializers.CharField()
    current = serializers.BooleanField()
    total = serializers.CharField()
    tax_total = serializers.CharField()
    reason = serializers.CharField(allow_blank=True)
    created_at = serializers.DateTimeField()
    superseded_at = serializers.DateTimeField(allow_null=True)


class RevisionListSerializer(serializers.Serializer[Any]):
    invoice_id = serializers.UUIDField()
    version = serializers.IntegerField()
    revisions = RevisionRowSerializer(many=True)


class RevisionCreatedSerializer(serializers.Serializer[Any]):
    revision = RevisionRowSerializer()
    invoice = InvoiceSerializer()


class InvoiceInSerializer(InternalInvoiceIn):
    """A draft invoice: customer, dates, lines (items, accounts, tax codes by id)."""


class InvoiceChangeSerializer(RevisionSerializer):
    """A change: for a draft the full invoice body; for a posted invoice the revision body —
    ``reason`` required, every other field optional (left out = kept)."""

    reason = serializers.CharField(allow_blank=True, max_length=500, required=False, default="")


class VoidSerializer(serializers.Serializer[Any]):
    date = serializers.DateField(required=False, allow_null=True)
    reason = serializers.CharField(required=False, allow_blank=True, default="")


def _uuid(obj: Any) -> str | None:
    return str(obj.public_id) if obj is not None else None


def line_body(line: Any) -> dict[str, Any]:
    return {
        "id": str(line.public_id),
        "position": line.position,
        "item_id": _uuid(line.item),
        "description": line.description,
        "quantity": f"{line.quantity:.4f}",
        "unit_price": f"{line.unit_price:.4f}",
        "discount_type": line.discount_type,
        "discount_value": f"{line.discount_value:.4f}",
        "account_id": _uuid(line.account),
        "tax_code": line.tax_code.code if line.tax_code is not None else "",
        "tracking": dict(line.tracking or {}),
        "net": money(line.net),
        "tax_amount": money(line.tax_amount),
        "amount": money(line.amount),
    }


def invoice_body(invoice: Invoice) -> dict[str, Any]:
    revision = invoice.current_revision if invoice.current_revision_id else None
    lines = invoice.lines.select_related("account", "tax_code", "item").order_by("position", "pk")
    return {
        "id": str(invoice.public_id),
        "number": invoice.number,
        "number_display": (revision.number_display if revision else "") or invoice.number,
        "revision": revision.revision if revision else None,
        "status": invoice.status,
        "contact_id": str(invoice.contact.public_id),
        "contact_name": invoice.contact.display_name,
        "reference": invoice.reference,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "currency": invoice.currency,
        "exchange_rate": str(invoice.exchange_rate),
        "tax_mode": invoice.tax_mode,
        "subtotal": money(invoice.subtotal),
        "discount_total": money(invoice.discount_total),
        "tax_total": money(invoice.tax_total),
        "total": money(invoice.total),
        "amount_paid": money(invoice.amount_paid),
        "amount_due": money(invoice.total - invoice.amount_paid),
        "version": invoice.version,
        "approved_at": invoice.approved_at.isoformat() if invoice.approved_at else None,
        "voided_at": invoice.voided_at.isoformat() if invoice.voided_at else None,
        "lines": [line_body(line) for line in lines],
        "created_at": invoice.created_at.isoformat(),
        "updated_at": invoice.updated_at.isoformat(),
    }


def revision_body(revision: InvoiceRevision, current_id: int | None) -> dict[str, Any]:
    return {
        "id": str(revision.public_id),
        "revision": revision.revision,
        "number_display": revision.number_display or revision.invoice.number,
        "current": revision.pk == current_id,
        "total": money(revision.total),
        "tax_total": money(revision.tax_total),
        "reason": revision.reason,
        "created_at": revision.created_at.isoformat(),
        "superseded_at": revision.superseded_at.isoformat() if revision.superseded_at else None,
    }


def etag(invoice: Invoice) -> str:
    return f'"v{invoice.version}"'


def _rows() -> QuerySet[Invoice]:
    return Invoice.objects.filter(deleted_at__isnull=True).select_related(
        "contact", "current_revision"
    )


def _respond(invoice: Invoice, status: int = 200, body: dict[str, Any] | None = None) -> Response:
    fresh = one(_rows(), invoice.public_id)
    response = Response(body if body is not None else invoice_body(fresh), status=status)
    response["ETag"] = etag(fresh)
    return response


def _if_match_version(request: Request, invoice: Invoice, required: bool) -> int:
    """The version the client read (If-Match ``"v7"``); 412 when stale, 428 when required."""
    header = (request.headers.get("If-Match") or "").strip()
    if not header:
        if required:
            raise catalogue_error(PRECONDITION_REQUIRED)
        return invoice.version
    if header == "*":
        return invoice.version
    tags = [t.strip() for t in header.split(",")]
    for tag in tags:
        found = re.fullmatch(r'(?:W/)?"v(\d+)"', tag)
        if found and int(found.group(1)) == invoice.version:
            return invoice.version
    error = catalogue_error(PRECONDITION_FAILED)
    error.extra = {"etag": etag(invoice)}
    raise error


def _refusal(request: Request, error: Exception) -> Response:
    """A service refusal as problem+json (its own code kept)."""
    from numo9.sales.revise import RevisionConflict

    if isinstance(error, RevisionConflict):
        raise catalogue_error(PRECONDITION_FAILED)
    if isinstance(error, DjangoValidationError) and not isinstance(error, LedgerError):
        raise drf_errors(error)
    messages = getattr(error, "messages", None) or [str(error)]
    code = getattr(error, "code", None) or "sales.invoice.refused"
    status = int(getattr(error, "status_code", 0) or (409 if code == "lock.violation" else 400))
    return problem_response(status, code, " ".join(str(m) for m in messages), request)


class InvoiceList(PublicAPIView):
    queryset = Invoice._base_manager.none()
    required_scope = SCOPES

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_list",
        summary="Invoices at their current revision",
        parameters=list_parameters(list(InvoiceStatus.values), contact=True),
        responses={200: page_of(InvoiceSerializer, "Invoice")},
        tags=["Invoices"],
    )
    def get(self, request: Request) -> Response:
        return paginate(request, _rows(), invoice_body, FILTERS)

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_create",
        summary="Create a draft invoice",
        request=InvoiceInSerializer,
        responses={201: InvoiceSerializer},
        tags=["Invoices"],
    )
    def post(self, request: Request) -> Response:
        incoming = InvoiceInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        try:
            with transaction.atomic():
                draft = Invoice(
                    organisation=current_org(), created_by=self.require_principal().user
                )
                invoice = _save(draft, values, records)
                _attach(invoice, values["attachments"], request.user)
        except DjangoValidationError as error:
            raise drf_errors(error) from None
        return _respond(invoice, 201)


class InvoiceDetail(PublicAPIView):
    queryset = Invoice._base_manager.none()
    required_scope = SCOPES

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_get",
        summary="One invoice at its current revision",
        responses={200: InvoiceSerializer},
        tags=["Invoices"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        return _respond(one(_rows(), public_id))

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_update",
        summary="Change a draft, or revise a posted invoice (101 → 101-1; reason + If-Match)",
        request=InvoiceChangeSerializer,
        responses={200: InvoiceSerializer},
        parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER)],
        tags=["Invoices"],
    )
    def patch(self, request: Request, public_id: Any) -> Response:
        invoice = one(_rows(), public_id)
        if invoice.status in POSTED:
            return revise_invoice(self, request, invoice, status=200)
        if invoice.status != InvoiceStatus.DRAFT:
            return problem_response(
                409,
                "sales.invoice.not_editable",
                _("Only a draft invoice can be edited: revise or void a posted invoice."),
                request,
            )
        _if_match_version(request, invoice, required=False)
        incoming = InvoiceInSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        with transaction.atomic():
            locked = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
            _if_match_version(request, locked, required=False)
            saved = _save(locked, values, records)
            _attach(saved, values["attachments"], request.user)
        return _respond(saved)


def revise_invoice(
    view: PublicAPIView, request: Request, invoice: Invoice, status: int
) -> Response:
    """Revision n + 1 of a posted invoice (D-03b ``revise``); 412 / 428 for If-Match. Saving a
    revision posts journals, so it needs the approve permission and feature, as in the web app."""
    from numo9.catalogue.drf import require_feature
    from numo9.sales.revise import revise

    require_feature(APPROVE)
    principal = view.require_principal()
    if principal.delegated:
        from ..permissions_drf import PublicApiPermission

        PublicApiPermission().check_delegated(principal, INVOICES_APPROVE.key)
    version = _if_match_version(request, invoice, required=True)
    incoming = RevisionSerializer(data=request.data)
    incoming.is_valid(raise_exception=True)
    values = dict(incoming.validated_data)
    try:
        draft = build_draft(invoice, values, version)
        revision = revise(
            invoice, draft, principal.user, late_adjustment=bool(values.get("late_adjustment"))
        )
    except (LedgerError, DjangoValidationError) as error:
        return _refusal(request, error)
    saved = one(_rows(), invoice.public_id)
    if status == 201:
        row = InvoiceRevision.objects.select_related("invoice").get(pk=revision.pk)
        body = {
            "revision": revision_body(row, saved.current_revision_id),
            "invoice": invoice_body(saved),
        }
        return _respond(saved, 201, body)
    return _respond(saved)


class InvoiceRevisions(PublicAPIView):
    queryset = Invoice._base_manager.none()
    required_scope = {"GET": "accounting:read", "POST": "accounting:write"}

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_revisions_list",
        summary="The invoice's revisions, newest first",
        responses={200: RevisionListSerializer},
        tags=["Invoices"],
    )
    def get(self, request: Request, public_id: Any) -> Response:
        invoice = one(_rows(), public_id)
        rows = InvoiceRevision.objects.filter(invoice=invoice).select_related("invoice")
        body = {
            "invoice_id": str(invoice.public_id),
            "version": invoice.version,
            "revisions": [
                revision_body(r, invoice.current_revision_id) for r in rows.order_by("-revision")
            ],
        }
        return _respond(invoice, body=body)

    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_revisions_create",
        summary="Revise a posted invoice: revision n + 1 (reason + If-Match)",
        request=RevisionSerializer,
        responses={201: RevisionCreatedSerializer},
        parameters=[OpenApiParameter("If-Match", str, location=OpenApiParameter.HEADER)],
        tags=["Invoices"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        return revise_invoice(self, request, one(_rows(), public_id), status=201)


class _Action(PublicAPIView):
    queryset = Invoice._base_manager.none()
    required_scope = "accounting:write"


class InvoiceApprove(_Action):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_approve",
        summary="Approve and post a draft (or send it for approval under the approval limits)",
        request=None,
        responses={200: InvoiceSerializer},
        tags=["Invoices"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from numo9.sales.approvals import approve_waiting, submit_or_approve

        invoice = one(_rows(), public_id)
        user = self.require_principal().user
        try:
            if invoice.status == InvoiceStatus.AWAITING_APPROVAL:
                done = approve_waiting(invoice, user)
            else:
                done = submit_or_approve(invoice, user)
        except (LedgerError, DjangoValidationError) as error:
            return _refusal(request, error)
        return _respond(done)


class InvoiceVoid(_Action):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_void",
        summary="Void a posted invoice (its journal is reversed; the number is kept)",
        request=VoidSerializer,
        responses={200: InvoiceSerializer},
        tags=["Invoices"],
    )
    def post(self, request: Request, public_id: Any) -> Response:
        from numo9.sales.posting import void

        invoice = one(_rows(), public_id)
        incoming = VoidSerializer(data=request.data or {})
        incoming.is_valid(raise_exception=True)
        try:
            done = void(
                invoice,
                self.require_principal().user,
                date=incoming.validated_data.get("date"),
                reason=incoming.validated_data.get("reason") or "",
            )
        except (LedgerError, DjangoValidationError) as error:
            return _refusal(request, error)
        return _respond(done)
