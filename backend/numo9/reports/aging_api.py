"""Aging API (K-03), under ``/api/v1/o/<org>/reports/aging/``.

- ``GET`` / ``PUT reports/aging/settings`` — the organisation's aging buckets and basis (K-03-T06):
  ``{"buckets": [30, 60, 90], "basis": "due_date", "columns": [{"key", "label"}]}``; ``PUT`` with
  ``buckets`` (whole days, increasing — a list or ``"30,60,90"``) and / or ``basis``
  (``due_date`` / ``invoice_date``). The aged receivables and payables reports use them when a run
  names none. Reading needs ``reports.reports.view``; changing ``organisation.settings.manage``;
  both are gated by ``accounting.reports.read`` (402 outside the package). A bad value is a 400
  with ``reports.aging.edges`` / ``reports.aging.basis``; the change is audited.
- ``POST reports/aging/statements`` — bulk "send statements" from the aged receivables report
  (K-03-T07): ``{"contacts": [public ids], "as_of": "2026-06-30"}`` keeps a statement run
  (D-07-T08, outstanding statements as at ``as_of`` — today by default — for exactly those
  customers) and **queues** it as the ``numo9.contacts.statement_run`` job; 202 with ``{"run",
  "job", "contacts", "status": "queued"}``. Each contact's preference and recipients still apply
  when the job sends (the run's results say who was skipped and why). Needs
  ``contacts.contacts.manage`` and ``accounting.contacts.write``; no contact chosen or an unknown
  one is a 400 (``contacts.run.contacts``).
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import requires_feature
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import current_org

from .aging import BASES, buckets_from, org_aging, parse_edges
from .engine import ReportError
from .permissions import REPORTS_VIEW

FEATURE = "accounting.reports.read"
SETTINGS_MANAGE = "organisation.settings.manage"


def settings_body(organisation: Any) -> dict[str, Any]:
    edges, basis = org_aging(organisation)
    return {
        "buckets": list(edges),
        "basis": basis,
        "columns": [{"key": b.key, "label": b.label} for b in buckets_from(edges)],
    }


def _refused(error: ReportError) -> Response:
    return Response({"code": error.code, "detail": str(error)}, status=status.HTTP_400_BAD_REQUEST)


class AgingSettingsView(APIView):
    @requires_permission(REPORTS_VIEW.key)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="reports_aging_settings",
        summary="The organisation's aging buckets and basis",
        responses={200: dict},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(settings_body(current_org()))

    @requires_permission(SETTINGS_MANAGE)
    @requires_feature(FEATURE)
    @extend_schema(
        operation_id="reports_aging_settings_update",
        summary="Change the organisation's aging buckets and basis",
        request=dict,
        responses={200: dict},
    )
    def put(self, request: Request, org: Any) -> Response:
        from .models import AgingSettings

        organisation = current_org()
        data = request.data if isinstance(request.data, dict) else {}
        edges, basis = org_aging(organisation)
        try:
            if "buckets" in data:
                raw = data["buckets"]
                if isinstance(raw, list):
                    if not all(isinstance(v, int) and not isinstance(v, bool) for v in raw):
                        raise ReportError(
                            _("Aging buckets are whole days, increasing, e.g. 30, 60, 90."),
                            code="reports.aging.edges",
                        )
                    edges = tuple(raw)
                    buckets_from(edges)
                else:
                    edges = parse_edges(str(raw or ""))
            if "basis" in data:
                basis = str(data["basis"])
                if basis not in BASES:
                    raise ReportError(
                        _("Age by due date or invoice date."), code="reports.aging.basis"
                    )
        except ReportError as error:
            return _refused(error)
        found = AgingSettings.objects.filter(organisation=organisation).first()
        if found is None:
            found = AgingSettings(organisation=organisation)
        found.buckets = list(edges)
        found.basis = basis
        found.save()
        return Response(settings_body(organisation))


class SendStatementsView(APIView):
    @requires_permission("contacts.contacts.manage")
    @requires_feature("accounting.contacts.write")
    @extend_schema(
        operation_id="reports_aging_send_statements",
        summary="Queue outstanding statements for the customers chosen on the aging report",
        request=dict,
        responses={202: dict},
    )
    def post(self, request: Request, org: Any) -> Response:
        import datetime as dt

        from django.db import transaction
        from django.utils import timezone

        from numo9.contacts.models import StatementRun, StatementRunStatus, organisation_today
        from numo9.contacts.statement_runs import (
            StatementRunRefused,
            create_run,
            statement_run_job,
        )
        from numo9.jobs.runtime import start_job

        organisation = current_org()
        data = request.data if isinstance(request.data, dict) else {}
        contacts = data.get("contacts")
        if not isinstance(contacts, list) or not contacts:
            return Response(
                {"code": "contacts.run.contacts", "detail": _("Choose contacts from the list.")},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            as_at = (
                dt.date.fromisoformat(str(data["as_of"]))
                if data.get("as_of")
                else organisation_today(organisation)
            )
        except ValueError:
            return _refused(ReportError(_("Choose a valid date."), code="reports.param.invalid"))
        user = request.user
        try:
            run = create_run(
                organisation, "outstanding", as_at, user, contacts=[str(c) for c in contacts]
            )
        except StatementRunRefused as error:
            return Response(
                {"code": error.code, "detail": " ".join(error.messages)},
                status=status.HTTP_400_BAD_REQUEST,
            )
        with transaction.atomic():
            job = start_job(
                statement_run_job,
                organisation=organisation,
                key=f"statement-run:{run.public_id}",
                created_by=user,
                run_id=str(run.public_id),
                user_id=user.pk,
            )
            StatementRun.objects.filter(pk=run.pk, status=StatementRunStatus.DRAFT).update(
                status=StatementRunStatus.RUNNING, job_run=job, updated_at=timezone.now()
            )
        return Response(
            {
                "run": str(run.public_id),
                "job": str(job.public_id),
                "contacts": len(run.contacts),
                "status": "queued",
            },
            status=status.HTTP_202_ACCEPTED,
        )
