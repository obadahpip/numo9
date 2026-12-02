"""Invoice revisions API (D-03b-T16), under ``/api/v1/o/<org>/invoices/<id>/``. Reading needs
``sales.invoices.view`` (feature ``accounting.sales_invoices.read``); saving or previewing a
revision posts journals, so it needs ``sales.invoices.approve`` (``accounting.sales_invoices
.approve``).

**Version (optimistic concurrency, D-03b-T06).** ``GET invoices/<id>`` and ``GET …/revisions``
answer with ``ETag: "v<version>"`` — the invoice's ``version``. A revision is saved against the
version the editor opened: send it back as ``If-Match: "v<version>"`` (or ``version`` in the
body). Someone else saved first → **409** ``sales.revision.conflict`` with the current
``version`` (and its ``ETag``): nothing is written; reload or view their changes. Neither given →
**428** ``sales.revision.precondition_required``.

- ``GET revisions`` → ``{"invoice", "number", "version", "current": n, "revisions": [row…]}``,
  newest first; a row: ``{id, revision, number_display, current, total, tax_total, reason,
  created_at, created_by, issued_on, superseded_at, journal_reversal, journal_post, url}``
  (journals ``{id, number}`` or ``null``).
- ``POST revisions`` — save revision n + 1 (``revise``, ADR-0006). Body — every field optional
  except ``reason``; what is left out keeps the current revision's value: ``reason`` (required),
  ``late_adjustment`` (bool: dated in a filed GST/HST period, report the tax difference on the
  next open return), ``customer``, ``date``, ``due_date``, ``reference``, ``terms``,
  ``tax_mode``, ``ship_to_country``, ``ship_to_province``, ``discount_type``,
  ``discount_value``, ``notes``, ``lines`` (the editor's lines, as ``POST invoices``: replaces
  every line), ``version``. **201** ``{"revision": row, "invoice": invoice detail}`` with the new
  ``ETag``. Refusals: 400 ``sales.revision.invalid`` with ``errors`` per field (reason missing,
  currency, customer with payments…), 400 ``{code, detail, params}`` for the posting rules
  (``sales.revision.not_revisable``, ``sales.invoice.locked`` naming the AR lock,
  ``sales.invoice.filed_period`` naming the period…), 409 on a stale version.
- ``POST revisions/preview`` — the same body; the revision is run in full and **rolled back**, so
  the figures are exactly what saving would post (the confirmation dialog, D-03b-T19):
  ``{"revision", "number_display", "totals": {total|subtotal|tax_total: {before, after, delta}},
  "ar": {customer, before, after, delta}, "tax": [{account, name, role, delta}],
  "journals": {"reverses": {id, number}, "posts": {number, lines: [{account, name, debit,
  credit, description}]}}, "credit_released", "status_after", "late_adjustment", "changes"}`` —
  ``journals.posts.number`` is the number the journal would take now (another posting first
  takes it); ``credit_released`` is what moves off the invoice to customer credit (D-03b-T09).
  Refusals and 409 as for saving.
- ``GET /api/v1/invoice-view/<token>/current`` and ``…/pdf`` (public, the signed token is the
  credential, D-03b-T23): the invoice of an email's "View invoice" link at its **current**
  revision — what the public page shows ("This invoice was revised" when the link's send
  carried a superseded revision, ``invoice_links``) and the current PDF. 404 for a bad token or a
  void invoice.
- ``GET revisions/<n>/diff`` (``?against=m``, default n − 1) → ``{"revision", "number_display",
  "against", "against_number", "header": {field: {before, after}}, "lines": [{line, change:
  added | removed | changed, before, after}], "taxes": {component: {before, after, name}},
  "totals": {total|tax_total: {before, after, delta}}}`` from the two snapshots; 404 when either
  revision doesn't exist.
"""

from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Sum
from django.http import HttpResponse
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import requires_feature
from numo9.documents.calculator import AMOUNT, NONE, PERCENT
from numo9.documents.models import TaxMode
from numo9.ledger.models import JournalEntry, LedgerError
from numo9.rbac.drf import PUBLIC, RequiresPermission, requires_permission

