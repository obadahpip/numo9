"""Exchange revaluation API (R-02-T07), under ``/api/v1/o/<org>/``.

- ``GET fx-revaluations`` — the posted revaluations, newest first (date, total, journal,
  status: ``posted`` until reversed, then ``reversed`` with the reversal date);
- ``GET fx-revaluations/preview?date=YYYY-MM-DD`` — the rows a revaluation at that date posts
  (``numo9.currencies.revaluation.preview``: account, contact, currency, foreign balance, CAD
  carried, rate, CAD revalued, adjustment), the total and the automatic reversal date; ``posted``
  names a revaluation already posted for the date;
- ``POST fx-revaluations`` ``{date}`` — post it (201 with the same rows: what the preview showed
  is what posted). 409 ``currencies.revaluation.exists``; 400 ``currencies.revaluation.nothing``,
  ``currencies.rate.missing``; 409 ``lock.violation`` for a locked date;
- ``GET fx-revaluations/<id>``.

Reads need ``accounting.currencies.view`` and ``accounting.multi_currency.read``; posting needs
``accounting.journals.post`` (it posts a journal) and ``accounting.multi_currency.write``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.ledger.models import JournalStatus, LedgerError
from numo9.ledger.permissions import JOURNALS_POST
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .api import READ, WRITE, _day
from .models import FxRevaluation
from .permissions import CURRENCIES_VIEW
from .revaluation import next_period, post_revaluation, posted_on, preview


def _journal(entry: Any) -> dict[str, Any]:
    from numo9.ledger.sequence import format_journal_number

    organisation = entry.organisation
    return {
        "id": str(entry.public_id),
        "number": format_journal_number(organisation, entry.number) if entry.number else None,
        "url": f"/o/{organisation.public_id}/accounting/journals/{entry.public_id}",
    }


def revaluation_row(revaluation: FxRevaluation) -> dict[str, Any]:
    entry = revaluation.journal_entry
    reversal = getattr(entry, "reversed_by", None) if entry.status == "reversed" else None
    return {
        "id": str(revaluation.public_id),
        "date": revaluation.date.isoformat(),
        "reverse_on": revaluation.reverse_on.isoformat(),
        "total": f"{revaluation.total:.2f}",
        "status": "reversed" if entry.status == JournalStatus.REVERSED else "posted",
        "reversed_on": reversal.date.isoformat() if reversal is not None else None,
        "journal": _journal(entry),
        "rows": revaluation.rows,
    }


def _error(error: LedgerError) -> Response:
    code = getattr(error, "code", "") or "invalid"
    http = (
        status.HTTP_409_CONFLICT
        if code in ("currencies.revaluation.exists", "lock.violation")
        else status.HTTP_400_BAD_REQUEST
    )
    return Response({"code": code, "detail": " ".join(error.messages)}, status=http)


class PostSerializer(serializers.Serializer[Any]):
    date = serializers.DateField()


class RevaluationListView(APIView):
    queryset = FxRevaluation._base_manager.none()

    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="fx_revaluations_list", responses={200: dict})
    def get(self, request: Request, org: Any) -> Response:
        rows = FxRevaluation.objects.select_related(
            "journal_entry", "journal_entry__organisation"
        ).order_by("-date", "-pk")[:200]
        return Response({"results": [revaluation_row(r) for r in rows]})

    @requires_permission(JOURNALS_POST.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="fx_revaluations_post", request=PostSerializer, responses={201: dict}
    )
    def post(self, request: Request, org: Any) -> Response:
        data = PostSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            made = post_revaluation(current_org(), data.validated_data["date"], request.user)
        except LedgerError as error:
            return _error(error)
        return Response(revaluation_row(made), status=status.HTTP_201_CREATED)


class RevaluationPreviewView(APIView):
    queryset = FxRevaluation._base_manager.none()

    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="fx_revaluations_preview",
        parameters=[OpenApiParameter("date", dt.date, required=True)],
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        day = _day(request.query_params.get("date"), "date")
        organisation = current_org()
        try:
            rows = preview(organisation, day)
        except LedgerError as error:
            return _error(error)
        already = posted_on(organisation, day)
        return Response(
            {
                "date": day.isoformat(),
                "reverse_on": next_period(day).isoformat(),
                "rows": [row.as_dict() for row in rows],
                "total": f"{sum((row.adjustment for row in rows), start=0):.2f}",
                "posted": None if already is None else str(already.public_id),
            }
        )


class RevaluationDetailView(APIView):
    queryset = FxRevaluation._base_manager.none()

    @requires_permission(CURRENCIES_VIEW.key)
    @requires_feature(READ)
    @extend_schema(operation_id="fx_revaluations_read", responses={200: dict})
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        found = (
            FxRevaluation.objects.select_related("journal_entry", "journal_entry__organisation")
            .filter(public_id=public_id)
            .first()
        )
        if found is None:
            raise NotFound()
        return Response(revaluation_row(found))
