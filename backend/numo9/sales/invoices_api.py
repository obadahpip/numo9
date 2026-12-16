"""Invoices API (D-03a-T11), under ``/api/v1/o/<org>/``. Feature keys
``accounting.sales_invoices.read`` / ``.write`` / ``.approve``; permissions
``sales.invoices.view`` / ``.write`` / ``.approve`` (and ``.send`` for email, D-03a-T12).

- ``GET invoices`` — the list (D-09-T05, ``lists.SalesListQuery``): ``tab`` (all, draft,
  awaiting_approval, awaiting_payment, overdue, paid, credit_notes, void), ``show_voided`` (All
  lists voided invoices too), ``status`` (one or comma-separated, within the tab), ``customer``,
  ``q`` (number, revision number, reference, customer name, amount), ``date_from`` / ``date_to``,
  ``due_from`` / ``due_to``, ``amount_min`` / ``amount_max``, ``sort`` (``-amount_due,customer``),
  ``page`` / ``page_size`` (50, at most 200), newest first by default; ``tabs`` — the count and
  amount of every tab, the same numbers as the sales overview tiles (credit notes ``gated``
  when the package has none); rows at the current revision (``total``, ``amount_due`` after
  payments and credit notes, ``revised``, ``overdue``); the Credit notes tab lists credit notes
  (``kind: credit_note``), 402 without them in the package;
- ``POST invoices`` — a draft: ``customer``, ``date``, ``due_date``, ``reference``, ``terms``,
  ``tax_mode``, ``ship_to_country`` / ``ship_to_province``, discount, ``notes``, ``lines`` and
  optional ``attachments`` (files of the documents inbox); the figures are the server's.
  Y-02-T16: an ``Idempotency-Key`` header (the mobile send queue's ``invoice-draft`` job sends
  the same key on every retry) makes it safe to send twice: the same key and body within 24
  hours answer the first 201 again (``Idempotent-Replayed: true``) and create nothing; the same
  key with another body → 422 ``public_api.idempotency_key_reused``; while the first is running
  → 409 ``public_api.idempotency_in_progress`` (the W-01 rules, per signed-in person, as spend
  money). A body the serializer refuses frees the key;
- ``GET`` / ``PATCH`` / ``DELETE invoices/<id>`` — an invoice; drafts are edited (409 when the
  ``version`` sent isn't the invoice's: someone else saved first) and deleted (soft);
- ``GET invoices/<id>/preview`` — the journal approval posts (Dr Accounts receivable, Cr revenue,
  Cr each tax control account), the period ribbon (the AR lock, the GST/HST period and whether
  it is filed), the credit check and the duplicate suspects (the editor's drawer and ribbon);
- ``POST invoices/<id>/approve`` — approve and post, or send to Awaiting approval when the rule
  needs it (D-03a-T05); an invoice awaiting approval is approved by an approver;
  ``late_adjustment``: dated in a filed tax period, reported on the next return (G-03-T08);
- ``POST invoices/<id>/void`` ``{date, reason}`` (D-03a-T07) · ``/copy`` ``{to: invoice | quote,
  date}`` (D-03a-T10, 201);
- ``POST invoices/<id>/email`` sends, ``GET invoices/<id>/pdf`` the PDF (``api.py``).

A refusal is a ``400`` ``{code, detail}`` (``sales.invoice.locked``, ``.filed_period``,
``.not_draft``…); a lock refused by the posting engine is its ``409`` (``lock.violation``).
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.documents.calculator import AMOUNT, NONE, PERCENT
from numo9.documents.line_units import resolve_units, unit_row
from numo9.documents.models import TaxMode
from numo9.ledger.models import LedgerError
from numo9.projects.lines import project_ref, projects_by_id
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import lists
from .models import Invoice, InvoiceLine, InvoiceStatus, RecurringInvoiceLine
from .permissions import INVOICES_APPROVE, INVOICES_VIEW, INVOICES_WRITE

READ = "accounting.sales_invoices.read"
WRITE = "accounting.sales_invoices.write"
APPROVE = "accounting.sales_invoices.approve"
PAGE_SIZE = 50
DISCOUNTS = (NONE, AMOUNT, PERCENT)


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def _uuid(value: Any) -> str | None:
    import uuid

    try:
        return str(uuid.UUID(str(value))) if value else None
    except ValueError:
        return None


def invoice_url(invoice: Invoice) -> str:
    return f"/o/{invoice.organisation.public_id}/sales/invoices/{invoice.public_id}"


def _ref(obj: Any, **extra: Any) -> dict[str, Any] | None:
    if obj is None:
        return None
    return {"id": str(obj.public_id), **extra}


def line_row(line: InvoiceLine | RecurringInvoiceLine) -> dict[str, Any]:
    return {
        "id": str(line.public_id),
        "position": line.position,
        "item": _ref(line.item, name=getattr(line.item, "name", "")),
        "description": line.description,
        "quantity": f"{line.quantity:.4f}",
        "unit_price": f"{line.unit_price:.4f}",
        "discount_type": line.discount_type,
        "discount_value": f"{line.discount_value:.4f}",
        "account": None
        if line.account is None
        else {
            "id": str(line.account.public_id),
            "code": line.account.code,
            "name": line.account.name,
        },
        "tax_code": _ref(line.tax_code, code=getattr(line.tax_code, "code", "")),
        "tax_overridden": line.tax_overridden,
        "tracking": dict(line.tracking or {}),
        "project": project_ref(line),
        "net": _money(line.net),
        "tax_amount": _money(line.tax_amount),
        "amount": _money(line.amount),
        **unit_row(line),
        # J-03: a line carrying billed time or expenses (send it back to keep them billed).
        "billable_key": str(key) if (key := getattr(line, "billable_key", None)) else None,
    }


def invoice_row(invoice: Invoice) -> dict[str, Any]:
    return {
        "id": str(invoice.public_id),
        "number": invoice.number,
        "status": invoice.status,
        "status_label": str(InvoiceStatus(invoice.status).label),
        "is_opening": invoice.is_opening,
        "customer": {"id": str(invoice.contact.public_id), "name": invoice.contact.display_name},
        "reference": invoice.reference,
        "date": invoice.date.isoformat(),
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total": _money(invoice.total),
        "amount_paid": _money(invoice.amount_paid),
        "amount_due": _money(invoice.total - invoice.amount_paid),
        # Y-02-T12 (R-02): the document currency — foreign amounts are shown with their code.
        "currency": invoice.currency,
        "url": invoice_url(invoice),
        **revision_fields(invoice),
    }


def revision_fields(invoice: Invoice) -> dict[str, Any]:
    """D-03b-T18/T20: the current revision (0 = as first approved, ``None`` before approval) and
    the number it is shown with ("101-1") — the "Revised" badge and the revision mode's next
    number."""
    revision = invoice.current_revision if invoice.current_revision_id else None
    return {
        "revision": revision.revision if revision else None,
        "number_display": (revision.number_display if revision else "") or invoice.number,
    }


def invoice_discount(invoice: Invoice) -> dict[str, Any]:
    """The invoice's early-payment discount fields (E-07-T08, ``documents.early_discount``)."""
    from django.utils import timezone

    from numo9.documents.early_discount import discount_fields

    from .allocations import open_balance
    from .receipts import already_discounted

    return discount_fields(
        invoice, open_balance(invoice), already_discounted(invoice), timezone.localdate()
    )


