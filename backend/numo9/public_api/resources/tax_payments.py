"""Tax payments, read only (W-01-T17).

Sources are pluggable, one per kind (``register_tax_payment_source``): this branch ships
``payroll_remittance`` — source-deduction remittance payments recorded in N-07 (CRA / Revenu
Québec, with confirmation numbers) — and G-09 (Tax Payments: GST/HST, QST, instalments, built in
parallel) registers its own kind (``tax_payment``) from its app's ``ready()`` without touching this
module. ``GET /tax-payments?kind=`` lists one kind (default: the first registered); each source
also names the feature key it needs (checked like the UI: 402 without the product).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from django.db.models import QuerySet
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.rbac.drf import requires_permission

from ..pagination import Filters, paginate
from ..views import PublicAPIView
from .base import list_parameters, money, page_of


@dataclass(frozen=True)
class TaxPaymentSource:
    kind: str
    feature: str
    rows: Callable[[], QuerySet[Any]]
    body: Callable[[Any], dict[str, Any]]
    filters: Filters = Filters()


SOURCES: dict[str, TaxPaymentSource] = {}


def register_tax_payment_source(source: TaxPaymentSource) -> None:
    """Integration seam for G-09: ``register_tax_payment_source(TaxPaymentSource("tax_payment",
    "tax.<key>.read", rows, body))`` — ``body`` returns ``TaxPaymentSerializer``'s fields."""
    SOURCES[source.kind] = source


class TaxPaymentSerializer(serializers.Serializer[Any]):
    id = serializers.UUIDField()
    kind = serializers.CharField()
    agency = serializers.CharField(help_text="cra or rq")
    program_account = serializers.CharField(allow_blank=True)
    period_start = serializers.DateField(allow_null=True)
    period_end = serializers.DateField(allow_null=True)
    amount = serializers.CharField()
    paid_on = serializers.DateField()
    method = serializers.CharField()
    confirmation = serializers.CharField(allow_blank=True)
    status = serializers.CharField()
    updated_at = serializers.DateTimeField()


def _remittance_rows() -> QuerySet[Any]:
    from numo9.remittances.models import RemittancePayment

    return RemittancePayment.objects.filter(deleted_at__isnull=True).select_related(
        "remittance", "remittance__registration"
    )


def _remittance_body(payment: Any) -> dict[str, Any]:
    remittance = payment.remittance
    registration = remittance.registration
    return {
        "id": str(payment.public_id),
        "kind": "payroll_remittance",
        "agency": remittance.agency,
        "program_account": registration.display_number if registration else "",
        "period_start": remittance.period_start.isoformat(),
        "period_end": remittance.period_end.isoformat(),
        "amount": money(payment.amount),
        "paid_on": payment.paid_on.isoformat(),
        "method": payment.method,
        "confirmation": payment.confirmation,
        "status": "confirmed",
        "updated_at": payment.updated_at.isoformat(),
    }


register_tax_payment_source(
    TaxPaymentSource("payroll_remittance", "payroll.core.read", _remittance_rows, _remittance_body)
)


class TaxPaymentList(PublicAPIView):
    # No sweep rows (a remittance payment needs a posted journal); every source reads through
    # its model's organisation-scoped manager, and the route is still swept for its answers.
    queryset = None
    required_scope = "tax:read"

    @requires_permission("tax.returns.view")
    @requires_feature("tax.returns.read")
    @extend_schema(
        operation_id="tax_payments_list",
        summary="Tax payments of one kind (source-deduction remittances; G-09 adds its own)",
        parameters=[*list_parameters(updated=True), OpenApiParameter("kind", str)],
        responses={200: page_of(TaxPaymentSerializer, "TaxPayment")},
        tags=["Tax"],
    )
    def get(self, request: Request) -> Response:
        kind = request.query_params.get("kind") or next(iter(SOURCES))
        source = SOURCES.get(kind)
        if source is None:
            raise ValidationError(
                {
                    "kind": [
                        _("Unknown kind. Use one of: %(allowed)s.")
                        % {"allowed": ", ".join(SOURCES)}
                    ]
                }
            )
        require_feature(source.feature)
        return paginate(request, source.rows(), source.body, source.filters, {"kind": kind})
