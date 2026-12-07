"""``GET /api/v1/practice/payroll/overview?practice=…`` (N-10-T05): the practice "Payroll" view.

Every organisation the signed-in practice member runs payroll for in that practice
(``practice_overview.payroll_overview``: assigned directly or through a group — practice admins
every client — with ``payroll.runs.view`` there and Payroll in the package; never another
organisation), most urgent first, each with its state (``overdue`` / ``due`` / ``upcoming`` /
``no_schedule``), the next pay of its most urgent schedule (schedule, period, pay date, days to
go, the regular run with its number and status), every schedule's next pay, the remittance due
and the open off-cycle runs.

Parameters: ``scope`` — ``mine`` (the organisations assigned to the user) or ``all``
(practice-wide roles only, their default; everyone else always gets ``mine``, as the practice
home); ``filter`` — ``all`` (default), ``attention`` (payroll or a remittance due: the V-04 tile's
drill-down), ``due`` (payroll due or overdue), ``overdue``, ``awaiting`` (a run awaiting
approval), ``remittances`` (a remittance due), ``no_schedule``; ``q`` — the organisation name
contains (case-insensitive). ``counts`` are for the whole list (the chips), whatever the filter.

Practice members with ``practice.directory.view`` only (a non-member or an unknown practice
404, as the directory); not organisation-scoped — exempt from the router sweep like every
``/api/v1/practice/`` route, its isolation proven by
``tests/test_payroll_practice_overview_api.py``.
"""

from __future__ import annotations

import datetime as dt
from typing import Any, cast

from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.accounts.models import User
from numo9.catalogue.drf import CORE
from numo9.i18n import errors
from numo9.rbac.drf import AUTHENTICATED, requires_permission

from .practice_overview import DUE_DAYS, OrgPayroll, ScheduleDue, payroll_overview

FILTERS: tuple[str, ...] = (
    "all",
    "attention",
    "due",
    "overdue",
    "awaiting",
    "remittances",
    "no_schedule",
)


def _matches(row: OrgPayroll, name: str) -> bool:
    return {
        "all": True,
        "attention": row.due,
        "due": row.payroll_due,
        "overdue": row.state == "overdue",
        "awaiting": row.awaiting_approval,
        "remittances": row.remittance_due,
        "no_schedule": row.state == "no_schedule",
    }[name]


def counts(rows: list[OrgPayroll]) -> dict[str, int]:
    return {name: sum(1 for row in rows if _matches(row, name)) for name in FILTERS}


def _schedule(item: ScheduleDue, today: dt.date) -> dict[str, Any]:
    return {
        "schedule": {
            "id": item.schedule_id,
            "name": item.schedule_name,
            "frequency": item.frequency,
        },
        "period_start": item.period_start.isoformat(),
        "period_end": item.period_end.isoformat(),
        "pay_date": item.pay_date.isoformat(),
        "days": (item.pay_date - today).days,
        "state": item.state,
        "run": item.run,
    }


def row_data(row: OrgPayroll, today: dt.date) -> dict[str, Any]:
    nxt = row.next
    remittance = None
    if row.remittance is not None:
        r = row.remittance
        remittance = {
            "id": r["id"],
            "agency": r["agency"],
            "period_start": r["period_start"].isoformat(),
            "period_end": r["period_end"].isoformat(),
            "due_date": r["due_date"].isoformat(),
            "days": (r["due_date"] - today).days,
            "amount": f"{r['amount']:.2f}",
            "overdue": r["overdue"],
        }
    return {
        "organisation": {"id": str(row.organisation.public_id), "name": row.organisation.name},
        "state": row.state,
        "payroll_due": row.payroll_due,
        "awaiting_approval": row.awaiting_approval,
        "remittance_due": row.remittance_due,
        "next": _schedule(nxt, today) if nxt is not None else None,
        "schedules": [_schedule(item, today) for item in row.schedules],
        "remittance": remittance,
        "open_off_cycle": row.open_off_cycle,
    }


class PracticePayrollOverviewView(APIView):
    required_feature = CORE  # the Practice product is free; each organisation's Payroll is checked

    @requires_permission(AUTHENTICATED)  # membership and practice.directory.view checked here
    @extend_schema(
        operation_id="practice_payroll_overview",
        summary="Payroll due across the organisations you run payroll for in this practice",
        parameters=[
            OpenApiParameter("practice", OpenApiTypes.UUID, description="The practice"),
            OpenApiParameter("scope", OpenApiTypes.STR, enum=["mine", "all"]),
            OpenApiParameter("filter", OpenApiTypes.STR, enum=list(FILTERS)),
            OpenApiParameter("q", OpenApiTypes.STR, description="Organisation name contains"),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request) -> Response:
        from numo9.tenancy.access import PRACTICE_WIDE_ROLES
        from numo9.tenancy.models import PracticeMember
        from numo9.workspace.api import _require_directory, bad_parameter, resolve_practice

        practice = resolve_practice(request)
        _require_directory(request, practice)
        role = (
            PracticeMember.objects.filter(practice=practice, user=cast(User, request.user))
            .values_list("role", flat=True)
            .first()
        )
        wide = role in PRACTICE_WIDE_ROLES
        scope = request.query_params.get("scope") or ("all" if wide else "mine")
        if scope not in ("mine", "all"):
            raise bad_parameter(
                errors.WORKSPACE_BAD_FILTER, "scope", name="scope", value=scope[:100]
            )
        if not wide:
            scope = "mine"
        name = request.query_params.get("filter") or "all"
        if name not in FILTERS:
            raise bad_parameter(
                errors.WORKSPACE_BAD_FILTER, "filter", name="filter", value=name[:100]
            )
        query = (request.query_params.get("q") or "").strip().lower()[:200]
        today = timezone.localdate()
        rows = payroll_overview(request.user, practice, today, mine=scope == "mine")
        listed = [
            row
            for row in rows
            if _matches(row, name) and (not query or query in row.organisation.name.lower())
        ]
        return Response(
            {
                "practice": {"id": str(practice.public_id), "name": practice.name},
                "today": today.isoformat(),
                "scope": scope,
                "scopes": ["mine", "all"] if wide else ["mine"],
                "due_days": DUE_DAYS,
                "filter": name,
                "counts": counts(rows),
                "results": [row_data(row, today) for row in listed],
            }
        )
