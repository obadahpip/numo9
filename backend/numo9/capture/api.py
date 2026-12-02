"""Capture API (E-05-T14), under ``/api/v1/o/<org>/capture/``.

- ``items`` — ``GET`` the capture inbox: ``tab`` = ``review`` (read, waiting for a person — the
  default), ``failed`` ("Read failed — enter manually"), ``reading`` (queued or being read),
  ``confirmed``, ``dismissed``; oldest first (the review queue), with the count of every tab, each
  item with its document, status, summary (supplier, date, total, invoice number), lowest
  confidence and band, and the number of High / Medium / Low fields;
- ``items/<id>`` — ``GET`` one item for the split view: every field (value, text read, confidence,
  band, region on the page, source), the pages' sizes, the totals check, the supplier match
  (candidates, create-supplier suggestion), the tax mapping, notes with their messages, proposed
  lines, the live duplicate check, the period tag and the queue position (previous / next);
- ``items/<id>/confirm`` — ``POST`` the values kept → a **draft** bill (default), expense claim or
  fixed asset with the document attached (``services.confirm``); 409 ``capture.duplicate.number``
  with the existing bill (link) or ``capture.duplicate.similar`` with the look-alikes (send again
  with ``acknowledge_similar``); ``create_supplier`` makes the supplier first;
- ``items/<id>/dismiss`` — ``POST``: not a bill (the file stays in the documents inbox);
- ``items/<id>/retry`` — ``POST``: "Try again" on a failed item (read again in the background);
- ``items/bulk-confirm`` — ``POST`` ``{ids}``: draft bills for the items whose every field is High
  and that pass the duplicate check; the others are skipped with the reason.

Feature keys: ``accounting.documents.read`` / ``.write`` (capture is part of Accounting — gap #51),
plus the created record's own key on confirm (``accounting.bills.write``,
``accounting.expense_claims.write``, ``accounting.fixed_assets.write``). Permissions:
``documents.capture.view`` / ``.confirm`` plus the record's (``purchases.bills.write``,
``purchases.expenses.own``, ``assets.manage``; ``contacts.contacts.manage`` to create a supplier).
Another organisation's item is a 404. Nothing here posts.
"""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q, QuerySet
from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.service import record
from numo9.catalogue.drf import require_feature, requires_feature
from numo9.i18n import errors
from numo9.i18n.errors import api_error
from numo9.rbac.catalogue import catalogue
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from . import pipeline, services
from .analysis import FIELDS
from .models import CreatedKind, ExtractionJob, JobStatus, ReviewStatus, band
from .permissions import CAPTURE_CONFIRM, CAPTURE_VIEW
from .serializers import BulkConfirmSerializer, ConfirmSerializer

READ = "accounting.documents.read"
WRITE = "accounting.documents.write"

TABS: tuple[str, ...] = ("review", "failed", "reading", "confirmed", "dismissed")
#: kind → (permission, feature key) needed to create it.
CREATES: dict[str, tuple[str, str]] = {
    CreatedKind.BILL: ("purchases.bills.write", "accounting.bills.write"),
    CreatedKind.EXPENSE: ("purchases.expenses.own", "accounting.expense_claims.write"),
    CreatedKind.ASSET: ("assets.manage", "accounting.fixed_assets.write"),
}
CREATE_SUPPLIER = "contacts.contacts.manage"


def tab_filter(tab: str) -> Q:
    pending = Q(review_status=ReviewStatus.PENDING)
    return {
        "review": pending & Q(status=JobStatus.DONE),
        "failed": pending & Q(status=JobStatus.FAILED),
        "reading": pending & Q(status__in=[JobStatus.QUEUED, JobStatus.RUNNING]),
        "confirmed": Q(review_status=ReviewStatus.CONFIRMED),
        "dismissed": Q(review_status=ReviewStatus.DISMISSED),
    }[tab]


def live_items() -> QuerySet[ExtractionJob]:
    return ExtractionJob.objects.filter(
        deleted_at__isnull=True, document__deleted_at__isnull=True
    ).select_related("document", "supplier")


