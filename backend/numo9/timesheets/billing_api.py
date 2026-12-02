"""Billable items API (J-03-T07), under ``/api/v1/o/<org>/``.

- ``GET invoices/<id>/billable-items`` — the invoice customer's unbilled billable items
  (``numo9.timesheets.billing.billable_items``): ``project`` (a project id), ``until`` (a date),
  ``kinds`` (``time``, ``expenses`` or both, comma-separated). Answer ``{"invoice": {id, number,
  status, editable, currency, customer}, "items": [item…], "totals": {count, minutes, amount},
  "billed": [{line, key, kind, entry, amount}…]}`` — an item ``{key, kind, date, project, task,
  who, description, minutes, quantity, rate, cost, currency, source, addable, problems: [{code,
  message}]}``; ``billed`` lists what the invoice's lines carry (the billed badge per line id).
  Needs ``sales.invoices.view`` (feature ``accounting.sales_invoices.read``).
- ``POST invoices/<id>/billable-items`` — ``{items: [key…], grouping: entry|task|day|summary,
  markup_pct, account (a revenue account id, optional), dry_run}``: the pull (J-03-T04). A dry run
  answers 200 ``{"lines": [{description, quantity, unit_price, amount, project, kind, items}],
  "total"}`` — the picker's running total; otherwise 201 with the same plus ``"invoice"`` (the
  invoice detail, as ``GET invoices/<id>``). Refusals: 409 ``billable.already_billed`` (someone
  billed one of the items first; ``params.items`` names them), 400 ``{code, detail, params}`` for
  the other rules (``billable.invoice_not_draft``, ``.contact_mismatch``, ``.currency_mismatch``,
  ``.not_billable``, ``.unknown_item``, ``.no_items``, ``.grouping``, ``.markup``). Needs
  ``sales.invoices.write`` (feature ``accounting.sales_invoices.write``).
- ``GET projects/<id>/unbilled`` — the project's unbilled billable time (minutes, amount) and
  expenses (count, amount at cost) with its customer: the project page's figures and its
  "Invoice unbilled" action. Needs ``accounting.projects.view`` (feature
  ``accounting.projects.read``).

Another organisation's invoice or project is a 404.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.projects.permissions import PROJECTS_VIEW
from numo9.rbac.drf import requires_permission
from numo9.sales.permissions import INVOICES_VIEW
from numo9.sales.permissions import INVOICES_WRITE as INVOICES_WRITE_PERMISSION

from .billing import GROUPINGS, BillingRefused, Item, PlannedLine, billable_items, pull
from .models import BillableLink, BillableLinkStatus

INVOICES_READ = "accounting.sales_invoices.read"
INVOICES_WRITE = "accounting.sales_invoices.write"
PROJECTS_READ = "accounting.projects.read"


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):.2f}"


def _project(project: Any) -> dict[str, str] | None:
    if project is None:
        return None
    return {"id": str(project.public_id), "code": project.code, "name": project.name}


def item_row(item: Item) -> dict[str, Any]:
    return {
        "key": item.key,
        "kind": item.kind,
        "date": item.date.isoformat(),
        "project": _project(item.project),
        "task": None
        if item.task is None
        else {"id": str(item.task.public_id), "name": item.task.name},
        "who": item.who,
        "description": item.description,
        "minutes": item.minutes,
        "quantity": f"{item.quantity:.4f}",
        "rate": None if item.rate is None else f"{item.rate:.2f}",
        "cost": _money(item.cost),
        "currency": item.currency,
        "source": item.source,
        "addable": item.addable,
        "problems": [{"code": code, "message": message} for code, message in item.problems],
    }


def line_row(line: PlannedLine) -> dict[str, Any]:
    return {
        "description": line.description,
        "quantity": f"{line.quantity:.4f}",
        "unit_price": f"{line.unit_price:.4f}",
        "amount": _money(line.amount),
        "project": _project(line.project),
        "kind": line.kind,
        "items": [item.key for item in line.items],
    }


def billed_rows(invoice: Any) -> list[dict[str, Any]]:
    """What the invoice's lines carry now (active links)."""
    links = (
        BillableLink.objects.filter(invoice=invoice, status=BillableLinkStatus.ACTIVE)
        .select_related("invoice_line", "time_entry", "bill_line", "claim_line")
        .order_by("pk")
    )
    return [
        {
            "line": str(link.invoice_line.public_id) if link.invoice_line else None,
            "key": str(link.line_key),
            "kind": link.kind,
            "entry": str(link.entry.public_id),
            "amount": _money(link.amount),
        }
        for link in links
    ]


def _invoice(public_id: Any) -> Any:
    from numo9.sales.models import Invoice

    found = (
        Invoice.objects.select_related("contact", "organisation", "current_revision")
        .filter(public_id=public_id, deleted_at__isnull=True)
        .first()
    )
    if found is None:
        raise NotFound(_("There's no invoice with this id in this organisation."))
    return found


def _refused(error: BillingRefused) -> Response:
    code = str(getattr(error, "code", "") or "billable")
    return Response(
        {
            "code": code,
            "detail": " ".join(str(m) for m in error.messages),
            **({"params": error.params} if getattr(error, "params", None) else {}),
        },
        status=status.HTTP_409_CONFLICT
        if code == "billable.already_billed"
        else status.HTTP_400_BAD_REQUEST,
    )