from .invoices_api import (
    APPROVE,
    READ,
    InvoiceLineSerializer,
    InvoiceView,
    _invoice,
    _money,
    _refused,
    _resolve,
    invoice_detail,
)
from .models import Invoice, InvoiceRevision
from .permissions import INVOICES_APPROVE, INVOICES_VIEW

DISCOUNTS = (NONE, AMOUNT, PERCENT)
#: Header fields of the body → the draft's (``DOCUMENT_FIELDS``) names.
HEADER = (
    "date",
    "due_date",
    "reference",
    "tax_mode",
    "ship_to_country",
    "ship_to_province",
    "discount_type",
    "discount_value",
    "notes",
)
TAX_ROLES = ("gst_hst_payable", "pst_payable", "qst_payable")


def etag(invoice: Invoice) -> str:
    return f'"v{invoice.version}"'


def _with_etag(response: Response, invoice: Invoice) -> Response:
    response["ETag"] = etag(invoice)
    return response


class RevisionSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(allow_blank=True, max_length=500)
    late_adjustment = serializers.BooleanField(required=False, default=False)
    version = serializers.IntegerField(required=False, allow_null=True)
    customer = serializers.UUIDField(required=False)
    date = serializers.DateField(required=False)
    due_date = serializers.DateField(required=False, allow_null=True)
    reference = serializers.CharField(required=False, allow_blank=True, max_length=255)
    terms = serializers.UUIDField(required=False, allow_null=True)
    tax_mode = serializers.ChoiceField(choices=TaxMode.choices, required=False)
    ship_to_country = serializers.CharField(required=False, allow_blank=True, max_length=2)
    ship_to_province = serializers.CharField(required=False, allow_blank=True, max_length=2)
    discount_type = serializers.ChoiceField(choices=DISCOUNTS, required=False)
    discount_value = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal("0"), required=False
    )
    notes = serializers.CharField(required=False, allow_blank=True)
    lines = InvoiceLineSerializer(many=True, max_length=500, required=False)  # type: ignore[call-arg]


class PreconditionRequired(LedgerError):
    status_code = 428


def wanted_version(request: Request, values: dict[str, Any], invoice: Invoice) -> int:
    """The version the editor opened: ``If-Match`` (``"v3"``, ``W/"v3"``, ``3``; ``*`` = any)
    or the body's ``version``."""
    header = (request.headers.get("If-Match") or "").strip()
    if header:
        if header == "*":
            return invoice.version
        found = re.fullmatch(r'(?:W/)?"?v?(\d+)"?', header)
        if found is None:
            raise serializers.ValidationError(
                {"If-Match": [_('Send the version as If-Match: "v<version>".')]}
            )
        return int(found.group(1))
    if values.get("version") is not None:
        return int(values["version"])
    raise PreconditionRequired(
        _(
            "Send the version you opened (If-Match header or version): someone may have "
            "saved since."
        ),
        code="sales.revision.precondition_required",
    )


def build_draft(invoice: Invoice, values: dict[str, Any], version: int) -> Any:
    """The current revision cloned (D-03b-T04) with the body's changes on top."""
    from .revisions import build_revision

    draft = build_revision(invoice)
    draft.base_version = version
    draft.reason = values.get("reason") or ""
    for name in HEADER:
        if name in values:
            draft.header[name] = values[name]
    if "customer" in values or "terms" in values or "lines" in values:
        resolved = _resolve(
            {
                "customer": values.get("customer") or invoice.contact.public_id,
                "terms": values.get("terms") if "terms" in values else None,
                "lines": values.get("lines", []),
                "date": draft.header.get("date", invoice.date),
                "due_date": draft.header.get("due_date"),
            }
        )
        if "customer" in values:
            draft.header["contact_id"] = resolved["customer"].pk
        if "terms" in values:
            draft.header["terms_id"] = resolved["terms"].pk if resolved["terms"] else None
        if "lines" in values:
            draft.lines = [
                {
                    "position": position,
                    "item_id": line["item"].pk if line["item"] else None,
                    "description": line["description"],
                    "quantity": line["quantity"],
                    "unit_price": line["unit_price"],
                    "discount_type": line["discount_type"],
                    "discount_value": line["discount_value"],
                    "account_id": line["account"].pk if line["account"] else None,
                    "tax_code_id": line["tax_code"].pk if line["tax_code"] else None,
                    "tax_overridden": line["tax_overridden"],
                    "tracking": dict(line["tracking"] or {}),
                    "entered_unit_id": line["unit"].pk if line.get("unit") else None,
                    "project_id": line["project"].pk if line.get("project") else None,
                    "billable_key": line.get("billable_key"),
                }
                for position, line in enumerate(resolved["lines"])
            ]
    return draft


