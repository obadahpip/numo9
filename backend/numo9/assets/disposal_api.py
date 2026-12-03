"""Disposals API (I-05-T09), under ``/api/v1/o/<org>/assets``.

- ``POST assets/<id>/dispose/preview`` — both books of the disposal the person is entering
  (I-05-T06 ``preview``; nothing is saved): the catch-up amortization, cost and accumulated
  amortization removed, NBV, gain or loss; the CCA class, tax year, capital cost, disposition
  (lesser of proceeds and capital cost), capital gain and the class's UCC before / after; the
  journal's lines with their books and the totals per book;
- ``POST assets/<id>/dispose`` — post it: **201** with the disposal (I-05-T06);
- ``GET assets/disposals`` — the organisation's disposals, newest first (``asset``, ``from``,
  ``to``, ``status`` filters), each with ``can_reverse`` and, when it can't, why (the Disposed
  tab's Undo link, I-05-T07); ``GET assets/disposals/<id>`` — one disposal;
- ``POST assets/disposals/<id>/reverse`` ``{reason}`` — reverse it (I-05-T07);
- ``GET assets/disposal-proceeds`` — posted invoices and receive money with proceeds in the
  clearing account not linked yet (the drawer's picker, I-05-T08).

Body of preview / dispose: ``disposal_date``, ``kind`` (sale / scrap / trade_in / lost),
``proceeds`` (CAD; optional with a linked document), ``cost_pct`` (default 100), ``currency`` +
``foreign_proceeds`` (+ ``exchange_rate``, else the rate of the date), ``invoice`` or
``bank_transaction`` (ids), ``trade_in_for`` (asset id), ``notes``.

Refusals of the books' state (not registered, a lock date, a posted CCA claim, a later run, not
the latest disposal…, ``disposals.CONFLICT_CODES``) answer **409** ``{code, detail}`` — the detail
names the lock ("GL locked to 30 Nov 2026: …"); input refusals 400 ``{field: [message]}`` with the
rule's code. Features ``accounting.fixed_assets.read`` / ``.write`` (402 naming Accounting
without them); permissions ``assets.view`` to read and ``assets.dispose`` to preview, post and
reverse (they post journals). Cross-organisation ids are 404 (tenant manager).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.contacts.api import drf_errors
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, WRITE, one
from .disposal_models import AssetDisposal, DisposalKind, DisposalStatus
from .disposals import (
    DisposalPreview,
    DisposalRequest,
    LinkedProceeds,
    can_reverse,
    open_proceeds,
    post_disposal,
    preview,
    reverse_disposal,
)
from .models import FixedAsset
from .permissions import ASSETS_DISPOSE, ASSETS_VIEW
from .runs import journal_label


def money(value: Decimal | None) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def refused(error: DjangoValidationError) -> Response:
    """400 ``{field: [message]}`` for an input refusal; 409 ``{code, detail}`` for the books' state
    (``disposals.CONFLICT_CODES`` and the other refusals without a field)."""
    if hasattr(error, "error_dict"):
        raise drf_errors(error) from None
    code = str(getattr(error, "code", "") or "assets.disposal.refused")
    return Response({"code": code, "detail": error.messages[0]}, status=status.HTTP_409_CONFLICT)


class DisposeSerializer(serializers.Serializer[Any]):
    disposal_date = serializers.DateField()
    kind = serializers.ChoiceField(choices=DisposalKind.choices, default=DisposalKind.SALE)
    proceeds = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    cost_pct = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False, default=Decimal("100.00")
    )
    currency = serializers.CharField(max_length=3, required=False, allow_blank=True, default="")
    foreign_proceeds = serializers.DecimalField(
        max_digits=18, decimal_places=2, required=False, allow_null=True
    )
    exchange_rate = serializers.DecimalField(
        max_digits=20, decimal_places=10, required=False, allow_null=True
    )
    invoice = serializers.UUIDField(required=False, allow_null=True)
    bank_transaction = serializers.UUIDField(required=False, allow_null=True)
    trade_in_for = serializers.UUIDField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


def _document(model: Any, ref: Any, field: str, message: str) -> Any:
    if ref is None:
        return None
    found = model.objects.filter(public_id=ref).first()
    if found is None:
        raise ValidationError({field: [message]})
    return found


def request_of(data: dict[str, Any]) -> DisposalRequest:
    from numo9.banking.models import BankTransaction
    from numo9.sales.models import Invoice

    return DisposalRequest(
        disposal_date=data["disposal_date"],
        kind=data.get("kind") or DisposalKind.SALE,
        proceeds=data.get("proceeds") or Decimal("0.00"),
        cost_pct=Decimal(data.get("cost_pct", Decimal("100.00"))),
        currency=(data.get("currency") or "").upper(),
        foreign_proceeds=data.get("foreign_proceeds"),
        exchange_rate=data.get("exchange_rate"),
        invoice=_document(
            Invoice, data.get("invoice"), "invoice", _("That invoice doesn't exist.")
        ),
        bank_transaction=_document(
            BankTransaction,
            data.get("bank_transaction"),
            "bank_transaction",
            _("That receive money transaction doesn't exist."),
        ),
        trade_in_for=_document(
            FixedAsset, data.get("trade_in_for"), "trade_in_for", _("That asset doesn't exist.")
        ),
        notes=data.get("notes") or "",
    )


def account_json(account: Any) -> dict[str, Any]:
    return {"id": str(account.public_id), "code": account.code, "name": account.name}


def asset_ref(asset: FixedAsset) -> dict[str, Any]:
    return {"id": str(asset.public_id), "number": asset.number, "name": asset.name}


def link_json(linked: LinkedProceeds) -> dict[str, Any]:
    return {
        "kind": linked.kind,
        "id": str(linked.document.public_id),
        "label": linked.label,
        "date": linked.date,
        "amount": money(linked.amount),
        "currency": linked.currency,
        "foreign": money(linked.foreign),
    }


def journal_json(spec: Any) -> dict[str, Any]:
    from numo9.ledger.models import Account

    ids = [
        line.account if isinstance(line.account, int) else line.account.pk for line in spec.lines
    ]
    accounts = {a.pk: a for a in Account._base_manager.filter(pk__in=ids)}
    totals: dict[str, list[Decimal]] = {"accounting": [Decimal(0)] * 2, "tax": [Decimal(0)] * 2}
    lines = []
    for line in spec.lines:
        account = accounts[line.account if isinstance(line.account, int) else line.account.pk]
        for book in ("accounting", "tax") if line.book == "both" else (line.book,):
            totals[book][0] += Decimal(line.debit)
            totals[book][1] += Decimal(line.credit)
        lines.append(
            {
                "account": account_json(account),
                "debit": money(line.debit),
                "credit": money(line.credit),
                "book": line.book,
                "description": line.description,
            }
        )
    return {
        "date": spec.date,
        "lines": lines,
        "totals": {
            book: {"debit": money(debit), "credit": money(credit)}
            for book, (debit, credit) in totals.items()
        },
    }


def result_of(gain_loss: Decimal) -> str:
    return "gain" if gain_loss > 0 else "loss" if gain_loss < 0 else "none"


def preview_json(shown: DisposalPreview) -> dict[str, Any]:
    book, tax, catch = shown.book, shown.tax, shown.catch_up
    request = shown.request
    document = request.invoice or request.bank_transaction
    return {
        "asset": asset_ref(shown.asset),
        "disposal_date": request.disposal_date,
        "kind": request.kind,
        "cost_pct": money(book.cost_pct),
        "is_full": book.is_full,
        "proceeds": {
            "amount": money(shown.proceeds.amount),
            "currency": shown.proceeds.currency,
            "foreign": money(shown.proceeds.foreign),
            "rate": None if shown.proceeds.rate is None else str(shown.proceeds.rate),
            "rate_date": shown.proceeds.rate_date,
            "rate_source": shown.proceeds.rate_source,
        },
        "link": None
        if document is None
        else {
            "kind": "invoice" if request.invoice is not None else "receive",
            "id": str(document.public_id),
        },
        "accounting": {
            "catch_up": {
                "amount": money(catch.amount),
                "from": catch.start,
                "to": catch.end,
                "months": catch.months,
            },
            "cost_before": money(book.cost_before),
            "cost_removed": money(book.cost_disposed),
            "accum_before": money(book.accum_before),
            "accum_removed": money(book.accum_disposed),
            "nbv": money(book.nbv),
            "proceeds": money(book.proceeds),
            "gain_loss": money(book.gain_loss),
            "result": result_of(book.gain_loss),
            "cost_after": money(book.cost_after),
            "accum_after": money(book.accum_after),
            "residual_after": money(shown.residual_after),
            "resume_from": shown.resume_from,
        },
        "tax": {
            "tax_year": shown.tax_year,
            "class_no": shown.class_no,
            "capital_cost": money(tax.capital_cost),
            "proceeds": money(tax.proceeds),
            "disposition": money(tax.disposition),
            "capital_gain": money(tax.capital_gain),
            "has_capital_gain": tax.capital_gain > 0,
            "ucc_before": money(shown.pool.ucc_before),
            "ucc_after": money(shown.pool.ucc_after),
        },
        "journal": journal_json(shown.journal),
    }


def person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"name": user.name or user.email}


def entry_json(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {"id": str(entry.public_id), "number": journal_label(entry), "date": entry.date}


def disposal_json(row: AssetDisposal, user: Any = None) -> dict[str, Any]:
    allowed, why = can_reverse(row, user) if row.status == DisposalStatus.POSTED else (False, "")
    document = row.invoice or row.bank_transaction
    return {
        "id": str(row.public_id),
        "asset": asset_ref(row.asset),
        "asset_type": row.asset_type.name,
        "disposal_date": row.disposal_date,
        "kind": row.kind,
        "kind_label": str(row.get_kind_display()),
        "status": row.status,
        "status_label": str(row.get_status_display()),
        "cost_pct": money(row.cost_pct),
        "is_full": row.is_full,
        "proceeds": money(row.proceeds),
        "currency": row.currency,
        "foreign_proceeds": money(row.foreign_proceeds),
        "exchange_rate": None if row.exchange_rate is None else str(row.exchange_rate),
        "link": None
        if document is None
        else {
            "kind": "invoice" if row.invoice_id else "receive",
            "id": str(document.public_id),
            "label": str(_("Invoice %(number)s") % {"number": row.invoice.number})
            if row.invoice is not None
            else str(_("Receive money %(date)s") % {"date": document.date.isoformat()}),
        },
        "trade_in_for": asset_ref(row.trade_in_for) if row.trade_in_for else None,
        "notes": row.notes,
        "accounting": {
            "catch_up": money(row.catch_up),
            "catch_up_from": row.catch_up_from,
            "catch_up_months": row.catch_up_months,
            "cost_removed": money(row.cost_disposed),
            "accum_removed": money(row.accum_disposed),
            "nbv": money(row.nbv_disposed),
            "gain_loss": money(row.gain_loss),
            "result": result_of(Decimal(row.gain_loss)),
        },
        "tax": {
            "tax_year": row.tax_year,
            "class_no": row.cca_class_no,
            "capital_cost": money(row.capital_cost),
            "disposition": money(row.tax_disposition),
            "capital_gain": money(row.capital_gain),
            "has_capital_gain": row.has_capital_gain,
        },
        "journal": entry_json(row.journal),
        "reversal_journal": entry_json(row.reversal_journal),
        "posted_at": row.posted_at,
        "posted_by": person(row.posted_by),
        "reversed_at": row.reversed_at,
        "reversed_by": person(row.reversed_by),
        "reversal_reason": row.reversal_reason,
        "can_reverse": allowed,
        "reverse_blocked": why,
    }


def disposals() -> Any:
    return AssetDisposal.objects.select_related(
        "asset",
        "asset_type",
        "journal",
        "reversal_journal",
        "invoice",
        "bank_transaction",
        "trade_in_for",
        "posted_by",
        "reversed_by",
    )


def one_disposal(public_id: Any) -> AssetDisposal:
    found: AssetDisposal | None = disposals().filter(public_id=public_id).first()
    if found is None:
        raise NotFound
    return found


class DisposePreviewView(APIView):
    queryset = FixedAsset._base_manager.none()

    @requires_permission(ASSETS_DISPOSE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_dispose_preview",
        summary="Both books of a disposal: catch-up, gain or loss, disposition, journal (nothing "
        "saved)",
        request=DisposeSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        asset = one(public_id)  # 404 before anything is read from the body
        incoming = DisposeSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            shown = preview(
                current_org(), asset, request_of(incoming.validated_data), user=request.user
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response(preview_json(shown))


class DisposeView(APIView):
    queryset = FixedAsset._base_manager.none()

    @requires_permission(ASSETS_DISPOSE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_dispose",
        summary="Post the disposal: one journal in both books, the asset and its CCA pool",
        request=DisposeSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        asset = one(public_id)  # 404 before anything is read from the body
        incoming = DisposeSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            row = post_disposal(
                current_org(), asset, request_of(incoming.validated_data), user=request.user
            )
        except DjangoValidationError as error:
            return refused(error)
        return Response(
            disposal_json(one_disposal(row.public_id), request.user),
            status=status.HTTP_201_CREATED,
        )


def _date_param(params: Any, name: str) -> dt.date | None:
    value = params.get(name)
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        raise ValidationError({name: [_("Enter a date as YYYY-MM-DD.")]}) from None


class DisposalListView(APIView):
    queryset = AssetDisposal._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_disposals",
        summary="Disposals of the organisation, newest first, with the undo state",
        parameters=[
            OpenApiParameter("asset", OpenApiTypes.UUID, required=False),
            OpenApiParameter("from", OpenApiTypes.DATE, required=False),
            OpenApiParameter("to", OpenApiTypes.DATE, required=False),
            OpenApiParameter("status", OpenApiTypes.STR, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = disposals()
        if request.query_params.get("asset"):
            try:
                rows = rows.filter(asset__public_id=request.query_params["asset"])
            except DjangoValidationError:
                raise ValidationError({"asset": [_("That asset doesn't exist.")]}) from None
        start = _date_param(request.query_params, "from")
        end = _date_param(request.query_params, "to")
        if start is not None:
            rows = rows.filter(disposal_date__gte=start)
        if end is not None:
            rows = rows.filter(disposal_date__lte=end)
        wanted = request.query_params.get("status")
        if wanted:
            if wanted not in DisposalStatus.values:
                raise ValidationError({"status": [_("Choose posted or reversed.")]})
            rows = rows.filter(status=wanted)
        found = list(rows.order_by("-disposal_date", "-created_at", "-pk")[:500])
        return Response({"results": [disposal_json(row, request.user) for row in found]})


class DisposalDetailView(APIView):
    queryset = AssetDisposal._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_disposal", summary="One disposal", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(disposal_json(one_disposal(public_id), request.user))


class ReverseSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


class DisposalReverseView(APIView):
    queryset = AssetDisposal._base_manager.none()

    @requires_permission(ASSETS_DISPOSE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="assets_disposal_reverse",
        summary="Reverse a disposal while its period is open (reason required)",
        request=ReverseSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        row = one_disposal(public_id)  # 404 before anything is read from the body
        incoming = ReverseSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            reverse_disposal(row, reason=incoming.validated_data["reason"], user=request.user)
        except DjangoValidationError as error:
            return refused(error)
        return Response(disposal_json(one_disposal(public_id), request.user))


class DisposalProceedsView(APIView):
    queryset = AssetDisposal._base_manager.none()

    @requires_permission(ASSETS_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="assets_disposal_proceeds",
        summary="Invoices and receive money with disposal proceeds not linked yet",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response({"results": [link_json(item) for item in open_proceeds(current_org())]})
