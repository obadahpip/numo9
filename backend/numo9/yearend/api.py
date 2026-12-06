"""Year-end endpoints, under ``/api/v1/o/<org>/payroll/year-end/``.

- ``GET transmitter`` / ``PUT transmitter`` (N-08-T04) — the T619 transmitter settings shown in
  payroll settings: values (prefilled from the organisation settings until saved), whether the
  T619 has everything it needs (``complete`` + ``missing`` field names), the number format
  recognised and the choices. A refusal is 400 ``{"code": "yearend.transmitter.invalid",
  "errors": {field: [message]}}``. Permissions ``payroll.yearend.view`` / ``.manage``.
- T5 worksheet (N-08-T11): ``GET / POST t5/accounts`` + ``DELETE t5/accounts/<id>`` (flagged
  ledger accounts), ``GET / POST t5/recipients`` + ``GET / PATCH / DELETE t5/recipients/<id>``
  (SIN / BN write-only, answers carry the masked identifier only; 409
  ``yearend.t5_recipient.in_use``), ``GET <year>/t5/worksheet``, ``POST
  <year>/t5/worksheet/refresh`` (ledger lines → payments), ``POST <year>/t5/payments`` (manual)
  and ``PATCH / DELETE <year>/t5/payments/<id>`` (recipient; manual ones also kind, amount, date;
  a ledger payment can't be deleted or re-valued here: 409 / 400).

Feature keys: ``payroll.core.read`` / ``payroll.core.write`` until ``payroll.yearend`` is added
with the full year-end API (N-08-T20) — a one-line change of ``READ`` / ``WRITE`` here.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .models import (
    MAX_TAX_YEAR,
    MIN_TAX_YEAR,
    T5AccountFlag,
    T5IncomeKind,
    T5Payment,
    T5PaymentSource,
    T5Recipient,
    TransmitterLanguage,
    TransmitterSettings,
    TransmitterType,
)
from .permissions import YEAREND_MANAGE, YEAREND_VIEW
from .t5 import accounts_json, recipient_json, refresh_worksheet, worksheet
from .transmitter import FIELDS, save_transmitter, transmitter_for

#: Seam: N-08-T20 replaces these with the ``payroll.yearend`` keys.
READ = "payroll.core.read"
WRITE = "payroll.core.write"


def refusal(error: DjangoValidationError, code: str) -> Response:
    errors = {
        field: [str(m) for m in messages]
        for field, messages in getattr(error, "message_dict", {"__all__": error.messages}).items()
    }
    return Response({"code": code, "errors": errors}, status=status.HTTP_400_BAD_REQUEST)


def _choices(choices: Any) -> list[dict[str, str]]:
    return [{"value": value, "label": str(label)} for value, label in choices]


def transmitter_json(row: TransmitterSettings) -> dict[str, Any]:
    return {
        **{name: getattr(row, name) for name in FIELDS},
        "saved": row.pk is not None,
        "number_kind": row.number_kind,
        "complete": row.complete,
        "missing": row.missing(),
        "choices": {
            "transmitter_type": _choices(TransmitterType.choices),
            "language": _choices(TransmitterLanguage.choices),
        },
    }


class TransmitterView(APIView):
    queryset = TransmitterSettings._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_transmitter",
        summary="The T619 transmitter settings (number, type, contact)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(transmitter_json(transmitter_for(current_org())))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_transmitter_update",
        summary="Save the T619 transmitter settings",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        data = request.data if isinstance(request.data, dict) else {}
        try:
            row = save_transmitter(current_org(), data, acting_user())
        except DjangoValidationError as error:
            return refusal(error, "yearend.transmitter.invalid")
        return Response(transmitter_json(row))


# ---- T5 worksheet (N-08-T11) ------------------------------------------------------------------

RECIPIENT_FIELDS: tuple[str, ...] = (
    "recipient_type",
    "last_name",
    "first_name",
    "second_holder",
    "business_name",
    "address_line1",
    "address_line2",
    "city",
    "province",
    "postal_code",
    "country",
)


def _uuid(value: Any) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value))
    except (TypeError, ValueError):
        return None


def _get(model: Any, public_id: Any) -> Any:
    found = model.objects.filter(public_id=_uuid(public_id), deleted_at__isnull=True).first()
    if found is None:
        raise NotFound(_("There's nothing with this id in this organisation."))
    return found


def _body(request: Request) -> dict[str, Any]:
    return request.data if isinstance(request.data, dict) else {}


def _year(value: Any) -> int:
    year = int(value)
    if not MIN_TAX_YEAR <= year <= MAX_TAX_YEAR:
        raise NotFound(_("There's no such tax year."))
    return year


def recipient_detail(recipient: T5Recipient) -> dict[str, Any]:
    return {
        **(recipient_json(recipient) or {}),
        **{name: getattr(recipient, name) for name in RECIPIENT_FIELDS},
        "contact": (
            {"id": str(recipient.contact.public_id), "name": recipient.contact.display_name}
            if recipient.contact is not None
            else None
        ),
    }


def _apply_recipient(recipient: T5Recipient, data: dict[str, Any]) -> None:
    for name in RECIPIENT_FIELDS:
        if name in data:
            setattr(recipient, name, "" if data[name] is None else str(data[name]))
    # SIN / BN are write-only: sent to set or replace, never returned
    for name in ("sin", "bn"):
        if name in data:
            setattr(recipient, name, "" if data[name] is None else str(data[name]))
    if "contact" in data:
        from numo9.contacts.models import Contact

        if data["contact"] in (None, ""):
            recipient.contact = None
        else:
            contact = Contact.objects.filter(public_id=_uuid(data["contact"])).first()
            if contact is None:
                raise DjangoValidationError(
                    {"contact": [_("There's no contact with this id in this organisation.")]}
                )
            recipient.contact = contact


class T5AccountsView(APIView):
    queryset = T5AccountFlag._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="payroll_yearend_t5_accounts", responses={200: OpenApiTypes.OBJECT})
    def get(self, request: Request, org: Any) -> Response:
        return Response({"results": accounts_json()})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_account_flag",
        summary="Flag a ledger account as T5 dividends or interest paid",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.ledger.models import Account

        data = _body(request)
        given = _uuid(data.get("account"))
        account = None if given is None else Account.objects.filter(public_id=given).first()
        kind = str(data.get("kind", ""))
        errors: dict[str, list[str]] = {}
        if account is None:
            errors["account"] = [_("There's no account with this id in this organisation.")]
        if kind not in T5IncomeKind.values:
            errors["kind"] = [_("Choose dividends or interest.")]
        if (
            not errors
            and T5AccountFlag.objects.filter(account=account, deleted_at__isnull=True).exists()
        ):
            errors["account"] = [_("This account is already on the T5 worksheet.")]
        if errors:
            return Response(
                {"code": "yearend.t5_account.invalid", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )
        flag = T5AccountFlag(organisation=current_org(), account=account, kind=kind)
        flag.save()
        return Response({"id": str(flag.public_id), "kind": kind}, status=status.HTTP_201_CREATED)


class T5AccountView(APIView):
    queryset = T5AccountFlag._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(operation_id="payroll_yearend_t5_account_unflag", responses={204: None})
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        _get(T5AccountFlag, public_id).soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class T5RecipientsView(APIView):
    queryset = T5Recipient._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipients", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any) -> Response:
        rows = T5Recipient.objects.filter(deleted_at__isnull=True).select_related("contact")
        return Response({"results": [recipient_detail(r) for r in rows]})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_create",
        summary="Add a T5 recipient (SIN / BN write-only, stored encrypted)",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        recipient = T5Recipient(organisation=current_org(), created_by=acting_user())
        try:
            _apply_recipient(recipient, _body(request))
            recipient.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_recipient.invalid")
        return Response(recipient_detail(recipient), status=status.HTTP_201_CREATED)


class T5RecipientView(APIView):
    queryset = T5Recipient._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient", responses={200: OpenApiTypes.OBJECT}
    )
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        return Response(recipient_detail(_get(T5Recipient, public_id)))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_update",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, public_id: Any) -> Response:
        recipient = _get(T5Recipient, public_id)
        try:
            _apply_recipient(recipient, _body(request))
            recipient.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_recipient.invalid")
        return Response(recipient_detail(recipient))

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_recipient_delete",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, public_id: Any) -> Response:
        recipient = _get(T5Recipient, public_id)
        if T5Payment.objects.filter(recipient=recipient, deleted_at__isnull=True).exists():
            return Response(
                {
                    "code": "yearend.t5_recipient.in_use",
                    "detail": _("Payments on the worksheet name this recipient: move them first."),
                },
                status=status.HTTP_409_CONFLICT,
            )
        recipient.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class T5WorksheetView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payroll_yearend_t5_worksheet",
        summary="The T5 worksheet of a tax year: payments, totals, recipients, problems",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, year: int) -> Response:
        return Response(worksheet(current_org(), _year(year)))


class T5RefreshView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_refresh",
        summary="List the year's journal lines on the flagged accounts on the worksheet",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        organisation = current_org()
        result = refresh_worksheet(organisation, _year(year))
        return Response(
            {
                **worksheet(organisation, int(year)),
                "refreshed": {
                    "added": result.added,
                    "removed": result.removed,
                    "matched": result.matched,
                },
            }
        )


def _apply_payment(payment: T5Payment, data: dict[str, Any]) -> None:
    manual = payment.source == T5PaymentSource.MANUAL
    if "recipient" in data:
        payment.recipient = (
            None if data["recipient"] in (None, "") else _get(T5Recipient, data["recipient"])
        )
    if manual:
        if "kind" in data:
            payment.kind = str(data["kind"])
        if "description" in data:
            payment.description = str(data["description"] or "")[:200]
        try:
            if "amount" in data:
                payment.amount = Decimal(str(data["amount"]))
            if "date" in data:
                payment.date = dt.date.fromisoformat(str(data["date"]))
        except (InvalidOperation, ValueError) as error:
            raise DjangoValidationError(
                {"amount" if "amount" in data else "date": [_("Enter a valid value.")]}
            ) from error
    elif {"kind", "amount", "date"} & set(data):
        raise DjangoValidationError(
            {"amount": [_("A payment from the ledger changes in its journal, not here.")]}
        )


class T5PaymentsView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_create",
        summary="Enter a dividend or interest payment on the T5 worksheet",
        request=OpenApiTypes.OBJECT,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, year: int) -> Response:
        payment = T5Payment(
            organisation=current_org(),
            tax_year=_year(year),
            source=T5PaymentSource.MANUAL,
            created_by=acting_user(),
        )
        try:
            _apply_payment(payment, _body(request))
            payment.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_payment.invalid")
        return Response({"id": str(payment.public_id)}, status=status.HTTP_201_CREATED)


class T5PaymentView(APIView):
    queryset = T5Payment._base_manager.none()

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_update",
        summary="Choose a payment's recipient (manual payments: also kind, amount, date)",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        payment = _get(T5Payment, public_id)
        if payment.tax_year != _year(year):
            raise NotFound(_("There's nothing with this id in this organisation."))
        try:
            _apply_payment(payment, _body(request))
            payment.save()
        except DjangoValidationError as error:
            return refusal(error, "yearend.t5_payment.invalid")
        return Response({"id": str(payment.public_id)})

    @requires_permission(YEAREND_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payroll_yearend_t5_payment_delete",
        responses={204: None, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, year: int, public_id: Any) -> Response:
        payment = _get(T5Payment, public_id)
        if payment.tax_year != _year(year):
            raise NotFound(_("There's nothing with this id in this organisation."))
        if payment.source != T5PaymentSource.MANUAL:
            return Response(
                {
                    "code": "yearend.t5_payment.ledger",
                    "detail": _(
                        "A payment from the ledger goes away when its journal is reversed."
                    ),
                },
                status=status.HTTP_409_CONFLICT,
            )
        payment.soft_delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