def _day(text: str | None) -> dt.date | None:
    if not text:
        return None
    try:
        return dt.date.fromisoformat(text)
    except ValueError:
        raise serializers.ValidationError({"until": [_("Enter a date as YYYY-MM-DD.")]}) from None


def _filter_project(public_id: str | None) -> Any:
    if not public_id:
        return None
    from numo9.projects.models import Project

    found = Project.objects.filter(public_id=public_id, deleted_at__isnull=True).first()
    if found is None:
        raise serializers.ValidationError({"project": [_("That project doesn't exist.")]})
    return found


class PullSerializer(serializers.Serializer[Any]):
    items = serializers.ListField(child=serializers.CharField(max_length=80), max_length=2000)
    grouping = serializers.ChoiceField(choices=GROUPINGS, default="entry")
    markup_pct = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=Decimal("0"), default=Decimal("0")
    )
    account = serializers.UUIDField(required=False, allow_null=True, default=None)
    dry_run = serializers.BooleanField(required=False, default=False)


class BillableItemsView(APIView):
    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(INVOICES_READ)
    @extend_schema(
        operation_id="invoice_billable_items_list",
        parameters=[
            OpenApiParameter("project", OpenApiTypes.UUID),
            OpenApiParameter("until", OpenApiTypes.DATE),
            OpenApiParameter("kinds", str, description="time, expenses or time,expenses"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        invoice = _invoice(public_id)
        query = request.query_params
        try:
            project = _filter_project(query.get("project"))
        except serializers.ValidationError as error:
            return Response(error.detail, status=status.HTTP_400_BAD_REQUEST)
        kinds = [k.strip() for k in (query.get("kinds") or "time,expenses").split(",") if k]
        items = billable_items(
            invoice,
            project=project,
            until=_day(query.get("until")),
            kinds=[k for k in kinds if k in ("time", "expenses")] or ["time", "expenses"],
        )
        addable = [item for item in items if item.addable]
        return Response(
            {
                "invoice": {
                    "id": str(invoice.public_id),
                    "number": invoice.number,
                    "status": invoice.status,
                    "editable": invoice.status == "draft",
                    "currency": invoice.currency,
                    "customer": {
                        "id": str(invoice.contact.public_id),
                        "name": invoice.contact.display_name,
                    },
                },
                "items": [item_row(item) for item in items],
                "totals": {
                    "count": len(addable),
                    "minutes": sum(item.minutes for item in addable),
                    "amount": _money(sum((item.cost for item in addable), Decimal("0"))),
                },
                "billed": billed_rows(invoice),
            }
        )

    @requires_permission(INVOICES_WRITE_PERMISSION.key)
    @requires_feature(INVOICES_WRITE)
    @extend_schema(
        operation_id="invoice_billable_items_add",
        request=PullSerializer,
        responses={200: OpenApiTypes.OBJECT, 201: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.ledger.models import Account
        from numo9.sales.invoices_api import _invoice as sales_invoice
        from numo9.sales.invoices_api import invoice_detail

        invoice = _invoice(public_id)
        incoming = PullSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        account = None
        if values.get("account"):
            account = Account.objects.filter(
                public_id=values["account"], type="revenue", deleted_at__isnull=True
            ).first()
            if account is None:
                return Response(
                    {"account": [_("Choose a revenue account.")]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        try:
            result = pull(
                invoice,
                values["items"],
                grouping=values["grouping"],
                markup_pct=values["markup_pct"],
                account=account,
                user=request.user,
                dry_run=values["dry_run"],
            )
        except BillingRefused as error:
            return _refused(error)
        body: dict[str, Any] = {
            "lines": [line_row(line) for line in result.lines],
            "total": _money(result.total),
        }
        if values["dry_run"]:
            return Response(body)
        body["invoice"] = invoice_detail(sales_invoice(invoice.public_id))
        return Response(body, status=status.HTTP_201_CREATED)


class ProjectUnbilledView(APIView):
    @requires_permission(PROJECTS_VIEW.key)
    @requires_feature(PROJECTS_READ)
    @extend_schema(operation_id="project_unbilled", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.currencies.rates import base_currency
        from numo9.projects.models import Project

        from .billing import (
            bill_item,
            claim_item,
            time_item,
            unbilled_bill_lines,
            unbilled_claim_lines,
            unbilled_time,
        )

        project = (
            Project.objects.select_related("contact", "organisation")
            .filter(public_id=public_id, deleted_at__isnull=True)
            .first()
        )
        if project is None:
            raise NotFound(_("There's no project with this id in this organisation."))
        base = base_currency(project.organisation)
        times = [time_item(entry, base) for entry in unbilled_time(project=project)]
        expenses = [bill_item(line) for line in unbilled_bill_lines(project=project)]
        expenses += [claim_item(line) for line in unbilled_claim_lines(project=project)]
        by_currency: dict[str, Decimal] = {}
        for item in expenses:
            by_currency[item.currency] = by_currency.get(item.currency, Decimal("0")) + item.cost
        contact = project.contact if project.contact_id else None
        return Response(
            {
                "project": _project(project),
                "customer": None
                if contact is None
                else {"id": str(contact.public_id), "name": contact.display_name},
                "currency": base,
                "time": {
                    "count": len(times),
                    "minutes": sum(item.minutes for item in times),
                    "amount": _money(sum((item.cost for item in times), Decimal("0"))),
                },
                "expenses": {
                    "count": len(expenses),
                    "amounts": [
                        {"currency": code, "amount": _money(amount)}
                        for code, amount in sorted(by_currency.items())
                    ],
                },
            }
        )
