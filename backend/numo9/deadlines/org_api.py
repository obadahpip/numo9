"""The organisation's own deadlines (O-04-T16): ``GET /api/v1/o/<org>/deadlines?from=…&to=…`` —
every live deadline of the organisation due in the range (default a week back to 60 days ahead,
at most 400 days), as the practice API presents them (status now, risk, actions), oldest first.
Organisation-scoped (tenant sweep). It feeds the K-05 mini-calendar widget when the person moves
to another month, and the O-05 portal home later — the widget's rows **are** this list's rows
(``widget.deadline_calendar``).
"""

from __future__ import annotations

import datetime as dt
from typing import Any, cast

from django.utils import timezone
from django.utils.translation import gettext as _
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.practice.api_common import Refused
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org
from numo9.tenancy.models import Organisation

from .api import DEFAULT_AHEAD, DEFAULT_BACK, MAX_DAYS, DeadlineSerializer, present
from .models import Deadline

VIEW = "tax.returns.view"  # as the K-05 "deadlines" widget
FEATURE = "tax.returns.read"


def org_range(params: Any, today: dt.date) -> tuple[dt.date, dt.date]:
    def parse(name: str, default: dt.date) -> dt.date:
        value = params.get(name)
        if not value:
            return default
        try:
            return dt.date.fromisoformat(value)
        except ValueError:
            raise Refused(_("Use a date like 2027-03-31."), "deadlines.date", name) from None

    start = parse("from", today - dt.timedelta(days=DEFAULT_BACK))
    end = parse("to", today + dt.timedelta(days=DEFAULT_AHEAD))
    if end < start or (end - start).days > MAX_DAYS:
        raise Refused(
            _("Ask for at most %(days)s days at a time.") % {"days": MAX_DAYS},
            "deadlines.range",
            "to",
        )
    return start, end


def org_rows(organisation: Organisation, start: dt.date, end: dt.date) -> list[dict[str, Any]]:
    """The organisation's deadlines due in ``start`` … ``end`` (inside its ``org_context``)."""
    now = timezone.now()
    rows = (
        Deadline.objects.filter(deleted_at__isnull=True, due_date__gte=start, due_date__lte=end)
        .select_related("organisation")
        .order_by("due_date", "type", "id")
    )
    return [present(row, now) for row in rows]


class OrgDeadlineListSerializer(serializers.Serializer[Any]):
    range = serializers.DictField()
    count = serializers.IntegerField()
    deadlines = DeadlineSerializer(many=True)


class OrgDeadlineListView(APIView):
    required_feature = FEATURE

    @requires_permission(VIEW)
    @extend_schema(
        operation_id="org_deadlines_list",
        summary="The organisation's deadlines in a date range",
        parameters=[OpenApiParameter("from", str), OpenApiParameter("to", str)],
        responses=OrgDeadlineListSerializer,
    )
    def get(self, request: Request, org: Any) -> Response:
        from numo9.contacts.models import organisation_today

        organisation = cast(Organisation, current_org())
        start, end = org_range(request.query_params, organisation_today(organisation))
        rows = org_rows(organisation, start, end)
        return Response(
            {
                "range": {"from": start.isoformat(), "to": end.isoformat()},
                "count": len(rows),
                "deadlines": rows,
            }
        )
