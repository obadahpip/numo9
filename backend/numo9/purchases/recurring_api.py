"""Recurring bills API (E-03-T07), under ``/api/v1/o/<org>/`` — the recurring invoices API
(D-04-T07) on the purchase side, with the same shared rules (``numo9.documents.recurring_api``).
The bills' feature keys (``accounting.bills.read`` / ``.write``) and permissions
(``purchases.bills.view`` / ``.write``; a template whose mode is ``approve`` also needs
``purchases.bills.approve``: it approves on its author's behalf).

- ``GET recurring-bills`` — the templates: ``status`` (``active`` / ``paused`` / ``ended``, one
  or comma-separated), ``supplier``, ``q`` (name, reference, supplier invoice number pattern,
  supplier); each with its next and last run, status and the number of bills generated and dates
  skipped; ``counts`` per status (the list tabs);
- ``POST recurring-bills`` — a template: the bill's header (``supplier``, ``terms``,
  ``supplier_invoice_no`` — a pattern such as ``RENT-{{month}}-{{year}}`` — ``reference``,
  ``tax_mode``, discount, ``department``, ``notes``) and ``lines`` (the shared grid), ``name``, the
  schedule (``rrule``, ``start_date``, ``end_date``), ``mode`` (``draft`` / ``approve``),
  ``paused``; the first run is the first occurrence from today on;
- ``GET`` / ``PATCH`` / ``DELETE recurring-bills/<id>`` — read, edit (409 when the ``version``
  sent isn't the template's; edits apply to future occurrences only; a changed schedule
  recomputes the next run from today), delete (soft; its bills stay);
- ``POST recurring-bills/<id>/pause`` · ``/resume``;
- ``GET recurring-bills/<id>/preview?date=`` — the next bill (or that occurrence's) exactly as the
  generator makes it (its own ``build_bill``, rolled back): placeholders resolved, the supplier
  invoice number it would get, the period, the skip rule that would apply, the next dates;
- ``GET recurring-bills/<id>/history?page=`` — the runs, newest first, with the bill;
- ``POST recurring-bills/schedule`` ``{rrule, start_date, end_date, count}`` — the schedule
  panel's dates.

Errors: 400 with the field's messages (and ``code``), ``purchases.recurring.*`` refusals.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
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
from numo9.documents.models import TaxMode
from numo9.documents.recurring import period_of
from numo9.orgsettings.locks import local_date
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from . import recurring_bills as recurring
from .api import (
    DISCOUNTS,
    PAGE_SIZE,
    READ,
    WRITE,
    BillLineSerializer,
    _money,
    _person,
    _resolve,
    _uuid,
    bill_url,
    line_row,
)
from .models import RecurringBillLine, RecurringBillMode, RecurringBillRun, RecurringBillTemplate
from .permissions import BILLS_APPROVE, BILLS_VIEW, BILLS_WRITE

PREFIX = "purchases.recurring"
#: A template line has no figures of its own (nor a PO line): the preview calculates them.
_NOT_ON_TEMPLATE = ("net", "tax_amount", "amount", "po_line")


def _today() -> dt.date:
    organisation = current_org()
    assert organisation is not None  # noqa: S101 — RequiresPermission answered 404 otherwise
    return local_date(organisation, timezone.now())


def template_url(template: RecurringBillTemplate) -> str:
    return recurring.GENERATOR.link(template)


def template_row(template: RecurringBillTemplate) -> dict[str, Any]:
    generated, skipped = shared.generated_skipped(RecurringBillRun, template)
    return {
        "id": str(template.public_id),
        "name": template.name,
        "status": shared.status_of(template),
        "supplier": {"id": str(template.contact.public_id), "name": template.contact.display_name},
        "supplier_invoice_no": template.supplier_invoice_no,
        "reference": template.reference,
        "mode": template.mode,
        "rrule": template.rrule,
        "start_date": template.start_date.isoformat(),
        "end_date": template.end_date.isoformat() if template.end_date else None,
        "next_run": template.next_run.isoformat() if template.next_run else None,
        "last_run": template.last_run.isoformat() if template.last_run else None,
        "paused": template.paused,
        "generated": generated,
        "skipped": skipped,
        "url": template_url(template),
    }


def template_detail(template: RecurringBillTemplate) -> dict[str, Any]:
    from numo9.documents.placeholders import unknown

    lines = template.lines.select_related("account", "tax_code").order_by("position", "pk")
    texts = [
        template.supplier_invoice_no,
        template.reference,
        template.notes,
        *(line.description for line in lines),
    ]
    return {
        **template_row(template),
        "terms": str(template.terms.public_id) if template.terms_id and template.terms else None,
        "currency": template.currency,
        "tax_mode": template.tax_mode,
        "discount_type": template.discount_type,
        "discount_value": f"{template.discount_value:.4f}",
        "department": template.department,
        "notes": template.notes,
        "version": template.version,
        "created_by": template.created_by.name if template.created_by is not None else "",
        "unknown_placeholders": sorted({name for text in texts for name in unknown(text)}),
        "lines": [
            {k: v for k, v in line_row(line).items() if k not in _NOT_ON_TEMPLATE} for line in lines
        ],
    }


def _template(public_id: Any) -> RecurringBillTemplate:
    found: RecurringBillTemplate | None = (
        RecurringBillTemplate.objects.select_related(
            "contact", "organisation", "terms", "created_by"
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no recurring bill with this id in this organisation."))
    return found


class RecurringBillSerializer(serializers.Serializer[Any]):
    name = serializers.CharField(max_length=200)
    supplier = serializers.UUIDField()
    terms = serializers.UUIDField(required=False, allow_null=True, default=None)
    supplier_invoice_no = serializers.CharField(
        required=False, allow_blank=True, default="", max_length=100
    )
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    tax_mode = serializers.ChoiceField(choices=TaxMode.choices, default=TaxMode.EXCLUSIVE)
    discount_type = serializers.ChoiceField(choices=DISCOUNTS, default="none")
    discount_value = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal("0"), default=Decimal("0")
    )
    department = serializers.CharField(required=False, allow_blank=True, default="", max_length=100)
    notes = serializers.CharField(required=False, allow_blank=True, default="")
    rrule = serializers.CharField(max_length=500)
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True, default=None)
    mode = serializers.ChoiceField(
        choices=RecurringBillMode.choices, default=RecurringBillMode.DRAFT
    )
    paused = serializers.BooleanField(required=False, default=False)
    lines = BillLineSerializer(many=True, max_length=500)  # type: ignore[call-arg]
    version = serializers.IntegerField(required=False, allow_null=True, default=None)


HEADER = (
    "name",
    "supplier_invoice_no",
    "reference",
    "tax_mode",
    "discount_type",
    "discount_value",
    "department",
    "notes",
    "rrule",
    "start_date",
    "end_date",
    "mode",
)
SCHEDULE = ("rrule", "start_date", "end_date")


def _mode_refused(request: Request, mode: str) -> Response | None:
    """A template that approves its bills needs its author's own right to approve bills."""
    if mode != RecurringBillMode.APPROVE:
        return None
    if has_perm(request.user, current_org(), BILLS_APPROVE.key):  # type: ignore[arg-type]
        return None
    return Response(
        {
            "code": f"{PREFIX}.mode_not_allowed",
            "detail": _(
                "You can't approve bills, so a recurring bill you set up can only save drafts."
            ),
        },
        status=status.HTTP_403_FORBIDDEN,
    )