def get_item(public_id: Any) -> ExtractionJob:
    item: ExtractionJob | None = live_items().filter(public_id=public_id).first()
    if item is None:
        raise NotFound(_("There's no capture item with this id in this organisation."))
    return item


# ---- messages ------------------------------------------------------------------------------


def error_message(code: str) -> str:
    return {
        "capture.read.timeout": _(
            "Reading the file took too long. Fill in the form yourself or try again."
        ),
        "capture.read.password": _(
            "This PDF is locked with a password. Ask the sender for an unlocked copy."
        ),
        "capture.read.unsupported": _("This file can't be read as a receipt or a bill."),
        "capture.read.unavailable": _("The reader isn't available right now. Try again later."),
        "capture.read.failed": _("The file couldn't be read. Fill in the form yourself."),
        "capture.read.mime": _(
            "This file isn't a PDF or an image a bill can be read from: it wasn't read."
        ),
        "capture.read.too_large": _("This file is too large to read. Fill in the form yourself."),
        "capture.read.not_clean": _("The file isn't available: it was removed or quarantined."),
    }.get(code, _("The file couldn't be read. Fill in the form yourself.") if code else "")


def note_message(code: str, item: ExtractionJob) -> str:
    checks = (item.raw_result or {}).get("checks", {})
    return {
        "rotated": _("The picture was turned upright before reading."),
        "deskewed": _("The picture was straightened before reading."),
        "credit_note": _("This looks like a credit note: check it isn't a supplier credit."),
        "several_invoices": _(
            "This file seems to hold several invoices: split it before confirming."
        ),
        "totals_mismatch": _("%(subtotal)s + %(tax)s ≠ %(total)s: check the amounts.")
        % {
            "subtotal": checks.get("subtotal", "?"),
            "tax": checks.get("tax_total", "?"),
            "total": checks.get("total", "?"),
        },
        "tax_rate_mismatch": _("The tax printed doesn't match a tax code: check the tax code."),
        "provider_region_refused": _(
            "Read on Numo9's servers: the paid reader's region isn't allowed for this organisation."
        ),
        "provider_unconfigured": _("Read on Numo9's servers: the paid reader isn't set up."),
    }.get(code, "")


# ---- payloads ------------------------------------------------------------------------------


def _counts(item: ExtractionJob) -> dict[str, int]:
    out = {"high": 0, "medium": 0, "low": 0}
    for field in item.fields.all():
        out[field.band] += 1
    return out


def created_link(item: ExtractionJob) -> dict[str, Any] | None:
    if not item.created_kind or item.created_object_id is None:
        return None
    org = item.organisation.public_id
    path = {
        CreatedKind.BILL: f"/o/{org}/purchases/bills/{item.created_object_id}",
        CreatedKind.EXPENSE: f"/o/{org}/purchases/expense-claims/{item.created_object_id}",
        CreatedKind.ASSET: f"/o/{org}/accounting/fixed-assets/{item.created_object_id}",
    }[CreatedKind(item.created_kind)]
    return {"kind": item.created_kind, "id": str(item.created_object_id), "url": path}


def item_row(item: ExtractionJob) -> dict[str, Any]:
    fields = {f.name: f.value for f in item.fields.all()}
    document = item.document
    return {
        "id": str(item.public_id),
        "document": {
            "id": str(document.public_id),
            "name": document.name,
            "mime": document.mime,
            "size": document.size,
            "source": document.source,
            "preview_status": document.preview_status,
            "period": document.period,
            "tax_year": document.tax_year,
        },
        "status": item.status,
        "status_label": str(JobStatus(item.status).label),
        "review_status": item.review_status,
        "provider": item.provider,
        "error_code": item.error_code,
        "error_message": error_message(item.error_code) if item.status == JobStatus.FAILED else "",
        "supplier": (
            {"id": str(item.supplier.public_id), "name": item.supplier.display_name}
            if item.supplier is not None
            else None
        ),
        "summary": {
            "supplier_name": fields.get("supplier_name", ""),
            "date": fields.get("date", ""),
            "total": fields.get("total", ""),
            "currency": fields.get("currency", ""),
            "invoice_number": fields.get("invoice_number", ""),
        },
        "min_confidence": f"{item.min_confidence:.3f}" if item.min_confidence is not None else None,
        "band": item.band,
        "counts": _counts(item),
        "all_high": item.status == JobStatus.DONE and item.band == "high",
        "created": created_link(item),
        "created_at": item.created_at.isoformat(),
    }


