"""Mobile owner API (Y-02-T03, Y-02-T04), under ``/api/v1/mobile/``.

The organisation is the **active organisation** of the request: the ``X-Numo9-Org`` header (its
public id), resolved by ``TenantContextMiddleware`` like every API call whose URL names no
organisation. No header, an unknown organisation or one the person may not open → 404 (the same
answer for all three, A-01-T06).

- ``GET mobile/home`` — the home cards (``home.home``); ``?sections=bank_accounts,tax_due`` asks
  for some cards only (a card's retry);
- ``GET mobile/needs-you`` — the Needs-you list of the signed-in person (``needs_you``);
- ``GET mobile/loans`` — the loan cards (Y-02-T38, ``loans.loan_cards``): ``finance.loans.view``
  and the Finance product (``finance.loans.read`` — a 402 naming Finance without it).

- ``GET mobile/approvals`` — the Approvals tab: bills and expense claims awaiting approval, each
  with whether this person may approve it and why not (``approvals``, Y-02-T24/T27);
  ``?sections=bills`` asks for one list;
- ``GET mobile/approvals/bills/<id>`` — one bill's approval row and history (Y-02-T25), for
  people who may view bills (``purchases.bills.view``; another organisation's bill → 404).

Both need ``organisation.profile.view`` (every member) and are part of every package: each card
and each Needs-you source gates itself (``gated`` in place, never a 402 for the whole answer).
"""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org
from numo9.tenancy.middleware import ORG_HEADER

from . import schema
from .approvals import NAMES as APPROVAL_SECTIONS
from .approvals import approvals, bill_approval
from .home import NAMES, home
from .loans import loan_cards
from .needs_you import needs_you

VIEW = "organisation.profile.view"

ORG_PARAMETER = OpenApiParameter(
    ORG_HEADER,
    str,
    location=OpenApiParameter.HEADER,
    required=True,
    description="Public id (UUID) of the active organisation.",
)


def _org() -> Any:
    organisation = current_org()
    if organisation is None:  # RequiresPermission answered 404 already
        raise NotFound()
    return organisation


def _today(organisation: Any) -> Any:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


class MobileHomeView(APIView):
    required_feature = CORE  # every card gates itself

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="mobile_home",
        summary="Mobile home: every card's figures, or its gate",
        parameters=[
            ORG_PARAMETER,
            OpenApiParameter(
                "sections",
                str,
                description=f"Comma-separated cards to return (default all): {', '.join(NAMES)}.",
            ),
        ],
        responses={200: schema.MobileHome},
    )
    def get(self, request: Request) -> Response:
        organisation = _org()
        raw = str(request.query_params.get("sections") or "")
        names = [n for n in raw.split(",") if n in NAMES] if raw else None
        return Response(home(request.user, organisation, _today(organisation), names))


class MobileNeedsYouView(APIView):
    required_feature = CORE  # every source gates itself

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="mobile_needs_you",
        summary="What the signed-in person may act on now, most urgent first",
        parameters=[ORG_PARAMETER],
        responses={200: schema.NeedsYou},
    )
    def get(self, request: Request) -> Response:
        organisation = _org()
        return Response(needs_you(request.user, organisation, _today(organisation)))


class MobileLoansView(APIView):
    @requires_permission("finance.loans.view")
    @requires_feature("finance.loans.read")
    @extend_schema(
        operation_id="mobile_loans",
        summary="Loan cards: GL balance, rate, next payment, interest this financial year",
        parameters=[ORG_PARAMETER],
        responses={200: schema.MobileLoans},
    )
    def get(self, request: Request) -> Response:
        organisation = _org()
        return Response(loan_cards(organisation, _today(organisation)))


class MobileApprovalsView(APIView):
    required_feature = CORE  # every list gates itself

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="mobile_approvals",
        summary="Bills and expense claims awaiting approval, and whether I may approve each",
        parameters=[
            ORG_PARAMETER,
            OpenApiParameter(
                "sections",
                str,
                description=f"Comma-separated lists (default all): {', '.join(APPROVAL_SECTIONS)}.",
            ),
        ],
        responses={200: schema.Approvals},
    )
    def get(self, request: Request) -> Response:
        organisation = _org()
        raw = str(request.query_params.get("sections") or "")
        names = [n for n in raw.split(",") if n in APPROVAL_SECTIONS] if raw else None
        return Response(approvals(request.user, organisation, _today(organisation), names))


class MobileBillApprovalView(APIView):
    required_feature = "accounting.bills.read"

    @requires_permission("purchases.bills.view")
    @extend_schema(
        operation_id="mobile_bill_approval",
        summary="One bill's approval state for me, and its history",
        parameters=[ORG_PARAMETER],
        responses={200: schema.BillApproval},
    )
    def get(self, request: Request, public_id: Any) -> Response:
        from numo9.purchases.models import Bill

        organisation = _org()
        bill = (
            Bill.objects.select_related(
                "contact", "created_by", "submitted_by", "purchase_order", "organisation"
            )
            .filter(public_id=public_id, deleted_at__isnull=True)
            .first()
        )
        if bill is None:
            raise NotFound()
        return Response(bill_approval(request.user, organisation, bill, _today(organisation)))
