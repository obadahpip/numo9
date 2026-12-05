"""Corporate tax API (G-08-T14), under ``/api/v1/o/<org>/tax/corporate/``.

The tax year is the calendar year it ends in (``/tax/corporate/2026``), as for the CCA claim.

- ``GET <tax_year>`` — the computation: the latest version (steps 1–8, inputs snapshot, totals,
  who / when), whether it is out of date and why, the label (*Estimate for accountant review*
  until confirmed), the confirmed version, what changed since it and the provision preview;
- ``POST <tax_year>/compute`` ``{loss_to_apply?}`` — compute (or recompute): 200 with the
  computation; 400 ``{loss_to_apply: [..]}`` above the maximum; 409 ``{code, detail}`` for a
  missing rate;
- ``POST <tax_year>/confirm`` ``{version, attested}`` — confirm the latest version and post the
  provision: 201; 400 without the attestation; 409 stale, not latest, already confirmed, locked,
  no accounts;
- ``GET <tax_year>/versions`` and ``GET <tax_year>/versions/<number>``; ``GET <tax_year>/diff
  ?from=&to=`` (default: the confirmed version → the latest); ``GET <tax_year>/preview
  ?version=`` — the provision journal;
- ``GET / POST <tax_year>/payments`` and ``DELETE <tax_year>/payments/<id>`` — instalments paid
  (manual entry until G-09);
- ``GET / PUT profile`` — the organisation's tax profile with the province allocations.

A tax year Numo9 knows nothing about — no computation, no posting in the year and no CCA claim —
is **404** for every verb of the year's routes. Features ``tax.corporate.read`` / ``.write``
(402 naming Tax without them); permissions ``tax.corporate.view`` / ``.prepare`` / ``.confirm``.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org as _current_org
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .computation import ComputationRefused
from .models import CorptaxError, InstalmentPayment, TaxComputation, TaxComputationVersion
from .permissions import CORPORATE_CONFIRM, CORPORATE_PREPARE, CORPORATE_VIEW
from .provision import INPUT_CODES, ConfirmRefused, confirm, preview_of
from .versions import computation_of, compute, diff, latest, staleness, version_of

READ = "tax.corporate.read"
WRITE = "tax.corporate.write"


def current_org() -> Organisation:
    organisation = _current_org()
    if organisation is None:
        raise NotFound()
    return organisation


def money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"name": user.name or user.email}


def known_year(organisation: Organisation, tax_year: int) -> TaxComputation | None:
    """The year's computation; 404 for a year with no computation, no posting and no CCA claim."""
    from numo9.assets.cca_models import CCAClaimSet
    from numo9.assets.tax_year import TaxYear
    from numo9.ledger.models import LOCKED_STATUSES, JournalEntry

    computation = computation_of(organisation, tax_year)
    if computation is not None:
        return computation
    if 1900 <= tax_year <= 2999:
        year = TaxYear.of(organisation, tax_year)
        with org_context(organisation):
            if (
                JournalEntry.objects.filter(
                    date__gte=year.regular_start,
                    date__lte=year.end,
                    status__in=sorted(LOCKED_STATUSES),
                ).exists()
                or CCAClaimSet.objects.filter(tax_year=tax_year).exists()
            ):
                return None
    raise NotFound(_("There is nothing to compute for the tax year %(year)s.") % {"year": tax_year})


def version_json(version: TaxComputationVersion | None, *, full: bool = True) -> Any:
    if version is None:
        return None
    from .models import VersionStatus

    with org_context(version.organisation):
        version = TaxComputationVersion.objects.select_related(
            "computed_by", "confirmed_by", "provision_journal"
        ).get(pk=version.pk)
    body: dict[str, Any] = {
        "number": version.number,
        "status": version.status,
        "status_label": str(VersionStatus(version.status).label),
        "computed_at": version.created_at,
        "computed_by": person(version.computed_by),
        "confirmed_at": version.confirmed_at,
        "confirmed_by": person(version.confirmed_by),
        "provision_journal": (
            None
            if version.provision_journal is None
            else {
                "id": str(version.provision_journal.public_id),
                "number": version.provision_journal.number,
            }
        ),
        "provision_amount": money(version.provision_amount),
        "totals": {
            name: money(getattr(version, name))
            for name in (
                "net_income_for_tax",
                "taxable_income",
                "federal_tax",
                "provincial_tax",
                "total_tax",
                "paid",
                "balance",
                "loss_created",
            )
        },
    }
    if full:
        body["steps"] = version.steps
        body["inputs"] = version.inputs
    return body


