"""Public mandate setup endpoints (P-04-T04), under ``/api/v1/public/mandate/<token>`` — no
sign-in: the random setup-link token is the credential (stored hashed).

- ``GET mandate/<token>`` — the page: state (``ready``, ``verification_pending``, ``active``,
  ``expired``; 404 unknown), the organisation's legal name, the contact's name, the methods offered
  (``acss_debit`` / ``card``), what Stripe.js needs (publishable key, connected account) and, once
  set up, the method shown (bank or brand, last 4);
- ``POST mandate/<token>/setup`` ``{"method"}`` — the SetupIntent's client secret;
- ``GET mandate/<token>/status`` — refreshed from Stripe while pending (the page polls it).

Minimal data: no address, email or invoice; never bank or card details. Rate limit as the pay page.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from numo9.rbac.drf import PUBLIC, requires_permission
from numo9.tenancy.context import org_context

from .mandates import find_by_token, link_state, methods_offered, refresh, start_setup
from .models import PaymentMandate
from .public_api import _Public, rate_limited


def _mandate(token: str) -> PaymentMandate:
    found = find_by_token(token)
    if found is None:
        raise NotFound(_("This setup link isn't valid."))
    return found


def page(mandate: PaymentMandate) -> dict[str, Any]:
    from numo9.orgsettings.service import get_settings

    from .intents import payable_gateway

    organisation = mandate.organisation
    with org_context(organisation):
        org_settings = get_settings(organisation)
        state = link_state(mandate)
        gateway = payable_gateway(organisation) if state == "ready" else None
        return {
            "state": state,
            "organisation": {
                "name": org_settings.legal_name or org_settings.display_name or organisation.name
            },
            "contact": mandate.contact.display_name,
            "methods": methods_offered(gateway),
            "available": gateway is not None,
            "publishable_key": getattr(settings, "STRIPE_PUBLISHABLE_KEY", ""),
            "stripe_account": gateway.stripe_account_id if gateway is not None else "",
            "mandate": {
                "method": mandate.method,
                "status": mandate.status,
                "display_last4": mandate.display_last4,
                "bank_name": mandate.bank_name,
            },
        }


class _MandatePublic(_Public):
    queryset = PaymentMandate._base_manager.none()  # type: ignore[assignment]


class MandatePageView(_MandatePublic):
    @requires_permission(PUBLIC)  # the random setup token is the credential
    @extend_schema(
        operation_id="public_mandate_page",
        summary="Public mandate setup page (organisation, contact, methods, state)",
        responses={200: OpenApiTypes.OBJECT, 404: None, 429: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        return Response(page(_mandate(token)))


class MandateSetupView(_MandatePublic):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_mandate_setup",
        summary="Start the setup (SetupIntent client secret) for a bank account or a card",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT, 400: None, 409: None},
    )
    def post(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        mandate = _mandate(token)
        method = str(request.data.get("method") or "") if isinstance(request.data, dict) else ""
        secret = start_setup(mandate, method)
        return Response({"client_secret": secret, "method": method})


class MandateStatusView(_MandatePublic):
    @requires_permission(PUBLIC)
    @extend_schema(
        operation_id="public_mandate_status",
        summary="The setup's state, refreshed from Stripe while pending",
        responses={200: OpenApiTypes.OBJECT, 404: None},
    )
    def get(self, request: Request, token: str) -> Response:
        if (limited := rate_limited(request, token)) is not None:
            return limited
        return Response(page(refresh(_mandate(token))))