def invoice_detail(invoice: Invoice) -> dict[str, Any]:
    lines = invoice.lines.select_related("account", "tax_code", "item").order_by("position", "pk")
    organisation = invoice.organisation
    return {
        **invoice_row(invoice),
        **invoice_discount(invoice),
        "terms": str(invoice.terms.public_id) if invoice.terms_id and invoice.terms else None,
        "currency": invoice.currency,
        "exchange_rate": str(invoice.exchange_rate),
        "tax_mode": invoice.tax_mode,
        "ship_to_country": invoice.ship_to_country,
        "ship_to_province": invoice.ship_to_province,
        "discount_type": invoice.discount_type,
        "discount_value": f"{invoice.discount_value:.4f}",
        "notes": invoice.notes,
        "subtotal": _money(invoice.subtotal),
        "discount_total": _money(invoice.discount_total),
        "tax_total": _money(invoice.tax_total),
        "version": invoice.version,
        "journal": None
        if invoice.journal_entry is None
        else f"/o/{organisation.public_id}/accounting/journals/{invoice.journal_entry.public_id}",
        "submitted_at": invoice.submitted_at.isoformat() if invoice.submitted_at else None,
        "approved_at": invoice.approved_at.isoformat() if invoice.approved_at else None,
        "approved_by": invoice.approved_by.get_full_name() if invoice.approved_by else "",
        "sent_at": invoice.sent_at.isoformat() if invoice.sent_at else None,
        "voided_at": invoice.voided_at.isoformat() if invoice.voided_at else None,
        "pdf": f"/api/v1/o/{organisation.public_id}/invoices/{invoice.public_id}/pdf",
        "attachments": _attachments(invoice),
        "lines": [line_row(line) for line in lines],
        # Y-02-T13: the tax per component (as printed), what settled the invoice, the dispute.
        "taxes": invoice_taxes(invoice),
        "payments": invoice_payments(invoice),
        "disputed": invoice.disputed,
    }


