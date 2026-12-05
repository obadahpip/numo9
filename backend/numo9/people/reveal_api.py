"""Reveal a worker's SIN or bank details (M-01-T09, served under the workers API of T10).

``POST /api/v1/o/<org>/people/workers/<id>/reveal-sin`` → ``{"value": "046454286"}``;
``POST …/reveal-bank`` → ``{"institution", "transit", "account"}``.

1. permission ``payroll.sin.view`` / ``payroll.bank.view`` (else ``403 permission.denied``) —
   seeing the worker (``hr.worker.view``) is not enough;
2. a password or authenticator confirmation in the last 5 minutes (allauth re-authentication:
   ``POST /_allauth/browser/v1/auth/reauthenticate`` or ``…/auth/2fa/reauthenticate``), else
   ``401 security.reauthentication_required`` — the web app shows "Confirm it's you" and asks
   again;
3. the worker must be in the organisation (another organisation's id → 404);
4. ``numo9.people.reveal`` writes ``security.value.revealed`` with the field, the user and the IP.

Responses are ``Cache-Control: no-store``.
"""

from __future__ import annotations

from typing import Any

from allauth.account.internal.flows.reauthentication import did_recently_reauthenticate
from django.core.exceptions import ValidationError
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.i18n import errors
from numo9.i18n.errors import api_error
from numo9.rbac.drf import requires_permission

from .models import Worker
from .permissions import BANK_VIEW, SIN_VIEW
from .reveal import reveal_bank, reveal_sin

#: Feature key of the HR worker master (catalogue migration 0013).
HR_READ = "payroll.hr_core.read"


def require_recent_reauthentication(request: Request) -> None:
    """``401 security.reauthentication_required`` unless the user confirmed their password (or
    authenticator code) in the last 5 minutes (allauth's ``reauthentication_timeout``)."""
    if not did_recently_reauthenticate(request._request):
        raise api_error(errors.SECURITY_REAUTHENTICATION_REQUIRED)


def live_worker(public_id: Any) -> Worker:
    try:
        found: Worker | None = Worker.objects.filter(
            public_id=public_id, deleted_at__isnull=True
        ).first()
    except ValidationError:
        found = None
    if found is None:  # the scoped manager: another organisation's worker isn't found
        raise NotFound
    return found


class SinSerializer(serializers.Serializer[Any]):
    value = serializers.CharField(allow_blank=True)


class BankSerializer(serializers.Serializer[Any]):
    institution = serializers.CharField(allow_blank=True)
    transit = serializers.CharField(allow_blank=True)
    account = serializers.CharField(allow_blank=True)


def _no_store(response: Response) -> Response:
    response["Cache-Control"] = "no-store"
    return response


class RevealSinView(APIView):
    required_feature = HR_READ

    @requires_permission(SIN_VIEW.key)
    @extend_schema(
        operation_id="people_worker_reveal_sin",
        summary="The worker's full SIN (password confirmed in the last 5 minutes, audited)",
        request=None,
        responses=SinSerializer,
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = live_worker(public_id)
        require_recent_reauthentication(request)
        value = reveal_sin(worker, request.user)  # IP: the request's, from the audit context
        return _no_store(Response({"value": value}))


class RevealBankView(APIView):
    required_feature = HR_READ

    @requires_permission(BANK_VIEW.key)
    @extend_schema(
        operation_id="people_worker_reveal_bank",
        summary="The worker's full bank details (password confirmed, audited)",
        request=None,
        responses=BankSerializer,
    )
    def post(self, request: Request, org: Any, public_id: Any) -> Response:
        worker = live_worker(public_id)
        require_recent_reauthentication(request)
        bank = reveal_bank(worker, request.user)
        return _no_store(
            Response(
                {"institution": bank.institution, "transit": bank.transit, "account": bank.account}
            )
        )