def _journal(entry: JournalEntry | None) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {"id": str(entry.public_id), "number": entry.number}


def revision_row(revision: InvoiceRevision, current_id: int | None) -> dict[str, Any]:
    from .revisions import issued_on

    invoice = revision.invoice
    organisation = invoice.organisation
    return {
        "id": str(revision.public_id),
        "revision": revision.revision,
        "number_display": revision.number_display or invoice.number,
        "current": revision.pk == current_id,
        "total": _money(revision.total),
        "tax_total": _money(revision.tax_total),
        "reason": revision.reason,
        "created_at": revision.created_at.isoformat(),
        "created_by": revision.created_by.get_full_name() if revision.created_by else "",
        "issued_on": issued_on(revision).isoformat(),
        "superseded_at": revision.superseded_at.isoformat() if revision.superseded_at else None,
        "journal_reversal": _journal(revision.journal_reversal),
        "journal_post": _journal(revision.journal_post),
        "url": f"/o/{organisation.public_id}/sales/invoices/{invoice.public_id}"
        f"?revision={revision.revision}",
    }


def _revisions(invoice: Invoice) -> Any:
    return InvoiceRevision.objects.filter(invoice=invoice).select_related(
        "invoice", "created_by", "journal_reversal", "journal_post"
    )


def _invalid(error: DjangoValidationError) -> Response:
    errors = error.message_dict if hasattr(error, "error_dict") else {"": error.messages}
    return Response(
        {
            "code": getattr(error, "code", None) or "sales.revision.invalid",
            "detail": _("The revision can't be saved: correct the fields shown."),
            "errors": {field: [str(m) for m in messages] for field, messages in errors.items()},
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _conflict(error: Any, invoice: Invoice) -> Response:
    current = Invoice._base_manager.get(pk=invoice.pk)
    return _with_etag(
        Response(
            {
                "code": "sales.revision.conflict",
                "detail": " ".join(str(m) for m in error.messages),
                "version": current.version,
            },
            status=status.HTTP_409_CONFLICT,
        ),
        current,
    )


def _refusal(error: LedgerError | DjangoValidationError, invoice: Invoice) -> Response:
    from .revise import RevisionConflict

    if isinstance(error, RevisionConflict):
        return _conflict(error, invoice)
    if isinstance(error, PreconditionRequired):
        return Response(
            {"code": error.code, "detail": " ".join(str(m) for m in error.messages)},
            status=428,
        )
    if isinstance(error, DjangoValidationError):
        return _invalid(error)
    return _refused(error)


class InvoiceRevisionsView(InvoiceView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_revisions_list", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        rows = _revisions(invoice).order_by("-revision")
        current = invoice.current_revision_id
        body = {
            "invoice": str(invoice.public_id),
            "number": invoice.number,
            "version": invoice.version,
            "current": invoice.current_revision.revision if invoice.current_revision else None,
            "revisions": [revision_row(row, current) for row in rows],
        }
        return _with_etag(Response(body), invoice)

    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_revisions_create",
        request=RevisionSerializer,
        parameters=[OpenApiParameter("If-Match", str, OpenApiParameter.HEADER, required=False)],
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT, 428: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from .revise import revise

        invoice = _invoice(public_id)
        incoming = RevisionSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        try:
            draft = build_draft(invoice, values, wanted_version(request, values, invoice))
            revision = revise(
                invoice, draft, request.user, late_adjustment=bool(values["late_adjustment"])
            )
        except (LedgerError, DjangoValidationError) as error:
            return _refusal(error, invoice)
        saved = _invoice(invoice.public_id)
        body = {
            "revision": revision_row(
                _revisions(saved).get(pk=revision.pk), saved.current_revision_id
            ),
            "invoice": invoice_detail(saved),
        }
        return _with_etag(Response(body, status=status.HTTP_201_CREATED), saved)


class _Rollback(Exception):  # noqa: N818 — a control-flow signal, not an error
    def __init__(self, body: dict[str, Any]) -> None:
        super().__init__("preview")
        self.body = body


def _ar_of(invoice: Invoice) -> Decimal:
    from numo9.ledger.models import JournalLine

    net = JournalLine._base_manager.filter(
        organisation=invoice.organisation,
        account__system_role="ar",
        contact_id=invoice.contact_id,
        entry__status__in=("posted", "reversed"),
    ).aggregate(net=Sum("debit") - Sum("credit"))["net"]
    return Decimal(net or 0)


def _covered(invoice: Invoice) -> Decimal:
    from .allocations import credited

    row = Invoice._base_manager.get(pk=invoice.pk)
    return Decimal(row.amount_paid) + credited(row)


def _delta(before: Any, after: Any) -> dict[str, str]:
    a, b = Decimal(before or 0), Decimal(after or 0)
    return {"before": _money(a), "after": _money(b), "delta": _money(b - a)}


def preview_revision(invoice: Invoice, draft: Any, user: Any, late_adjustment: bool) -> Any:
    """Run the revision and roll it back: what saving would post (module docstring)."""
    from .revise import revise
    from .revisions import field_diffs

    try:
        with transaction.atomic():
            before = Invoice._base_manager.get(pk=invoice.pk)
            previous = before.current_revision
            ar_before, covered_before = _ar_of(before), _covered(before)
            revision = revise(invoice, draft, user, late_adjustment=late_adjustment)
            after = Invoice._base_manager.get(pk=invoice.pk)
            moved = [revision.journal_reversal, revision.journal_post]
            tax: dict[str, dict[str, Any]] = {}
            for entry in moved:
                if entry is None:  # pragma: no cover — a saved revision has both journals
                    continue
                for line in entry.lines.select_related("account"):
                    role = line.account.system_role or ""
                    if role not in TAX_ROLES:
                        continue
                    found = tax.setdefault(
                        line.account.code,
                        {"name": line.account.name, "role": role, "delta": Decimal(0)},
                    )
                    found["delta"] += Decimal(line.credit) - Decimal(line.debit)
            posted: Any = revision.journal_post
            body = {
                "revision": revision.revision,
                "number_display": revision.number_display,
                "totals": {
                    name: _delta(getattr(before, name), getattr(after, name))
                    for name in ("subtotal", "tax_total", "total")
                },
                "ar": {
                    "customer": {
                        "id": str(after.contact.public_id),
                        "name": after.contact.display_name,
                    },
                    **_delta(ar_before, _ar_of(after)),
                },
                "tax": [
                    {
                        "account": code,
                        "name": row["name"],
                        "role": row["role"],
                        "delta": _money(row["delta"]),
                    }
                    for code, row in sorted(tax.items())
                ],  # fmt: skip
                "journals": {
                    "reverses": _journal(previous.journal_post if previous else None),
                    "posts": {
                        "number": posted.number,
                        "lines": [
                            {
                                "account": line.account.code,
                                "name": line.account.name,
                                "debit": _money(line.debit),
                                "credit": _money(line.credit),
                                "description": line.description,
                            }
                            for line in posted.lines.select_related("account").order_by("line_no")
                        ],
                    },
                },
                "credit_released": _money(max(Decimal(0), covered_before - _covered(after))),
                "status_after": after.status,
                "late_adjustment": late_adjustment,
                "changes": field_diffs(
                    previous.snapshot if previous else {}, revision.snapshot or {}
                ),
            }
            raise _Rollback(body)
    except _Rollback as done:
        return done.body


class InvoiceRevisionPreviewView(InvoiceView):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_revisions_preview",
        request=RevisionSerializer,
        parameters=[OpenApiParameter("If-Match", str, OpenApiParameter.HEADER, required=False)],
        responses={200: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        incoming = RevisionSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        try:
            draft = build_draft(invoice, values, wanted_version(request, values, invoice))
            body = preview_revision(invoice, draft, request.user, bool(values["late_adjustment"]))
        except (LedgerError, DjangoValidationError) as error:
            return _refusal(error, invoice)
        return _with_etag(Response(body), invoice)


def _snapshot_totals(revision: InvoiceRevision | None) -> dict[str, Any]:
    from .revisions import restore

    if revision is None:
        return {"total": Decimal(0), "tax_total": Decimal(0), "taxes": {}}
    pdf = restore((revision.snapshot or {}).get("pdf") or {})
    return {
        "total": revision.total,
        "tax_total": revision.tax_total,
        "taxes": {t["key"]: t.get("amount") for t in pdf.get("taxes") or []},
    }


def _tax_names(revision: InvoiceRevision | None) -> dict[str, str]:
    pdf = ((revision.snapshot or {}).get("pdf") or {}) if revision else {}
    return {t["key"]: str(t.get("name") or t["key"]) for t in pdf.get("taxes") or []}


class InvoiceRevisionDiffView(InvoiceView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_revisions_diff",
        parameters=[OpenApiParameter("against", int, required=False)],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any, revision: int) -> Response:
        from .revisions import field_diffs

        invoice = _invoice(public_id)
        rows = {row.revision: row for row in _revisions(invoice)}
        shown = rows.get(revision)
        raw = request.query_params.get("against")
        against_no = int(raw) if raw and raw.lstrip("-").isdigit() else revision - 1
        against = rows.get(against_no) if against_no >= 0 else None
        if shown is None or (against is None and (raw or revision > 0)):
            raise NotFound(_("There's no such revision of this invoice."))
        changes = field_diffs((against.snapshot if against else shown.snapshot) or {},
                              shown.snapshot or {})  # fmt: skip
        header: dict[str, Any] = {}
        lines: list[dict[str, Any]] = []
        taxes: dict[str, Any] = {}
        for name, (old, new) in changes.items():
            if name.startswith("lines["):
                change = "added" if old is None else "removed" if new is None else "changed"
                lines.append(
                    {"line": int(name[6:-1]), "change": change, "before": old, "after": new}
                )
            elif name.startswith("tax["):
                taxes[name[4:-1]] = {"before": old, "after": new}
            else:
                header[name] = {"before": old, "after": new}
        a, b = _snapshot_totals(against or shown), _snapshot_totals(shown)
        names = {**_tax_names(against), **_tax_names(shown)}
        for key, row in taxes.items():  # the component's name, as printed (D-03b-T21)
            row["name"] = names.get(key, key.upper())
        return Response(
            {
                "revision": shown.revision,
                "number_display": shown.number_display or invoice.number,
                "against": against.revision if against else None,
                "against_number": (against.number_display or invoice.number) if against else None,
                "header": header,
                "lines": sorted(lines, key=lambda row: row["line"]),
                "taxes": taxes,
                "totals": {name: _delta(a[name], b[name]) for name in ("total", "tax_total")},
            }
        )


# ---- the public "View invoice" link (D-03b-T23) ------------------------------------------------


class _PublicLinkView(InvoiceView):
    # AllowAny marks the OpenAPI operation as open to signed-out callers (the email's link).
    permission_classes = [RequiresPermission, AllowAny]
    authentication_classes: list[Any] = []

    def send(self, token: str) -> Any:
        from .invoice_links import find_send

        row = find_send(token)
        if row is None:
            raise NotFound(_("This invoice link isn't valid any more."))
        return row


class PublicInvoiceView(_PublicLinkView):
    @requires_permission(PUBLIC)  # the signed token is the credential
    @extend_schema(
        operation_id="invoice_view_current",
        summary="The invoice of a 'View invoice' link, at its current revision",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, token: str) -> Response:
        from .invoice_links import public_invoice

        return Response(public_invoice(self.send(token), token))


class PublicInvoicePdfView(_PublicLinkView):
    @requires_permission(PUBLIC)  # the signed token is the credential
    @extend_schema(
        operation_id="invoice_view_pdf",
        summary="The current revision's PDF of a 'View invoice' link",
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    def get(self, request: Request, token: str) -> HttpResponse:
        from numo9.tenancy.context import org_context

        from .api import _pdf
        from .email import pdf_file_name
        from .pdf import render_invoice_pdf

        row = self.send(token)
        with org_context(row.organisation):
            invoice = Invoice.objects.select_related("current_revision").get(pk=row.invoice_id)
            data = render_invoice_pdf(invoice)
        number = invoice.current_revision.number_display if invoice.current_revision else ""
        return _pdf(data, f"invoice-{number}.pdf" if number else pdf_file_name(invoice))