def invoice_taxes(invoice: Invoice) -> list[dict[str, Any]]:
    """The tax per component of the current revision, as the PDF prints it:
    ``[{key, name, amount}]`` (``HST (ON) 13 %`` …), components with no tax left out."""
    from .posting import invoice_preview

    names: dict[str, str] = {}
    for line in invoice.lines.select_related("tax_code"):
        if line.tax_code is not None:
            for link in line.tax_code.components.select_related("component"):
                names[link.component.key] = link.component.name
    result = invoice_preview(invoice).result
    return [
        {"key": key, "name": names.get(key, key.upper()), "amount": _money(amount)}
        for key, amount in result.tax_by_component.items()
        if amount
    ]


def invoice_payments(invoice: Invoice) -> list[dict[str, Any]]:
    """What settled the invoice, oldest first: payments and customer credits allocated
    (``kind`` ``payment`` / ``credit``) and credit notes applied (``credit_note``); removed
    allocations are left out. ``{kind, id, date, reference, amount, discount}``."""
    from .models import CreditApplication, PaymentAllocation

    rows: list[dict[str, Any]] = []
    allocations = PaymentAllocation.objects.filter(
        invoice=invoice, reversed_at__isnull=True
    ).select_related("payment", "credit")
    for row in allocations:
        source: Any = row.payment if row.payment_id else row.credit
        rows.append(
            {
                "kind": "payment" if row.payment_id else "credit",
                "id": str(source.public_id),
                "date": row.date.isoformat(),
                "reference": getattr(row.payment, "reference", "") if row.payment_id else "",
                "amount": _money(row.amount),
                "discount": _money(row.discount),
            }
        )
    applied = CreditApplication.objects.filter(
        invoice=invoice, reversed_at__isnull=True
    ).select_related("credit_note")
    for note in applied:
        rows.append(
            {
                "kind": "credit_note",
                "id": str(note.credit_note.public_id),
                "date": note.date.isoformat(),
                "reference": note.credit_note.number or "",
                "amount": _money(note.amount),
                "discount": "0.00",
            }
        )
    return sorted(rows, key=lambda r: r["date"])


def _attachments(invoice: Invoice) -> list[dict[str, Any]]:
    from numo9.files.attachments import attachments_of

    return [
        {"id": str(row.document.public_id), "name": row.document.name}
        for row in attachments_of("sales.Invoice", invoice.public_id)
    ]