def _neighbours(item: ExtractionJob) -> dict[str, Any]:
    queue = list(
        live_items()
        .filter(tab_filter("review") | tab_filter("failed"))
        .order_by("created_at", "pk")
        .values_list("public_id", flat=True)
    )
    if item.public_id not in queue:
        return {"position": None, "total": len(queue), "previous": None, "next": None}
    at = queue.index(item.public_id)
    return {
        "position": at + 1,
        "total": len(queue),
        "previous": str(queue[at - 1]) if at > 0 else None,
        "next": str(queue[at + 1]) if at + 1 < len(queue) else None,
    }


def item_detail(item: ExtractionJob) -> dict[str, Any]:
    raw = item.raw_result or {}
    order = {name: i for i, name in enumerate(FIELDS)}
    fields = sorted(item.fields.all(), key=lambda f: (order.get(f.name, 99), f.pk))
    found = {f.name: f for f in fields}
    duplicates: dict[str, Any] = {"existing": None, "suspects": []}
    if item.review_status == ReviewStatus.PENDING and item.supplier is not None:
        total = found.get("total")
        duplicates = services.duplicates(
            item.supplier,
            found["invoice_number"].value if "invoice_number" in found else "",
            item.document_date,
            services._money(total.value) if total is not None and total.value else None,
        )
    return {
        **item_row(item),
        "fields": [
            {
                "name": f.name,
                "value": f.value,
                "raw_text": f.raw_text,
                "confidence": f"{f.confidence:.3f}",
                "band": f.band,
                "bbox": f.bbox,
                "source": f.source,
                "corrected": f.corrected,
            }
            for f in fields
        ],
        "pages": raw.get("pages", []),
        "checks": raw.get("checks", {}),
        "supplier_match": raw.get("supplier", {}),
        "tax": raw.get("tax", {}),
        "language": raw.get("language", ""),
        "notes": [
            {"code": code, "message": note_message(code, item)}
            for code in item.notes
            if note_message(code, item)
        ],
        "lines": item.lines,
        "duplicates": duplicates,
        "document_date": item.document_date.isoformat() if item.document_date else None,
        "duration_ms": item.duration_ms,
        "attempts": item.attempts,
        "queue": _neighbours(item),
    }


def refused(error: services.CaptureError) -> Response:
    body: dict[str, Any] = {"code": error.code, "detail": " ".join(error.messages)}
    if isinstance(error, services.CaptureDuplicate):
        body["existing"] = error.existing
        body["suspects"] = error.suspects
    return Response(body, status=error.status)


def _require(user: Any, key: str) -> None:
    organisation = current_org()
    if organisation is None or not has_perm(user, organisation, key):
        label = str(catalogue.get(key).label)
        raise api_error(errors.PERMISSION_DENIED, action=label[:1].lower() + label[1:])


# ---- views ---------------------------------------------------------------------------------