def next_run_from(template: RecurringBillTemplate, today: dt.date) -> dt.date | None:
    return shared.next_run_from(recurring.GENERATOR, RecurringBillRun, template, today)


def _save(
    template: RecurringBillTemplate, values: dict[str, Any], records: dict[str, Any]
) -> RecurringBillTemplate:
    before = {name: getattr(template, name) for name in SCHEDULE}
    adding = template.pk is None
    template.contact = records["supplier"]
    template.terms = records["terms"]
    for field in HEADER:
        setattr(template, field, values[field])
    template.name = template.name.strip()
    template.supplier_invoice_no = " ".join(template.supplier_invoice_no.split())
    template.paused = values["paused"]
    template.full_clean(exclude=["organisation", "created_by", "next_run", "contact", "terms"])
    if adding:
        template.next_run = None
        template.save()
        template.next_run = next_run_from(template, _today())
        template.save(update_fields=["next_run", "updated_at"])
    else:
        template.version += 1
        if any(before[name] != getattr(template, name) for name in SCHEDULE):
            template.next_run = next_run_from(template, _today())
        template.save()
    template.lines.all().delete()
    for position, line in enumerate(records["lines"]):
        RecurringBillLine(
            organisation=template.organisation,
            document=template,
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
    return template


class RecurringView(APIView):
    queryset = RecurringBillTemplate._base_manager.none()


class RecurringBillListView(RecurringView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="recurring_bills_list",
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
        items = RecurringBillTemplate.objects.filter(deleted_at__isnull=True).select_related(
            "contact", "organisation"
        )
        counts = shared.status_counts(items)
        wanted = shared.status_filter(query.get("status"))
        if wanted:
            items = shared.by_status(items, wanted)
        supplier = _uuid(query.get("supplier"))
        if supplier:
            items = items.filter(contact__public_id=supplier)
        text = (query.get("q") or "").strip()
        if text:
            items = items.filter(
                Q(name__icontains=text)
                | Q(reference__icontains=text)
                | Q(supplier_invoice_no__icontains=text)
                | Q(contact__display_name__icontains=text)
            )
        items = shared.with_run_counts(items)
        page = shared.page_of(query.get("page"))
        total = items.count()
        chunk = items.order_by("name", "pk")[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // PAGE_SIZE)),
                "counts": counts,
                "results": [template_row(t) for t in chunk],
            }
        )

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="recurring_bills_create",
        request=RecurringBillSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = RecurringBillSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        refused = _mode_refused(request, values["mode"])
        if refused is not None:
            return refused
        records = _resolve(values)
        try:
            with transaction.atomic():
                template = RecurringBillTemplate(
                    organisation=current_org(), created_by=_person(request.user)
                )
                _save(template, values, records)
        except DjangoValidationError as error:
            return shared.invalid(error)
        return Response(template_detail(_template(template.public_id)), status=201)


class RecurringBillDetailView(RecurringView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="recurring_bills_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(template_detail(_template(public_id)))

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="recurring_bills_update",
        request=RecurringBillSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        template = _template(public_id)
        incoming = RecurringBillSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        if values.get("version") is not None and values["version"] != template.version:
            return Response(
                {
                    "code": f"{PREFIX}.stale",
                    "detail": _(
                        "Someone else saved this recurring bill: reload it to see their changes."
                    ),
                    "version": template.version,
                },
                status=status.HTTP_409_CONFLICT,
            )
        refused = _mode_refused(request, values["mode"])
        if refused is not None:
            return refused
        records = _resolve(values)
        try:
            with transaction.atomic():
                locked = RecurringBillTemplate.objects.select_for_update().get(pk=template.pk)
                _save(locked, values, records)
        except DjangoValidationError as error:
            return shared.invalid(error)
        return Response(template_detail(_template(public_id)))

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="recurring_bills_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _template(public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class _PauseView(RecurringView):
    pause = True

    def act(self, public_id: Any) -> Response:
        shared.set_paused(
            RecurringBillTemplate,
            _template(public_id),
            self.pause,
            lambda row: next_run_from(row, _today()),
        )
        return Response(template_detail(_template(public_id)))


class RecurringBillPauseView(_PauseView):
    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="recurring_bills_pause", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(public_id)


class RecurringBillResumeView(_PauseView):
    pause = False

    @requires_permission(BILLS_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="recurring_bills_resume", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.act(public_id)


def preview(template: RecurringBillTemplate, day: dt.date) -> dict[str, Any]:
    """The bill of the occurrence on ``day`` as the generator makes it (its own ``build_bill``),
    rolled back: nothing is kept."""
    start, end = period_of(template, day)
    skip = recurring.GENERATOR.skip_reason(template, day)
    with transaction.atomic():
        bill = recurring.build_bill(template, day)
        lines = bill.lines.select_related("account", "tax_code").order_by("position")
        body = {
            "date": bill.date.isoformat(),
            "due_date": bill.due_date.isoformat() if bill.due_date else None,
            "supplier": {"id": str(bill.contact.public_id), "name": bill.contact.display_name},
            "supplier_invoice_no": bill.supplier_invoice_no,
            "reference": bill.reference,
            "notes": bill.notes,
            "tax_mode": bill.tax_mode,
            "discount_type": bill.discount_type,
            "discount_value": f"{bill.discount_value:.4f}",
            "subtotal": _money(bill.subtotal),
            "discount_total": _money(bill.discount_total),
            "tax_total": _money(bill.tax_total),
            "total": _money(bill.total),
            "lines": [
                {k: v for k, v in line_row(line).items() if k not in ("id", "po_line")}
                for line in lines
            ],
        }
        transaction.set_rollback(True)
    return {
        **body,
        "period": {"start": start.isoformat(), "end": end.isoformat()},
        "skip": None if skip is None else {"code": skip.code, "message": skip.message},
    }


class RecurringBillPreviewView(RecurringView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="recurring_bills_preview",
        parameters=[OpenApiParameter("date", OpenApiTypes.DATE)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        template = _template(public_id)
        day = shared.check_occurrence(
            recurring.GENERATOR, template, request.query_params.get("date"), PREFIX
        )
        if isinstance(day, Response):
            return day
        dates = shared.upcoming(recurring.GENERATOR, template, _today())
        state = shared.status_of(template)
        if day is None:
            return Response({"bill": None, "dates": dates, "status": state})
        return Response({"bill": preview(template, day), "dates": dates, "status": state})


def _bill_row(document: Any) -> dict[str, Any]:
    return {
        "id": str(document.public_id),
        "number": document.number,
        "supplier_invoice_no": document.supplier_invoice_no,
        "status": document.status,
        "total": _money(document.total),
        "url": bill_url(document),
    }


class RecurringBillHistoryView(RecurringView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="recurring_bills_history",
        parameters=[OpenApiParameter("page", int)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        template = _template(public_id)
        return Response(
            shared.history_page(
                RecurringBillRun, template, request.query_params.get("page"), "bill", _bill_row
            )
        )


class RecurringBillScheduleView(RecurringView):
    @requires_permission(BILLS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="recurring_bills_schedule",
        request=shared.ScheduleSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = shared.ScheduleSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        return shared.schedule_response(incoming.validated_data, _today(), PREFIX)