def _refused(error: Any) -> Response:
    messages = getattr(error, "messages", None) or [str(error)]
    return Response(
        {
            "code": getattr(error, "code", None) or "invalid",
            "detail": " ".join(str(m) for m in messages),
            **({"params": error.params} if getattr(error, "params", None) else {}),
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _invoice(public_id: Any) -> Invoice:
    found: Invoice | None = (
        Invoice.objects.select_related(
            "contact", "organisation", "journal_entry", "terms", "current_revision"
        )
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no invoice with this id in this organisation."))
    return found


class InvoiceLineSerializer(serializers.Serializer[Any]):
    item = serializers.UUIDField(required=False, allow_null=True, default=None)
    description = serializers.CharField(required=False, allow_blank=True, default="")
    quantity = serializers.DecimalField(max_digits=18, decimal_places=4, default=Decimal("1"))
    unit_price = serializers.DecimalField(max_digits=18, decimal_places=4, default=Decimal("0"))
    discount_type = serializers.ChoiceField(choices=DISCOUNTS, default=NONE)
    discount_value = serializers.DecimalField(
        max_digits=18, decimal_places=4, min_value=Decimal("0"), default=Decimal("0")
    )
    account = serializers.UUIDField(required=False, allow_null=True, default=None)
    tax_code = serializers.UUIDField(required=False, allow_null=True, default=None)
    tax_overridden = serializers.BooleanField(required=False, default=False)
    tracking = serializers.DictField(child=serializers.CharField(), required=False, default=dict)
    #: The unit the quantity and price are entered in (H-02); empty: the item's sales unit.
    unit = serializers.UUIDField(required=False, allow_null=True, default=None)
    #: The line's project (J-01-T08): the grid's optional Project column.
    project = serializers.UUIDField(required=False, allow_null=True, default=None)
    #: J-03: the key of a line carrying billed entries, as read (left out: they are released).
    billable_key = serializers.UUIDField(required=False, allow_null=True, default=None)


class InvoiceSerializer(serializers.Serializer[Any]):
    customer = serializers.UUIDField()
    date = serializers.DateField()
    due_date = serializers.DateField(required=False, allow_null=True, default=None)
    reference = serializers.CharField(required=False, allow_blank=True, default="", max_length=255)
    terms = serializers.UUIDField(required=False, allow_null=True, default=None)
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
    # Empty: the customer's currency when the organisation has it, else the base (R-01-T07).
    currency = serializers.CharField(required=False, allow_blank=True, default="", max_length=3)
    # R-02-T03: a rate typed on the document; empty: the rate of its date (R-01 resolver).
    exchange_rate = serializers.DecimalField(
        max_digits=20,
        decimal_places=10,
        min_value=Decimal("0.0000000001"),
        required=False,
        allow_null=True,
        default=None,
    )
    lines = InvoiceLineSerializer(many=True, max_length=500)  # type: ignore[call-arg]
    attachments = serializers.ListField(
        child=serializers.UUIDField(), required=False, default=list, max_length=20
    )
    version = serializers.IntegerField(required=False, allow_null=True, default=None)


def _resolve(values: dict[str, Any]) -> dict[str, Any]:
    """Public ids → records (the customer, terms, items, accounts, tax codes)."""
    from numo9.contacts.models import Contact, PaymentTerm
    from numo9.items.models import Item
    from numo9.ledger.models import Account
    from numo9.tax.models import TaxCode

    errors: dict[str, Any] = {}
    customer = Contact.objects.filter(public_id=values["customer"], deleted_at__isnull=True).first()
    if customer is None:
        errors["customer"] = [_("That customer doesn't exist.")]
    terms = None
    if values.get("terms"):
        terms = PaymentTerm.objects.filter(public_id=values["terms"]).first()
        if terms is None:
            errors["terms"] = [_("Those payment terms don't exist.")]
    lines = values["lines"]

    def found(model: Any, field: str) -> dict[Any, Any]:
        wanted = {x[field] for x in lines if x[field]}
        return {r.public_id: r for r in model.objects.filter(public_id__in=wanted)}

    records = {"item": found(Item, "item"), "account": found(Account, "account")}
    records["tax_code"] = found(TaxCode, "tax_code")
    for line in lines:
        line.setdefault("project", None)
    records["project"] = projects_by_id(x["project"] for x in lines)
    for number, line in enumerate(lines):
        for field, rows in records.items():
            if line[field] and line[field] not in rows:
                errors.setdefault("lines", {}).setdefault(str(number), {})[field] = [
                    _("That %(field)s doesn't exist.") % {"field": field.replace("_", " ")}
                ]
    if errors:
        raise serializers.ValidationError(errors)
    if values.get("due_date") and values["due_date"] < values["date"]:
        raise serializers.ValidationError(
            {"due_date": [_("The due date is before the invoice date.")]}
        )
    resolved = [
        {**line, **{field: rows.get(line[field]) for field, rows in records.items()}}
        for line in lines
    ]
    resolve_units(resolved, "sales")
    return {"customer": customer, "terms": terms, "lines": resolved}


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


def _save(invoice: Invoice, values: dict[str, Any], records: dict[str, Any]) -> Invoice:
    from django.core.exceptions import ValidationError

    from numo9.currencies.conversion import set_document_rate
    from numo9.currencies.defaults import document_currency

    from .posting import recalculate

    before = (invoice.currency, invoice.date) if invoice.pk else None
    invoice.contact = records["customer"]
    invoice.terms = records["terms"]
    for field in HEADER:
        setattr(invoice, field, values[field])
    try:
        invoice.currency = document_currency(
            invoice.contact, values.get("currency", ""), invoice.currency if invoice.pk else None
        )
    except ValidationError as error:
        raise serializers.ValidationError(error.message_dict) from None
    set_document_rate(
        invoice, values.get("exchange_rate"), changed=before != (invoice.currency, invoice.date)
    )
    if invoice.due_date is None:
        from numo9.documents.due_dates import document_terms, due_date

        chosen = document_terms("sales", invoice.contact, invoice.organisation)
        invoice.due_date = due_date(invoice.date, chosen.terms_type, chosen.days)
    if invoice.pk:
        invoice.version += 1
    invoice.save()
    invoice.lines.all().delete()
    for position, line in enumerate(records["lines"]):
        InvoiceLine(
            organisation=invoice.organisation,
            document=invoice,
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
            project=line["project"],
            billable_key=line.get("billable_key"),
        ).save()
    from numo9.timesheets.billing_sync import sync_invoice

    sync_invoice(invoice)  # J-03-T06: billed entries follow their line, or are released
    return recalculate(invoice)


def _attach(invoice: Invoice, documents: list[Any], user: Any) -> None:
    from numo9.files.attachments import attach
    from numo9.files.models import Document

    for document_id in documents:
        document = Document.objects.filter(public_id=document_id, deleted_at__isnull=True).first()
        if document is None:
            raise serializers.ValidationError({"attachments": [_("That document doesn't exist.")]})
        attach(document, "sales.Invoice", invoice.public_id, user=user)


def list_row(invoice: Invoice, today: Any = None) -> dict[str, Any]:
    """A row of the list (D-09-T05): ``invoice_row`` at the current revision — its total and
    what is still owed after payments and credit notes (``SalesListQuery`` annotations)."""
    row = invoice_row(invoice)
    total = getattr(invoice, "current_total", invoice.total)
    due = getattr(invoice, "due", invoice.total - invoice.amount_paid)
    return {
        **row,
        "total": _money(total),
        "amount_due": _money(due),
        "revised": bool(row["revision"]),
        "overdue": bool(
            today is not None
            and invoice.status in lists.OPEN_STATUSES
            and invoice.due_date is not None
            and invoice.due_date < today
            and Decimal(due) > 0
        ),
    }


def _day(query: Any, name: str) -> Any:
    import datetime as dt

    text = (query.get(name) or "").strip()
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise lists.ListQueryError(
            _("%(field)s is a date like 2026-09-30.") % {"field": name}, code="sales.list.bad_date"
        ) from None


def _decimal(query: Any, name: str) -> Decimal | None:
    from decimal import InvalidOperation

    text = (query.get(name) or "").strip()
    if not text:
        return None
    try:
        return Decimal(text.replace(",", "").replace("$", ""))
    except InvalidOperation:
        raise lists.ListQueryError(
            _("%(field)s is an amount like 1000.00.") % {"field": name},
            code="sales.list.bad_amount",
        ) from None


def list_filters(query: Any, *, notes: bool = False) -> lists.SalesListFilters:
    """The list's filters from its query parameters (bad dates/amounts → ``ListQueryError``)."""
    from .models import CreditNoteStatus

    allowed = CreditNoteStatus.values if notes else InvoiceStatus.values
    wanted = [s.strip() for s in (query.get("status") or "").split(",") if s.strip()]
    return lists.SalesListFilters(
        q=(query.get("q") or "").strip()[:200],
        customer=_uuid(query.get("customer")),
        statuses=tuple(s for s in wanted if s in allowed),
        date_from=_day(query, "date_from"),
        date_to=_day(query, "date_to"),
        due_from=_day(query, "due_from"),
        due_to=_day(query, "due_to"),
        amount_min=_decimal(query, "amount_min"),
        amount_max=_decimal(query, "amount_max"),
    )


class InvoiceView(APIView):
    queryset = Invoice._base_manager.none()


@dataclass(frozen=True)
class _PersonCredential:
    """The signed-in person as the W-01 idempotency store's credential (Y-02-T16)."""

    id: str
    organisation: Any


def idempotent(request: Request, create: Any) -> Response:
    """Run ``create()`` once per ``Idempotency-Key`` (module docstring); no header: just run it."""
    from numo9.public_api.idempotency import HEADER, Replay, begin, finish
    from numo9.public_api.models import IdempotencyRecord

    key = request.headers.get(HEADER)
    if key is None:
        response: Response = create()
        return response
    try:
        record = begin(
            _PersonCredential(f"user:{request.user.pk}", current_org()),  # type: ignore[arg-type]
            key,
            "POST",
            request.path,
            request.data,
        )
    except Replay as replay:
        return replay.response
    try:
        response = create()
    except Exception:
        IdempotencyRecord.objects.filter(pk=record.pk).delete()
        raise
    finish(record, response)
    return response


class InvoiceListView(InvoiceView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="invoices_list",
        parameters=[
            OpenApiParameter("tab", str, enum=list(lists.TABS)),
            OpenApiParameter("status", str),
            OpenApiParameter("customer", OpenApiTypes.UUID),
            OpenApiParameter("q", str),
            OpenApiParameter("sort", str, description="e.g. -amount_due,customer"),
            OpenApiParameter("date_from", OpenApiTypes.DATE),
            OpenApiParameter("date_to", OpenApiTypes.DATE),
            OpenApiParameter("due_from", OpenApiTypes.DATE),
            OpenApiParameter("due_to", OpenApiTypes.DATE),
            OpenApiParameter("amount_min", str),
            OpenApiParameter("amount_max", str),
            OpenApiParameter("show_voided", bool),
            OpenApiParameter("page", int),
            OpenApiParameter("page_size", int),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        """The list (D-09-T05): the rows of ``tab`` (``lists.SalesListQuery``) and the count and
        amount of every tab — the same numbers as the sales overview tiles."""
        query = request.query_params
        try:
            tab = query.get("tab") or "all"
            if tab not in lists.TABS:
                raise lists.ListQueryError(
                    _("There's no %(tab)s tab on the invoices list.") % {"tab": tab[:40]},
                    code="sales.list.bad_tab",
                )
            sort = lists.parse_sort(query.get("sort"))
            filters = list_filters(query, notes=tab == "credit_notes")
        except lists.ListQueryError as error:
            return Response(
                {"code": error.code, "detail": str(error)}, status=status.HTTP_400_BAD_REQUEST
            )
        show_voided = str(query.get("show_voided") or "").lower() in ("1", "true", "yes")
        sales = lists.SalesListQuery(current_org())
        raw = str(query.get("page") or "1")
        page = int(raw) if raw.isdigit() and int(raw) > 0 else 1
        raw_size = str(query.get("page_size") or "")
        size = int(raw_size) if raw_size.isdigit() and int(raw_size) > 0 else PAGE_SIZE
        size = min(size, lists.MAX_PAGE_SIZE)
        total, chunk = sales.page(
            tab, filters, sort, page=page, page_size=size, show_voided=show_voided
        )
        tabs = sales.tab_counts(show_voided=show_voided)
        counts = dict(
            sales.invoices()
            .values_list("status")
            .annotate(n=Count("pk"))
            .values_list("status", "n")
        )
        if tab == "credit_notes":
            from .credit_notes_api import credit_note_row

            results = [{"kind": "credit_note", **credit_note_row(note)} for note in chunk]
        else:
            results = [{"kind": "invoice", **list_row(invoice, sales.today)} for invoice in chunk]
        return Response(
            {
                "count": total,
                "page": page,
                "pages": max(1, -(-total // size)),
                "page_size": size,
                "tab": tab,
                "sort": list(sort),
                "show_voided": show_voided,
                "as_of": sales.today.isoformat(),
                "counts": {key: counts.get(key, 0) for key in InvoiceStatus.values},
                "tabs": [
                    {
                        "key": key,
                        "label": str(lists.TAB_LABELS[key]),
                        "count": tabs[key]["count"],
                        "amount": None
                        if tabs[key]["amount"] is None
                        else _money(tabs[key]["amount"]),
                        "gated": tabs[key]["gated"],
                    }
                    for key in lists.TABS
                ],
                "results": results,
            }
        )

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_create",
        parameters=[
            OpenApiParameter(
                "Idempotency-Key",
                str,
                location=OpenApiParameter.HEADER,
                description="Same key + same body within 24 h → the first response again.",
            )
        ],
        request=InvoiceSerializer,
        responses={201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return idempotent(request, lambda: self._create(request))

    def _create(self, request: Request) -> Response:
        incoming = InvoiceSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        records = _resolve(values)
        try:
            with transaction.atomic():
                draft = Invoice(organisation=current_org(), created_by=_person(request.user))
                invoice = _save(draft, values, records)
                _attach(invoice, values["attachments"], request.user)
        except DjangoValidationError as error:
            from numo9.contacts.api import drf_errors

            raise drf_errors(error) from None
        return Response(invoice_detail(_invoice(invoice.public_id)), status=201)


class InvoiceDetailView(InvoiceView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_detail", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        # D-03b-T16: the version a revision is saved against (If-Match, ``revisions_api``)
        return Response(invoice_detail(invoice), headers={"ETag": f'"v{invoice.version}"'})

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="invoices_update",
        request=InvoiceSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        if invoice.status != InvoiceStatus.DRAFT:
            return Response(
                {
                    "code": "sales.invoice.not_editable",
                    "detail": _(
                        "Only a draft invoice can be edited: revise or void a posted invoice."
                    ),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        incoming = InvoiceSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        if values.get("version") is not None and values["version"] != invoice.version:
            return Response(
                {
                    "code": "sales.invoice.stale",
                    "detail": _("Someone else saved this invoice: reload it to see their changes."),
                    "version": invoice.version,
                },
                status=status.HTTP_409_CONFLICT,
            )
        records = _resolve(values)
        with transaction.atomic():
            locked = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
            saved = _save(locked, values, records)
            _attach(saved, values["attachments"], request.user)
        return Response(invoice_detail(_invoice(saved.public_id)))

    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="invoices_delete", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        if invoice.status != InvoiceStatus.DRAFT:
            return Response(
                {
                    "code": "sales.invoice.not_deletable",
                    "detail": _("Only a draft invoice can be deleted: void a posted invoice."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        from numo9.timesheets.billing_sync import release_invoice
        from numo9.timesheets.models import ReleaseReason

        with transaction.atomic():
            invoice.soft_delete()
            release_invoice(invoice, ReleaseReason.INVOICE_DELETED)  # J-03-T06
        return Response(status=status.HTTP_204_NO_CONTENT)


def period_ribbon(invoice: Invoice, user: Any) -> dict[str, Any]:
    """What the editor's period ribbon shows for the invoice's date: the AR lock date (and
    whether it stops this person), the GST/HST filing period and whether it is filed."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockDate, LockModule
    from numo9.tax.models import FilingPeriod

    lock = (
        LockDate.objects.filter(module=LockModule.AR, deleted_at__isnull=True, date__isnull=False)
        .order_by("-date")
        .first()
    )
    stopped = check_lock(invoice.organisation, LockModule.AR, invoice.date, user)
    period = (
        FilingPeriod.objects.filter(
            registration__type="rt",
            registration__deleted_at__isnull=True,
            start__lte=invoice.date,
            end__gte=invoice.date,
        )
        .order_by("start")
        .first()
    )
    return {
        "date": invoice.date.isoformat(),
        "ar_lock": lock.date.isoformat() if lock and lock.date else None,
        "locked": stopped is not None,
        "lock": stopped.as_dict() if stopped else None,
        "tax_period": None
        if period is None
        else {
            "start": period.start.isoformat(),
            "end": period.end.isoformat(),
            "status": period.status,
            "filed": period.status in ("filed", "paid"),
            "due_date": period.due_date.isoformat(),
        },
    }


class InvoicePreviewView(InvoiceView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="invoices_preview", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from .approvals import approval_needed
        from .credit import invoice_credit
        from .duplicates import possible_duplicates
        from .posting import invoice_preview

        invoice = _invoice(public_id)
        journal: dict[str, Any]
        if invoice.journal_entry is not None:  # posted: what was posted
            rows = invoice.journal_entry.lines.select_related("account").order_by("line_no")
            journal = {
                "posted": True,
                "complete": True,
                "lines": [
                    {
                        "account": row.account.code,
                        "name": row.account.name,
                        "debit": _money(row.debit),
                        "credit": _money(row.credit),
                        "description": row.description,
                    }
                    for row in rows
                ],
            }
        else:
            try:
                shown = invoice_preview(invoice)
                journal = {
                    "posted": False,
                    "complete": shown.complete,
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
                }
            except LedgerError as error:
                journal = {
                    "posted": False,
                    "complete": False,
                    "lines": [],
                    "problem": " ".join(str(m) for m in error.messages),
                }
        credit = invoice_credit(invoice)
        return Response(
            {
                "journal": journal,
                "period": period_ribbon(invoice, request.user),
                "approval": approval_needed(invoice, request.user)
                if invoice.status == InvoiceStatus.DRAFT
                else None,
                "credit": {"outcome": credit.outcome, "message": credit.message},
                "duplicates": possible_duplicates(invoice)
                if invoice.status == InvoiceStatus.DRAFT
                else [],
            }
        )


class _ActionView(InvoiceView):
    def act(self, invoice: Invoice, request: Request) -> Invoice:
        raise NotImplementedError

    def run(self, request: Request, public_id: Any, *, created: bool = False) -> Response:
        invoice = _invoice(public_id)
        try:
            done = self.act(invoice, request)
        except LedgerError as error:
            return _refused(error)
        body = invoice_detail(_invoice(done.public_id))
        warning = getattr(done, "credit_warning", "")
        if warning:
            body["credit_warning"] = warning
        return Response(body, status=201 if created else 200)


def _data(request: Request) -> dict[str, Any]:
    return request.data if isinstance(request.data, dict) else {}


class InvoiceApproveView(_ActionView):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(
        operation_id="invoices_approve", request=None, responses={200: OpenApiTypes.OBJECT}
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def act(self, invoice: Invoice, request: Request) -> Invoice:
        from numo9.tax.returns import late_adjustments

        from .approvals import approve_waiting, submit_or_approve

        with late_adjustments(bool(_data(request).get("late_adjustment"))):
            if invoice.status == InvoiceStatus.AWAITING_APPROVAL:
                return approve_waiting(invoice, request.user)
            return submit_or_approve(invoice, request.user)


class InvoiceVoidView(_ActionView):
    @requires_permission(INVOICES_APPROVE.key)
    @requires_feature(APPROVE)
    @extend_schema(operation_id="invoices_void", request=None, responses={200: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        return self.run(request, public_id)

    def act(self, invoice: Invoice, request: Request) -> Invoice:
        from .posting import void

        data = _data(request)
        day = serializers.DateField().to_internal_value(data["date"]) if data.get("date") else None
        return void(invoice, request.user, date=day, reason=str(data.get("reason") or ""))


class InvoiceCopyView(_ActionView):
    @requires_permission(INVOICES_WRITE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="invoices_copy", request=None, responses={201: OpenApiTypes.OBJECT})
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        to = str(_data(request).get("to") or "invoice")
        if to not in ("invoice", "quote"):
            raise serializers.ValidationError({"to": [_("Copy to an invoice or a quote.")]})
        if to == "quote":
            return self._to_quote(request, public_id)
        return self.run(request, public_id, created=True)

    def _to_quote(self, request: Request, public_id: Any) -> Response:
        from .copying import copy_document

        data = _data(request)
        day = serializers.DateField().to_internal_value(data["date"]) if data.get("date") else None
        quote = copy_document(_invoice(public_id), "quote", request.user, date=day)
        return Response(
            {
                "id": str(quote.public_id),
                "number": quote.number,
                "url": f"/o/{quote.organisation.public_id}/sales/quotes/{quote.public_id}",
            },
            status=status.HTTP_201_CREATED,
        )

    def act(self, invoice: Invoice, request: Request) -> Invoice:
        from .copying import copy_document

        data = _data(request)
        day = serializers.DateField().to_internal_value(data["date"]) if data.get("date") else None
        copied: Invoice = copy_document(invoice, "invoice", request.user, date=day)
        return copied
