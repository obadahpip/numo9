"""Online-payments endpoints (P-01-T13), under ``/api/v1/o/<org>/payments/`` — feature
``accounting.online_payments`` (read for GET, write for changes; an organisation without
Accounting gets 402 naming it — gap 6: explicit gate, never a redirect).

- ``GET payments/gateway`` — the status screen's data: connected or not, status, mode, masked
  account, enabled flags, the three steps (connect → verify → choose methods) and which is current,
  the banner (Stripe's requirements in plain language), methods (on / available, with the reason
  when Stripe hasn't enabled one), the accounting mapping and the choices for it, the status card,
  the publishable key for Stripe.js and what the person may do. ``payments.gateway.view``.
- ``GET payments/health`` — the status card alone (dashboard / Sales overview), read from local
  tables only. ``payments.gateway.view``.
- ``POST payments/gateway/connect`` — create (once) the Express account and its accounting
  mapping and return an Account Session client secret for the embedded onboarding component; a
  second call returns the same account. ``payments.gateway.manage``.
- ``POST payments/gateway/connect-standard`` ``{"code"}`` — connect an existing Standard account
  (OAuth authorisation code). ``payments.gateway.manage``.
- ``POST payments/gateway/onboarding-link`` ``{"return_url"?}`` — the hosted onboarding link
  (fallback). ``POST payments/gateway/refresh`` — ask Stripe now. ``POST
  payments/gateway/dashboard`` — an Express dashboard login link. ``payments.gateway.manage``.
- ``PATCH payments/gateway/methods`` ``{"methods": ["card", "wallets", "acss_debit"]}`` and
  ``PATCH payments/gateway/mapping`` ``{"clearing_account"?, "fee_account"?, "payout_account"?}``
  (public ids). ``payments.gateway.manage``.
- ``GET payments/gateway/disconnect`` — what is still pending; ``POST`` ``{"confirm":
  "DISCONNECT"}`` — disconnect (P-01-T16): 409 ``payments.disconnect.pending`` with the count and
  amount while payments are pending, 400 without the typed confirmation.
  ``payments.gateway.manage``.

Every change writes an audit event ``payments.gateway.<action>``. Stripe errors answer 502 / 503
with the catalogue codes (``payments.stripe_refused`` / ``.stripe_unreachable``); nothing is half
done. The gateway id is never taken from the request: it is the organisation's active account.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils.translation import gettext as _
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.audit.service import record
from numo9.catalogue.drf import requires_feature
from numo9.i18n.errors import CatalogueError, error_detail
from numo9.orgsettings.locks import acting_user
from numo9.rbac.drf import requires_permission
from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import current_org

from . import accounts, onboarding
from .errors import NOT_CONNECTED
from .health import card_for
from .models import GatewayStatus, PaymentGatewayAccount, PaymentMethod
from .permissions import GATEWAY_MANAGE, GATEWAY_VIEW
from .presentation import banner_for

READ = "accounting.online_payments.read"
WRITE = "accounting.online_payments.write"

#: The Stripe capability a method needs.
CAPABILITY_OF: dict[str, str] = {
    PaymentMethod.CARD: "card_payments",
    PaymentMethod.WALLETS: "card_payments",
    PaymentMethod.ACSS_DEBIT: "acss_debit_payments",
}


def _organisation() -> Any:
    organisation = current_org()
    if organisation is None:  # pragma: no cover - the routes are under /o/<org>/
        raise CatalogueError(NOT_CONNECTED)
    return organisation


def _gateway() -> PaymentGatewayAccount | None:
    return onboarding.active_gateway(organisation=_organisation())


def _required() -> PaymentGatewayAccount:
    gateway = _gateway()
    if gateway is None:
        raise CatalogueError(NOT_CONNECTED)
    return gateway


def _audit(action: str, gateway: PaymentGatewayAccount, **changes: Any) -> None:
    record(
        f"payments.gateway.{action}",
        obj=gateway,
        organisation=gateway.organisation,
        object_type="payments.PaymentGatewayAccount",
        object_id=str(gateway.public_id),
        object_label=gateway.masked_account or str(_("Stripe account")),
        changes={key: list(value) for key, value in changes.items()},
        actor=acting_user(),
    )


def steps_of(gateway: PaymentGatewayAccount | None) -> dict[str, Any]:
    """Connect → Verify → Choose methods: which are done and which is current."""
    connected = gateway is not None and bool(gateway.stripe_account_id)
    verified = connected and gateway is not None and gateway.status == GatewayStatus.ACTIVE
    current = "methods" if verified else ("verify" if connected else "connect")
    return {
        "current": current,
        "done": [s for s, ok in (("connect", connected), ("verify", verified)) if ok],
    }


def methods_of(gateway: PaymentGatewayAccount) -> list[dict[str, Any]]:
    rows = []
    for method in PaymentMethod:
        capability = (gateway.capabilities or {}).get(CAPABILITY_OF[method], "")
        available = capability in ("active", "pending") or not gateway.capabilities
        rows.append(
            {
                "method": method.value,
                "label": str(method.label),
                "enabled": method.value in (gateway.methods_enabled or []),
                "available": available,
                "reason": (
                    "" if available else _("Stripe hasn't enabled this method on your account yet.")
                ),
            }
        )
    return rows


def _choices(gateway: PaymentGatewayAccount) -> dict[str, Any]:
    from numo9.banking.models import BankAccount, BankAccountType
    from numo9.ledger.models import Account, AccountStatus, AccountType

    banks = BankAccount.objects.pickable().select_related("gl_account").order_by("display_name")
    fees = Account.objects.filter(
        type=AccountType.EXPENSE, status=AccountStatus.ACTIVE, deleted_at__isnull=True
    ).order_by("code")

    def bank(row: Any) -> dict[str, Any]:
        return {"id": str(row.public_id), "code": row.gl_account.code, "name": row.display_name}

    return {
        "clearing_accounts": [bank(b) for b in banks if b.type == BankAccountType.CLEARING],
        "fee_accounts": [{"id": str(a.public_id), "code": a.code, "name": a.name} for a in fees],
        "payout_accounts": [bank(b) for b in banks if b.type != BankAccountType.CLEARING],
    }


def status_payload(gateway: PaymentGatewayAccount | None, user: Any) -> dict[str, Any]:
    organisation = _organisation()
    can_manage = bool(user and has_perm(user, organisation, GATEWAY_MANAGE.key))
    body: dict[str, Any] = {
        "connected": gateway is not None and bool(gateway.stripe_account_id),
        "steps": steps_of(gateway),
        "card": card_for(gateway),
        "publishable_key": getattr(settings, "STRIPE_PUBLISHABLE_KEY", ""),
        "can": {"manage": can_manage},
        "gateway": None,
    }
    if gateway is None:
        return body
    body["gateway"] = {
        "status": gateway.status,
        "status_label": str(GatewayStatus(gateway.status).label),
        "topology": gateway.topology,
        "mode": gateway.mode,
        "account": gateway.masked_account,
        "charges_enabled": gateway.charges_enabled,
        "payouts_enabled": gateway.payouts_enabled,
        "details_submitted": gateway.details_submitted,
        "status_refreshed_at": (
            gateway.status_synced_at.isoformat() if gateway.status_synced_at else None
        ),
        "banner": banner_for(gateway),
        "methods": methods_of(gateway),
        "mapping": accounts.mapping_of(gateway),
        "choices": _choices(gateway),
    }
    return body


class GatewayView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_gateway_status",
        summary="Online payments: connection, status, steps, banner, methods, mapping",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(status_payload(_gateway(), acting_user()))


class HealthView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_VIEW.key)
    @requires_feature(READ)
    @extend_schema(
        operation_id="payments_health",
        summary="The online-payments status card (local data only, never a live Stripe call)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        return Response(card_for(_gateway()))


class ConnectView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_connect",
        summary="Create (once) the Stripe Express account and start embedded onboarding",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        user = acting_user()
        existed = _gateway()
        gateway = onboarding.connect(_organisation(), user)
        if existed is None or not existed.stripe_account_id:
            _audit("connected", gateway, account=["", gateway.masked_account])
        secret = (
            onboarding.onboarding_session(gateway) if gateway.status != GatewayStatus.ACTIVE else ""
        )
        return Response({"client_secret": secret, **status_payload(gateway, user)})


class StandardSerializer(serializers.Serializer[Any]):
    code = serializers.CharField(max_length=255)


class ConnectStandardView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_connect_standard",
        summary="Connect an existing Standard Stripe account (OAuth code)",
        request=StandardSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        payload = StandardSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        gateway = onboarding.connect_standard(
            _organisation(), payload.validated_data["code"], acting_user()
        )
        _audit(
            "connected", gateway, account=["", gateway.masked_account], topology=["", "standard"]
        )
        return Response(status_payload(gateway, acting_user()))


class LinkSerializer(serializers.Serializer[Any]):
    return_url = serializers.URLField(required=False, allow_blank=True, default="")


class OnboardingLinkView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_onboarding_link",
        summary="A hosted Stripe onboarding link (when the embedded form can't load)",
        request=LinkSerializer,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from numo9.notifications.channels import absolute_link

        payload = LinkSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        back = absolute_link(f"/o/{_organisation().public_id}/settings/payments")
        url = onboarding.onboarding_link(
            _required(),
            refresh_url=f"{back}?onboarding=refresh",
            return_url=f"{back}?onboarding=done",
        )
        return Response({"url": url})


class RefreshView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_refresh",
        summary="Ask Stripe for the account's status now",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        gateway = onboarding.refresh(_required())
        return Response(status_payload(gateway, acting_user()))


class DashboardView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_dashboard",
        summary="A one-time login link to the Stripe Express dashboard",
        request=None,
        responses={200: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        return Response({"url": onboarding.dashboard_link(_required())})


class MethodsSerializer(serializers.Serializer[Any]):
    methods = serializers.ListField(
        child=serializers.ChoiceField(choices=PaymentMethod.values), allow_empty=False
    )


class MethodsView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_methods",
        summary="Choose the payment methods customers are offered",
        request=MethodsSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any) -> Response:
        payload = MethodsSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        wanted = [m for m in PaymentMethod.values if m in payload.validated_data["methods"]]
        gateway = _required()
        if PaymentMethod.WALLETS in wanted and PaymentMethod.CARD not in wanted:
            raise serializers.ValidationError(
                {"methods": [_("Apple Pay and Google Pay need cards turned on.")]}
            )
        unavailable = [
            row["label"]
            for row in methods_of(gateway)
            if row["method"] in wanted and not row["available"] and not row["enabled"]
        ]
        if unavailable:
            raise serializers.ValidationError(
                {
                    "methods": [
                        _("Stripe hasn't enabled %(methods)s on your account yet.")
                        % {"methods": ", ".join(unavailable)}
                    ]
                }
            )
        with transaction.atomic():
            row = PaymentGatewayAccount.objects.select_for_update().get(pk=gateway.pk)
            before = list(row.methods_enabled or [])
            row.methods_enabled = wanted
            row.save(update_fields=["methods_enabled", "updated_at"])
            if before != wanted:
                _audit("methods_changed", row, methods=[before, wanted])
        return Response(status_payload(row, acting_user()))


class MappingSerializer(serializers.Serializer[Any]):
    clearing_account = serializers.UUIDField(required=False)
    fee_account = serializers.UUIDField(required=False)
    payout_account = serializers.UUIDField(required=False)


class MappingView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_mapping",
        summary="Choose the clearing, processing-fee and payouts accounts",
        request=MappingSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT},
    )
    def patch(self, request: Request, org: Any) -> Response:
        from numo9.banking.models import BankAccount
        from numo9.ledger.models import Account

        payload = MappingSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        gateway = _required()

        def pick(model: Any, key: str, error: Any) -> Any:
            if key not in data:
                return None
            found = model.objects.filter(public_id=data[key]).first()
            if found is None:
                raise serializers.ValidationError({key: [error_detail(error)]})
            return found

        clearing = pick(BankAccount, "clearing_account", accounts.CLEARING_INVALID)
        fee = pick(Account, "fee_account", accounts.FEE_INVALID)
        payout = pick(BankAccount, "payout_account", accounts.PAYOUT_INVALID)
        before = accounts.mapping_of(gateway)
        try:
            changed = accounts.set_mapping(gateway, clearing=clearing, fee=fee, payout=payout)
        except CatalogueError as error:
            raise serializers.ValidationError(
                {"detail": [str(error.detail)], "code": [str(error.get_codes())]}
            ) from None
        after = accounts.mapping_of(changed)
        diff = {
            key: [(before[key] or {}).get("code"), (after[key] or {}).get("code")]
            for key in ("clearing_account", "fee_account", "payout_account")
            if before[key] != after[key]
        }
        if diff:
            _audit("mapping_changed", changed, **diff)
        return Response(status_payload(changed, acting_user()))


class DisconnectSerializer(serializers.Serializer[Any]):
    confirm = serializers.CharField(max_length=20)


class DisconnectView(APIView):
    queryset = PaymentGatewayAccount.objects.none()

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_pending",
        summary="What is still pending on the Stripe account (before disconnecting)",
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request: Request, org: Any) -> Response:
        from .disconnect import pending_payments

        return Response(pending_payments(_required()))

    @requires_permission(GATEWAY_MANAGE.key)
    @requires_feature(WRITE)
    @extend_schema(
        operation_id="payments_gateway_disconnect",
        summary="Disconnect Stripe (typed confirmation; refused while payments are pending)",
        request=DisconnectSerializer,
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 409: OpenApiTypes.OBJECT},
    )
    def post(self, request: Request, org: Any) -> Response:
        from .disconnect import disconnect

        payload = DisconnectSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        if payload.validated_data["confirm"].strip() != "DISCONNECT":
            raise serializers.ValidationError({"confirm": [_("Type DISCONNECT to confirm.")]})
        gateway = _required()
        done = disconnect(gateway, acting_user())
        _audit("disconnected", done, status=[gateway.status, done.status])
        return Response(status_payload(None, acting_user()))