def computation_json(organisation: Organisation, tax_year: int) -> dict[str, Any]:
    from .disclaimer import disclaimer

    computation = computation_of(organisation, tax_year)
    if computation is None:
        return {
            "tax_year": tax_year,
            "computed": False,
            "version": None,
            "label": "estimate",
            "disclaimer": disclaimer(),
        }
    current = latest(computation)
    confirmed = (
        version_of(computation, _number(computation, computation.confirmed_version_id))
        if computation.confirmed_version_id
        else None
    )
    reasons = staleness(computation)
    is_confirmed = current is not None and current.is_confirmed
    return {
        "tax_year": tax_year,
        "computed": current is not None,
        "year": {"start": computation.year_start, "end": computation.year_end},
        "loss_to_apply": money(computation.loss_to_apply),
        "stale": bool(reasons),
        "stale_reasons": reasons,
        "checked_at": computation.checked_at,
        "label": "confirmed" if is_confirmed and not reasons else "estimate",
        "version": version_json(current),
        "confirmed": version_json(confirmed, full=False),
        "changes_since_confirmed": (
            diff(confirmed, current) if current is not None and not is_confirmed else None
        ),
        "provision_preview": (
            preview_of(computation, current) if current is not None and not is_confirmed else None
        ),
        "disclaimer": disclaimer(),
    }


def _number(computation: TaxComputation, pk: int | None) -> int:
    with org_context(computation.organisation):
        return int(TaxComputationVersion.objects.values_list("number", flat=True).get(pk=pk))


def conflict(code: str, message: str, **extra: Any) -> Response:
    return Response({"code": code, "detail": message, **extra}, status=status.HTTP_409_CONFLICT)


def field_error(field: str, code: str, message: str) -> ValidationError:
    return ValidationError({field: [serializers.ErrorDetail(message, code=code)]})


def parse_amount(value: Any, field: str) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).replace(",", "").replace(" ", "").strip())
    except InvalidOperation as error:
        raise field_error(field, "invalid", _("Enter an amount, e.g. 8500.00.")) from error


class ComputeSerializer(serializers.Serializer[Any]):
    loss_to_apply = serializers.CharField(required=False, allow_null=True, allow_blank=True)


class ConfirmSerializer(serializers.Serializer[Any]):
    version = serializers.IntegerField(min_value=1)
    attested = serializers.BooleanField(default=False)


class PaymentSerializer(serializers.Serializer[Any]):
    paid_on = serializers.DateField()
    amount = serializers.CharField()
    reference = serializers.CharField(max_length=120, required=False, allow_blank=True)


class AllocationSerializer(serializers.Serializer[Any]):
    province = serializers.CharField(max_length=2)
    percent = serializers.DecimalField(max_digits=5, decimal_places=2)


class ProfileSerializer(serializers.Serializer[Any]):
    ccpc = serializers.BooleanField(required=False)
    business_limit_share = serializers.DecimalField(max_digits=5, decimal_places=2, required=False)
    business_limit_reduction = serializers.DecimalField(
        max_digits=5, decimal_places=2, required=False
    )
    associated_group_note = serializers.CharField(max_length=500, required=False, allow_blank=True)
    first_tax_year_start = serializers.DateField(required=False, allow_null=True)
    expense_account = serializers.UUIDField(required=False, allow_null=True)
    payable_account = serializers.UUIDField(required=False, allow_null=True)
    allocations = AllocationSerializer(many=True, required=False)


class ComputationView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_computation",
        summary="The corporate tax computation of a tax year (latest version, staleness, preview)",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        return Response(computation_json(organisation, tax_year))


