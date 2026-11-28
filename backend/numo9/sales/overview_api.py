"""Sales overview API (D-09-T05), ``GET /api/v1/o/<org>/sales/overview``.

The figures of ``overview`` (D-09-T02): ``tiles`` (Draft, Awaiting approval, Awaiting payment,
Overdue — count, amount and the list URL ``…/sales/invoices?tab=<key>``: the list tabs' own
numbers), ``aging`` (money coming in by age, the K-03 engine), ``top_customers`` (owed the most)
and ``quotes`` (count and total per status). ``section=tiles|aging|customers|quotes`` answers one
card only — each card of the screen loads (and fails, and retries) on its own (D-09-T10). The
quotes card needs the quotes feature and ``sales.quotes.view`` (402 / 403 for that card only).

Feature ``accounting.sales_invoices.read``, permission ``sales.invoices.view``.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import require_feature, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from . import overview
from .invoices_api import READ, _money
from .lists import SalesListQuery
from .models import Invoice
from .permissions import INVOICES_VIEW, QUOTES_VIEW

SECTIONS = ("tiles", "aging", "customers", "quotes")
QUOTES_READ = "accounting.sales_quotes.read"


class SalesOverviewView(APIView):
    queryset = Invoice._base_manager.none()

    @requires_permission(INVOICES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="sales_overview",
        parameters=[OpenApiParameter("section", str, enum=list(SECTIONS))],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        organisation = current_org()
        section = request.query_params.get("section") or ""
        if section and section not in SECTIONS:
            return Response(
                {
                    "code": "sales.overview.bad_section",
                    "detail": _("Ask for the tiles, aging, customers or quotes section."),
                },
                status=status.HTTP_400_BAD_REQUEST,
            )
        query = SalesListQuery(organisation)
        list_url = f"/o/{organisation.public_id}/sales/invoices" if organisation else ""
        body: dict[str, Any] = {"as_of": query.today.isoformat()}
        if section in ("", "tiles"):
            body["tiles"] = [
                {**tile, "amount": _money(tile["amount"]), "href": f"{list_url}?tab={tile['key']}"}
                for tile in overview.tiles(query)
            ]
        aged = overview.invoice_aging(query) if section in ("", "aging", "customers") else None
        if section in ("", "aging"):
            body["aging"] = [
                {**bucket, "amount": _money(bucket["amount"])}
                for bucket in overview.aging(query, aged)
            ]
        if section in ("", "customers"):
            body["top_customers"] = [
                {**row, "owed": _money(row["owed"]), "overdue": _money(row["overdue"])}
                for row in overview.top_owing(query, aged)
            ]
        if section in ("", "quotes"):
            body["quotes"] = self._quotes(request, query, section == "quotes")
        return Response(body)

    def _quotes(self, request: Request, query: SalesListQuery, only: bool) -> Any:
        """The quotes card — ``None`` in the whole overview when quotes aren't available to this
        person; asked for alone, the 402 / 403 that says why."""
        from numo9.catalogue.entitlements import get_resolver
        from numo9.rbac.resolver import has_perm

        allowed = has_perm(request.user, query.organisation, QUOTES_VIEW.key)
        included = get_resolver().allows(query.organisation, QUOTES_READ)
        if only:
            require_feature(QUOTES_READ)
            if not allowed:
                from numo9.i18n import errors
                from numo9.i18n.errors import api_error

                raise api_error(errors.PERMISSION_DENIED, action=_("see quotes"))
        elif not (allowed and included):
            return None
        return [
            {**row, "amount": _money(row["amount"])} for row in overview.quotes_by_status(query)
        ]
