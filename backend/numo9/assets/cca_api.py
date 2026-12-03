"""CCA claim API (I-03-T19), under ``/api/v1/o/<org>/tax/cca/<tax_year>``.

The tax year is the calendar year it ends in (``numo9.assets.tax_year``: ``/tax/cca/2026`` is the
year ending on the 2026 year end).

- ``GET tax/cca/<tax_year>`` — the CCA schedule (Schedule 8 equivalent): the tax year (dates,
  days, short-year fraction), the claim set (status, version, loss toggle, journals, who and when,
  G-08 feed version), one row per class (opening UCC and where it came from, additions,
  dispositions, half-year / AII adjustment, UCC before CCA, rate, maximum CCA, claim, closing UCC,
  recapture, terminal loss), totals, the **impact** on net income for tax (I-03-T12), the
  **optimal** claims (I-03-T13) and the year's loss carry-forward (I-03-T15). An open (not posted)
  year first rolls its opening UCC forward from the previous year (I-03-T06, idempotent);
- ``PATCH tax/cca/<tax_year>`` ``{version, claims: {class_no: amount}, claim_max_even_if_loss}``
  — save the claims made from ``version`` (I-03-T18): 200 with the schedule; 409 ``{code, detail}``
  when someone saved since (``tax.cca.conflict``) or the claim is posted; 400 ``{claims:
  {class_no: [message]}}`` for claims outside 0 … max;
- ``POST tax/cca/<tax_year>/post`` — post the claim to the tax book (I-03-T14): 201 with the
  schedule; 409 for a lock ("Sales tax locked to …"), already posted, nothing to post;
- ``POST tax/cca/<tax_year>/reopen`` ``{reason}`` — reverse the posting (I-03-T17): 200; 400 for a
  missing reason; 409 not posted / locked.

A tax year Numo9 knows nothing about — no claim set, no pools and nothing to roll forward from
the year before — is **404** for every verb. Features ``tax.cca.read`` / ``.write`` (402 naming
Tax without them); permissions ``tax.cca.view`` to read and ``tax.cca.claim`` to save, post and
reopen.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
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

from .cca_claims import claim_set_of, impact, optimal_claims, schedule_pools
from .cca_models import CCAClaimSet, CCAPool, ClaimStatus, LossCarryForward
from .cca_posting import (
    CONFLICT_CODES,
    CCARefused,
    ClaimsInvalid,
    journal_label,
    post_claims,
    reopen_claims,
    save_claims,
)
from .permissions import CCA_CLAIM, CCA_VIEW

READ = "tax.cca.read"
WRITE = "tax.cca.write"

#: Input refusals and the field they belong to.
FIELDS = {"tax.cca.reason_required": "reason"}


def money(value: Any) -> str | None:
    return None if value is None else f"{Decimal(value):.2f}"


def current_org() -> Organisation:
    organisation = _current_org()
    if organisation is None:
        raise NotFound()
    return organisation


def refused(error: CCARefused) -> Response:
    code = str(error.code or "tax.cca.refused")
    if code in CONFLICT_CODES or code not in FIELDS:
        return Response(
            {"code": code, "detail": error.messages[0]}, status=status.HTTP_409_CONFLICT
        )
    raise ValidationError({FIELDS[code]: [serializers.ErrorDetail(error.messages[0], code=code)]})


def known_year(organisation: Organisation, tax_year: int) -> None:
    """404 for a tax year with no claim set, no pools, nothing to roll forward and no addition or
    disposal in the register (I-03-T05)."""
    from .cca_compute import has_register_flows

    with org_context(organisation):
        found = (
            CCAClaimSet.objects.filter(tax_year=tax_year).exists()
            or CCAPool.objects.filter(tax_year__in=(tax_year, tax_year - 1)).exists()
        )
    if not found and not has_register_flows(organisation, tax_year):
        raise NotFound(
            _("There is no CCA schedule for the tax year %(year)s.") % {"year": tax_year}
        )


def person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"name": user.name or user.email}


def journal_json(entry: Any) -> dict[str, Any] | None:
    if entry is None:
        return None
    return {"id": str(entry.public_id), "number": journal_label(entry), "date": entry.date}


def class_info(class_no: str, day: Any) -> dict[str, Any]:
    from .models import class_on

    found = class_on(class_no, day)
    if found is None:
        return {"description": "", "rate": None, "method": None, "half_year_rule": None}
    return {
        "description": found.description,
        "rate": None if found.rate is None else f"{Decimal(found.rate):.2f}",
        "method": found.method,
        "half_year_rule": found.half_year_rule,
    }


AMOUNTS = (
    "opening_ucc",
    "additions",
    "dispositions",
    "adjustments",
    "max_cca",
    "claim",
    "closing_ucc",
    "recapture",
    "terminal_loss",
)


def row_json(pool: CCAPool, day: Any) -> dict[str, Any]:
    return {
        "class_no": pool.class_no,
        **class_info(pool.class_no, day),
        "opening_source": pool.opening_source,
        **{name: money(getattr(pool, name)) for name in AMOUNTS},
        "ucc_before_cca": money(pool.ucc_before_cca),
        "unclaimed": money(pool.unclaimed),
    }


def schedule_json(organisation: Organisation, tax_year: int) -> dict[str, Any]:
    """The CCA schedule of the year (module docstring); the export (I-03-T22) reads the same."""
    from .tax_year import tax_year_for

    claims = claim_set_of(organisation, tax_year)
    pools = schedule_pools(organisation, tax_year)
    effect = impact(organisation, tax_year)
    start, end = effect.year_start, effect.year_end
    with org_context(organisation):
        from numo9.orgsettings.service import get_settings

        settings = get_settings(organisation)
        year = tax_year_for(int(settings.fye_month), int(settings.fye_day), tax_year)
        carried = LossCarryForward.objects.filter(tax_year=tax_year).first()
        if claims is not None:
            claims = (
                CCAClaimSet.objects.select_related(
                    "journal", "reversal_journal", "posted_by", "reopened_by", "changed_by"
                )
                .filter(pk=claims.pk)
                .first()
            )
    days = (end - start).days + 1
    short = start > year.regular_start
    return {
        "tax_year": tax_year,
        "year": {
            "start": start,
            "end": end,
            "days": days,
            "is_short": short,
            "fraction": f"{min(days, 365)}/365" if short else "1",
        },
        "status": claims.status if claims else ClaimStatus.DRAFT,
        "status_label": str(ClaimStatus(claims.status if claims else ClaimStatus.DRAFT).label),
        "editable": claims.editable if claims else True,
        "version": claims.version if claims else 1,  # a new set starts at version 1
        "claim_max_even_if_loss": claims.claim_max_even_if_loss if claims else False,
        "journal": journal_json(claims.journal) if claims else None,
        "reversal_journal": journal_json(claims.reversal_journal) if claims else None,
        "posted_at": claims.posted_at if claims else None,
        "posted_by": person(claims.posted_by) if claims else None,
        "reopened_at": claims.reopened_at if claims else None,
        "reopened_by": person(claims.reopened_by) if claims else None,
        "reopen_reason": claims.reopen_reason if claims else "",
        "changed_at": claims.changed_at if claims else None,
        "changed_by": person(claims.changed_by) if claims else None,
        "feed_version": claims.feed_version if claims else 0,
        "rows": [row_json(pool, end) for pool in pools],
        "totals": {
            name: money(sum((Decimal(getattr(pool, name)) for pool in pools), Decimal("0")))
            for name in (*AMOUNTS, "ucc_before_cca", "unclaimed")
        },
        "impact": {
            "net_income": money(effect.net_income),
            "book_amortization": money(effect.book_amortization),
            "ni_before_cca": money(effect.ni_before_cca),
            "max_cca": money(effect.max_cca),
            "claim": money(effect.claim),
            "ni_after_cca": money(effect.ni_after_cca),
            "loss_before": money(effect.loss_before),
            "loss_after": money(effect.loss_after),
            "loss_created": money(effect.loss_created),
            "loss_increased": money(effect.loss_increased),
            "carry_forward": money(effect.carry_forward),
            "unclaimed": money(effect.unclaimed),
            "ucc_carried_forward": money(effect.ucc_carried_forward),
            "loss_effect": effect.loss_effect,
        },
        "optimal": {
            class_no: money(amount)
            for class_no, amount in optimal_claims(effect.ni_before_cca, pools).items()
        },
        "carry_forward": (
            {
                "amount_created": money(carried.amount_created),
                "applied": money(carried.applied),
                "remaining": money(carried.remaining),
            }
            if carried is not None
            else None
        ),
    }


class ClaimsSerializer(serializers.Serializer[Any]):
    version = serializers.IntegerField(min_value=0)
    claims = serializers.DictField(child=serializers.CharField(allow_blank=False), required=False)
    claim_max_even_if_loss = serializers.BooleanField(required=False)


class ReopenSerializer(serializers.Serializer[Any]):
    reason = serializers.CharField(max_length=500, allow_blank=True)


def amounts(raw: dict[str, str]) -> dict[str, Decimal]:
    """Forgiving amounts (``1,800.00``, ``1800``) per class; a bad one is a 400 on its class."""
    found: dict[str, Decimal] = {}
    problems: dict[str, list[str]] = {}
    for class_no, text in raw.items():
        try:
            found[str(class_no)] = Decimal(str(text).replace(",", "").replace(" ", "").strip())
        except InvalidOperation:
            problems[str(class_no)] = [_("Enter an amount, e.g. 1800.00.")]
    if problems:
        raise ValidationError({"claims": problems})
    return found


class ScheduleView(APIView):
    queryset = CCAClaimSet._base_manager.none()

    @requires_permission(CCA_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="tax_cca_schedule",
        summary="The CCA schedule of a tax year with its impact on net income for tax",
        responses={200: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        return Response(schedule_json(organisation, tax_year))

    @requires_permission(CCA_CLAIM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_cca_claims_update",
        summary="Save the claims (and the loss toggle) made from a version of the claim set",
        request=ClaimsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        incoming = ClaimsSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        values = incoming.validated_data
        try:
            save_claims(
                organisation,
                tax_year,
                amounts(values.get("claims") or {}),
                version=values["version"],
                claim_max_even_if_loss=values.get("claim_max_even_if_loss"),
                user=request.user,
            )
        except ClaimsInvalid as error:
            raise ValidationError(
                {
                    "claims": {
                        class_no: [
                            serializers.ErrorDetail(e.messages[0], code=str(e.code)) for e in errs
                        ]
                        for class_no, errs in error.error_dict.items()
                    }
                }
            ) from error
        except CCARefused as error:
            return refused(error)
        return Response(schedule_json(organisation, tax_year))


class PostView(APIView):
    queryset = CCAClaimSet._base_manager.none()

    @requires_permission(CCA_CLAIM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_cca_post",
        summary="Post the CCA claim to the tax book (one tax-adjustment journal)",
        request=None,
        responses={201: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        try:
            post_claims(organisation, tax_year, user=request.user)
        except CCARefused as error:
            return refused(error)
        return Response(schedule_json(organisation, tax_year), status=status.HTTP_201_CREATED)


class ReopenView(APIView):
    queryset = CCAClaimSet._base_manager.none()

    @requires_permission(CCA_CLAIM.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="tax_cca_reopen",
        summary="Reopen the posted CCA claim (reverses its journal); reason required",
        request=ReopenSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any, tax_year: int) -> Response:
        organisation = current_org()
        known_year(organisation, tax_year)
        incoming = ReopenSerializer(data=request.data)
        incoming.is_valid(raise_exception=True)
        try:
            reopen_claims(
                organisation, tax_year, reason=incoming.validated_data["reason"], user=request.user
            )
        except CCARefused as error:
            return refused(error)
        return Response(schedule_json(organisation, tax_year))