class ComputeView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_compute",
        summary="Compute (or recompute) the tax year; a changed result is a new draft version",
        request=ComputeSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, tax_year: int) -> Response:
        from .versions import KEEP

        organisation = current_org()
        known_year(organisation, tax_year)
        incoming = ComputeSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        loss: Any = KEEP
        if "loss_to_apply" in values:
            loss = parse_amount(values["loss_to_apply"], "loss_to_apply")
        try:
            compute(organisation, tax_year, user=request.user, loss_to_apply=loss)
        except ComputationRefused as refused:
            if refused.code == "tax.corporate.loss_too_much":
                raise field_error("loss_to_apply", refused.code, refused.message) from refused
            return conflict(refused.code, refused.message)
        return Response(computation_json(organisation, tax_year))


class ConfirmView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_CONFIRM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_confirm",
        summary="Confirm the latest version as the accountant and post the provision journal",
        request=ConfirmSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        incoming = ConfirmSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        try:
            confirm(
                organisation,
                tax_year,
                number=values["version"],
                user=request.user,
                attested=values["attested"],
            )
        except ConfirmRefused as refused:
            if refused.code in INPUT_CODES:
                raise field_error("attested", refused.code, refused.message) from refused
            if refused.code == "tax.corporate.not_found":
                raise NotFound(refused.message) from refused
            return conflict(refused.code, refused.message)
        return Response(computation_json(organisation, tax_year), status=status.HTTP_201_CREATED)


class VersionsView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_versions",
        summary="Every version of the tax year's computation, newest first",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        computation = known_year(organisation, tax_year)
        if computation is None:
            return Response({"tax_year": tax_year, "versions": []})
        with org_context(organisation):
            rows = list(TaxComputationVersion.objects.filter(computation=computation))
        return Response(
            {"tax_year": tax_year, "versions": [version_json(row, full=False) for row in rows]}
        )


class VersionView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_version",
        summary="One version of the tax year's computation with its steps and inputs",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int, number: int) -> Response:
        organisation = current_org()
        computation = known_year(organisation, tax_year)
        found = version_of(computation, number) if computation is not None else None
        if found is None:
            raise NotFound()
        return Response(version_json(found))


def number_param(request: Request, name: str) -> int | None:
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return None
    try:
        return int(str(raw))
    except ValueError as error:
        raise field_error(name, "invalid", _("Enter a version number.")) from error


class DiffView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_diff",
        summary="What changed between two versions (default: confirmed → latest)",
        parameters=[
            OpenApiParameter("from", int, required=False),
            OpenApiParameter("to", int, required=False),
        ],
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        computation = known_year(organisation, tax_year)
        if computation is None:
            raise NotFound()
        newest = latest(computation)
        to_number = number_param(request, "to") or (newest.number if newest else None)
        new = version_of(computation, to_number) if to_number else None
        if new is None:
            raise NotFound()
        from_number = number_param(request, "from")
        if from_number is None and computation.confirmed_version_id:
            from_number = _number(computation, computation.confirmed_version_id)
        old = version_of(computation, from_number) if from_number else None
        if from_number and old is None:
            raise NotFound()
        return Response(diff(old, new))


class PreviewView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_preview",
        summary="The provision journal confirming a version would post",
        parameters=[OpenApiParameter("version", int, required=False)],
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        computation = known_year(organisation, tax_year)
        if computation is None:
            raise NotFound()
        number = number_param(request, "version")
        found = version_of(computation, number) if number else latest(computation)
        if found is None:
            raise NotFound()
        return Response(preview_of(computation, found))


def payment_json(row: InstalmentPayment) -> dict[str, Any]:
    return {
        "id": str(row.public_id),
        "paid_on": row.paid_on,
        "amount": money(row.amount),
        "reference": row.reference,
        "source": row.source,
    }