class CaptureItemListView(APIView):
    queryset = ExtractionJob._base_manager.none()  # tenant sweep: rows of ExtractionJob

    @requires_permission(CAPTURE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="capture_items_list",
        summary="The capture inbox by tab, oldest first, with the count of every tab",
        parameters=[OpenApiParameter("tab", str, enum=list(TABS))],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        tab = request.query_params.get("tab") or "review"
        if tab not in TABS:
            return Response(
                {
                    "code": "capture.bad_tab",
                    "detail": _("There's no %(tab)s tab in the capture inbox.") % {"tab": tab[:40]},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        items = live_items()
        counts = items.aggregate(**{key: Count("pk", filter=tab_filter(key)) for key in TABS})
        rows = items.filter(tab_filter(tab)).prefetch_related("fields")
        rows = (
            rows.order_by("-confirmed_at", "-pk")
            if tab == "confirmed"
            else rows.order_by("created_at", "pk")
        )
        return Response(
            {
                "tab": tab,
                "counts": counts,
                "results": [item_row(item) for item in rows[:500]],
            }
        )


class CaptureItemDetailView(APIView):
    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="capture_items_get",
        summary="One capture item for the split-view review",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(item_detail(get_item(public_id)))


def _values(item: ExtractionJob, data: dict[str, Any], user: Any) -> dict[str, Any]:
    """The serializer's values → what ``services.confirm`` takes (records resolved)."""
    from numo9.contacts.models import Contact, ContactRole

    values = dict(data)
    supplier = None
    if data.get("supplier"):
        supplier = Contact.objects.filter(
            public_id=data["supplier"], deleted_at__isnull=True
        ).first()
        if supplier is None:
            raise services.CaptureError(
                _("That supplier doesn't exist."), code="capture.supplier.unknown"
            )
    elif data.get("create_supplier"):
        _require(user, CREATE_SUPPLIER)
        new = data["create_supplier"]
        supplier = Contact(
            organisation=item.organisation,
            display_name=new["display_name"],
            roles=[ContactRole.SUPPLIER],
            bn=new.get("bn") or "",
            created_by=user,
        )
        try:
            supplier.save()
        except ValidationError as error:
            raise services.CaptureError(
                " ".join(error.messages), code="capture.supplier.invalid"
            ) from None
        record(
            "contacts.contact.created_from_capture",
            obj=supplier,
            meta={"item": str(item.public_id)},
        )
    values["supplier"] = supplier.public_id if supplier is not None else None
    values["supplier_contact"] = supplier
    kept = {
        name: ("" if data.get(name) is None else str(data[name]))
        for name in FIELDS
        if name in data and name not in ("supplier", "account", "tax_code")
    }
    kept["supplier"] = str(values["supplier"] or "")
    kept["account"] = str(data.get("account") or "")
    kept["tax_code"] = str(data.get("tax_code") or "")
    values["fields"] = kept
    values["lines"] = item.lines
    return values


class CaptureItemConfirmView(APIView):
    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_CONFIRM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="capture_items_confirm",
        summary="Create a draft bill, expense claim or fixed asset from the item (drafts only)",
        request=ConfirmSerializer,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        item = get_item(public_id)
        incoming = ConfirmSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        data = dict(incoming.validated_data)
        permission, feature = CREATES[data["kind"]]
        _require(request.user, permission)
        require_feature(feature)
        try:
            with transaction.atomic():
                values = _values(item, data, request.user)
                item, created = services.confirm(
                    item,
                    data["kind"],
                    values,
                    request.user,
                    acknowledge_similar=data["acknowledge_similar"],
                )
        except services.CaptureError as error:
            return refused(error)
        return Response(
            {"item": item_detail(get_item(item.public_id)), "created": created_link(item)},
            status=status.HTTP_201_CREATED,
        )


class CaptureItemPageView(APIView):
    """A page of the item's document as a JPEG (E-05-T15): the viewer draws the field regions on
    it. The page as the viewer shows it — a PDF page rendered by PDFium, an image upright from its
    EXIF orientation — so the normalised boxes of the fields land on the right words."""

    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="capture_items_page",
        summary="One page of the item's document as an image (for the review viewer)",
        responses={(200, "image/jpeg"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, org: Any, public_id: Any, number: int) -> HttpResponse:
        from numo9.files import storage
        from numo9.files.models import DocumentStatus

        from .pages import page_image

        item = get_item(public_id)
        document = item.document
        if document.status != DocumentStatus.CLEAN:
            raise NotFound(_("The file isn't available."))
        image = page_image(storage.open_object(document.file_key).read(), document.mime, number)
        if image is None:
            raise NotFound(_("This page doesn't exist."))
        response = HttpResponse(image, content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=300"
        return response


class CaptureItemDismissView(APIView):
    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_CONFIRM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="capture_items_dismiss",
        summary="Not a bill: take the item out of the capture inbox (the file stays)",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        item = get_item(public_id)
        if item.review_status != ReviewStatus.PENDING:
            return refused(
                services.CaptureConflict(
                    _("This item was already handled."), code="capture.item.not_pending"
                )
            )
        item.review_status = ReviewStatus.DISMISSED
        item.confirmed_by = request.user if request.user.is_authenticated else None
        item.confirmed_at = timezone.now()
        item.save(update_fields=["review_status", "confirmed_by", "confirmed_at", "updated_at"])
        record("capture.item.dismissed", obj=item.document, meta={"item": str(item.public_id)})
        return Response(item_detail(item))


class CaptureItemRetryView(APIView):
    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_CONFIRM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="capture_items_retry",
        summary="Read a failed item again in the background",
        request=None,
        responses={202: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        item = get_item(public_id)
        if item.status != JobStatus.FAILED or item.review_status != ReviewStatus.PENDING:
            return refused(
                services.CaptureConflict(
                    _("Only an item whose reading failed can be read again."),
                    code="capture.item.not_failed",
                )
            )
        pipeline.retry(item, user=request.user)
        return Response(item_detail(item), status=status.HTTP_202_ACCEPTED)


def bulk_values(item: ExtractionJob) -> dict[str, Any] | None:
    """The proposed values of an all-High item, as a confirmation would send them."""
    fields = {f.name: f.value for f in item.fields.all()}
    if item.supplier is None or not fields.get("date") or not fields.get("total"):
        return None
    data: dict[str, Any] = {
        "kind": CreatedKind.BILL,
        "supplier": str(item.supplier.public_id),
        "supplier_name": fields.get("supplier_name", ""),
        "invoice_number": fields.get("invoice_number", ""),
        "date": fields["date"],
        "currency": fields.get("currency", ""),
        "subtotal": fields.get("subtotal") or None,
        "total": fields["total"],
        "account": fields.get("account") or None,
        "tax_code": fields.get("tax_code") or None,
    }
    for name in ("gst", "hst", "qst", "pst", "tax_total"):
        if fields.get(name):
            data[name] = fields[name]
    return data


class CaptureBulkConfirmView(APIView):
    queryset = ExtractionJob._base_manager.none()

    @requires_permission(CAPTURE_CONFIRM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="capture_items_bulk_confirm",
        summary="Draft bills for the chosen items whose every field is High (others skipped)",
        request=BulkConfirmSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        incoming = BulkConfirmSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        _require(request.user, CREATES[CreatedKind.BILL][0])
        require_feature(CREATES[CreatedKind.BILL][1])
        confirmed: list[dict[str, Any]] = []
        skipped: list[dict[str, Any]] = []
        for public_id in dict.fromkeys(incoming.validated_data["ids"]):
            item = live_items().filter(public_id=public_id).first()
            if item is None:
                skipped.append({"id": str(public_id), "code": "capture.item.unknown"})
                continue
            data = bulk_values(item) if item.band == "high" else None
            if item.review_status != ReviewStatus.PENDING or item.status != JobStatus.DONE:
                skipped.append({"id": str(public_id), "code": "capture.item.not_pending"})
                continue
            if data is None or band(item.min_confidence) != "high":
                skipped.append({"id": str(public_id), "code": "capture.bulk.not_high"})
                continue
            check = ConfirmSerializer(data=data)
            check.is_valid(raise_exception=True)
            try:
                with transaction.atomic():
                    values = _values(item, dict(check.validated_data), request.user)
                    item, _created = services.confirm(item, CreatedKind.BILL, values, request.user)
            except services.CaptureError as error:
                skipped.append({"id": str(public_id), "code": error.code})
                continue
            confirmed.append({"id": str(item.public_id), "created": created_link(item)})
        return Response({"confirmed": confirmed, "skipped": skipped})