class PaymentsView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_payments",
        summary="Instalments and credits paid toward the tax year",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        from .payments import payment_rows

        organisation = current_org()
        known_year(organisation, tax_year)
        rows = payment_rows(organisation, tax_year)
        return Response(
            {
                "tax_year": tax_year,
                "payments": [payment_json(row) for row in rows],
                "total": money(sum((Decimal(row.amount) for row in rows), Decimal(0))),
            }
        )

    @requires_permission(CORPORATE_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_payment_add",
        summary="Record an instalment or credit paid (manual entry until tax payments, G-09)",
        request=PaymentSerializer,
        responses={201: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, tax_year: int) -> Response:
        from .payments import add_payment

        organisation = current_org()
        known_year(organisation, tax_year)
        incoming = PaymentSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        amount = parse_amount(values["amount"], "amount")
        try:
            row = add_payment(
                organisation,
                tax_year,
                paid_on=values["paid_on"],
                amount=amount if amount is not None else Decimal(0),
                reference=values.get("reference", ""),
                user=request.user,
            )
        except CorptaxError as error:
            raise ValidationError(error.message_dict) from error
        return Response(payment_json(row), status=status.HTTP_201_CREATED)


class PaymentView(APIView):
    queryset = InstalmentPayment._base_manager.none()

    @requires_permission(CORPORATE_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_payment_remove",
        summary="Remove a manually entered instalment",
        responses={204: None, 404: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def delete(self, request: Request, org: Any, tax_year: int, public_id: Any) -> Response:
        from .payments import remove_payment

        organisation = current_org()
        with org_context(organisation):
            exists = InstalmentPayment.objects.filter(
                public_id=public_id, tax_year=tax_year, deleted_at__isnull=True
            ).exists()
        if not exists:
            raise NotFound()
        try:
            remove_payment(organisation, public_id)
        except CorptaxError as error:
            return conflict("tax.corporate.payment_source", error.messages[0])
        return Response(status=status.HTTP_204_NO_CONTENT)


def profile_json(organisation: Organisation) -> dict[str, Any]:
    from .profile import allocations_of, profile_of
    from .provision import account_json, default_accounts

    profile = profile_of(organisation)
    expense, payable = default_accounts(organisation)
    return {
        "saved": profile.pk is not None,
        "ccpc": profile.ccpc,
        "business_limit_share": money(profile.business_limit_share),
        "business_limit_reduction": money(profile.business_limit_reduction),
        "associated_group_note": profile.associated_group_note,
        "first_tax_year_start": profile.first_tax_year_start,
        "expense_account": account_json(profile.expense_account),
        "payable_account": account_json(profile.payable_account),
        "default_expense_account": account_json(expense),
        "default_payable_account": account_json(payable),
        "allocations": [
            {"province": province, "percent": money(percent)}
            for province, percent in allocations_of(organisation)
        ],
    }


class ProfileView(APIView):
    queryset = TaxComputation._base_manager.none()

    @requires_permission(CORPORATE_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_corporate_profile",
        summary="The organisation's corporate tax profile and province allocations",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(profile_json(current_org()))

    @requires_permission(CORPORATE_PREPARE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_corporate_profile_update",
        summary="Save the corporate tax profile (allocations must total 100 %)",
        request=ProfileSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def put(self, request: Request, org: Any) -> Response:
        from numo9.ledger.models import Account

        from .profile import save_profile

        organisation = current_org()
        incoming = ProfileSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = dict(incoming.validated_data)
        allocations = values.pop("allocations", None)
        for name in ("expense_account", "payable_account"):
            if name in values and values[name] is not None:
                with org_context(organisation):
                    found = Account.objects.filter(
                        public_id=values[name], deleted_at__isnull=True
                    ).first()
                if found is None:
                    raise field_error(
                        name, "not_found", _("Choose an account of this organisation.")
                    )
                values[name] = found
        pairs = (
            None
            if allocations is None
            else [(row["province"].upper(), Decimal(row["percent"])) for row in allocations]
        )
        try:
            save_profile(organisation, values, pairs, user=request.user)
        except CorptaxError as error:
            raise ValidationError(error.message_dict) from error
        return Response(profile_json(organisation))


__all__ = [
    "ComputationView",
    "ComputeView",
    "ConfirmView",
    "DiffView",
    "PaymentView",
    "PaymentsView",
    "PreviewView",
    "ProfileView",
    "VersionView",
    "VersionsView",
]
