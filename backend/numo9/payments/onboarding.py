"""Connecting an owner to Stripe (P-01-T04): create the account, onboard it, refresh its status.

``active_gateway(organisation=…)`` / ``active_gateway(practice=…)`` — the owner's active
``PaymentGatewayAccount`` (``None`` when not connected).

``connect(owner, user)`` — the owner's active account, created if there is none (an organisation's
also gets its accounting mapping, ``accounts.ensure_accounts``, P-01-T08): a local row is made
first (the owner row locked; the database allows one active account per owner, P-01-T03), then the
Express account is created at Stripe with the idempotency key ``numo9-connect-<row>`` and its id
and status stored. Calling it again — a double click, a retry after a timeout, two tabs — returns
the same row and never creates a second Stripe account: an account id already stored is reused, and
a retried creation sends the same idempotency key (Stripe answers with the account it already
made).

``connect_standard(owner, code, user)`` — ADR-0017's alternative: an existing Standard account
connected by OAuth (the authorisation code is exchanged for the account id).

``onboarding_session(account)`` — the client secret of an Account Session for the embedded
onboarding component; ``onboarding_link(account, refresh_url=…, return_url=…)`` — the hosted
fallback. ``refresh(account)`` — read the account at Stripe and store what it says
(``apply_account``: enabled flags, requirements, capabilities, the derived status).
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.models import Organisation, Practice

from .config import assert_mode, current_mode
from .errors import GatewayError
from .gateway import gateway_for, get_gateway
from .models import GatewayStatus, GatewayTopology, PaymentGatewayAccount, derive_status

#: The parts of Stripe's ``requirements`` hash Numo9 keeps.
REQUIREMENT_KEYS: tuple[str, ...] = (
    "currently_due",
    "eventually_due",
    "past_due",
    "pending_verification",
    "disabled_reason",
    "current_deadline",
    "errors",
)


def _owner_fields(owner: Organisation | Practice) -> dict[str, Any]:
    if isinstance(owner, Organisation):
        return {"organisation": owner}
    if isinstance(owner, Practice):
        return {"practice": owner}
    raise TypeError("A gateway account belongs to an organisation or a practice.")


def active_gateway(
    *, organisation: Organisation | None = None, practice: Practice | None = None
) -> PaymentGatewayAccount | None:
    if (organisation is None) == (practice is None):
        raise TypeError("Give an organisation or a practice.")
    owner: dict[str, Any] = (
        {"organisation": organisation} if organisation is not None else {"practice": practice}
    )
    return PaymentGatewayAccount.objects.filter(disconnected_at__isnull=True, **owner).first()


def _locked_row(owner: Organisation | Practice, user: Any, topology: str) -> PaymentGatewayAccount:
    fields = _owner_fields(owner)
    with transaction.atomic():
        type(owner).objects.select_for_update().filter(pk=owner.pk).first()
        row = PaymentGatewayAccount.objects.filter(disconnected_at__isnull=True, **fields).first()
        if row is None:
            row = PaymentGatewayAccount.objects.create(
                topology=topology,
                mode=current_mode(),
                created_by=user if getattr(user, "is_authenticated", False) else None,
                **fields,
            )
    return row


def _metadata(row: PaymentGatewayAccount) -> dict[str, str]:
    owner = row.owner
    return {
        "numo9_owner_kind": row.owner_kind,
        "numo9_owner": str(owner.public_id),
        "numo9_gateway": str(row.public_id),
    }


def apply_account(row: PaymentGatewayAccount, data: dict[str, Any]) -> str:
    """Store what Stripe says about the account (``data`` = the account object); return the
    status the row had before."""
    before = row.status
    requirements = data.get("requirements") or {}
    row.charges_enabled = bool(data.get("charges_enabled"))
    row.payouts_enabled = bool(data.get("payouts_enabled"))
    row.details_submitted = bool(data.get("details_submitted"))
    row.requirements = {
        key: requirements.get(key) for key in REQUIREMENT_KEYS if requirements.get(key) is not None
    }
    capabilities = data.get("capabilities")
    if isinstance(capabilities, dict):
        row.capabilities = {str(k): str(v) for k, v in capabilities.items()}
    if data.get("country"):
        row.country = str(data["country"]).upper()[:2]
    if data.get("default_currency"):
        row.default_currency = str(data["default_currency"]).upper()[:3]
    row.status = derive_status(row)
    row.status_synced_at = timezone.now()
    row.save()
    return before


def connect(
    owner: Organisation | Practice, user: Any = None, *, email: str = ""
) -> PaymentGatewayAccount:
    """The owner's active Express account, created once (module docstring)."""
    row = _locked_row(owner, user, GatewayTopology.EXPRESS)
    if row.stripe_account_id:
        return _with_accounts(row, user)
    created = get_gateway().create_account(
        email=email or str(getattr(user, "email", "") or ""),
        business_name=str(owner.name),
        country=row.country,
        metadata=_metadata(row),
        idempotency_key=f"numo9-connect-{row.public_id}",
    )
    account_id = str(created.get("id") or "")
    if not account_id.startswith("acct_"):
        raise GatewayError("no account id")
    with transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=row.pk)
        if not row.stripe_account_id:
            row.stripe_account_id = account_id
            apply_account(row, created)
    return _with_accounts(row, user)


def _with_accounts(row: PaymentGatewayAccount, user: Any) -> PaymentGatewayAccount:
    """An organisation's gateway gets its clearing / fee / payout mapping (P-01-T08)."""
    from .accounts import ensure_accounts

    return ensure_accounts(row, user) if row.organisation_id else row


def connect_standard(owner: Organisation | Practice, code: str, user: Any = None) -> Any:
    """Connect an existing Standard account by OAuth (ADR-0017 alternative)."""
    gateway = get_gateway()
    account_id = gateway.oauth_token(code)
    row = _locked_row(owner, user, GatewayTopology.STANDARD)
    with transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=row.pk)
        if row.stripe_account_id and row.stripe_account_id != account_id:
            raise GatewayError("another Stripe account is already connected")
        row.stripe_account_id = account_id
        row.topology = GatewayTopology.STANDARD
        apply_account(row, gateway.retrieve_account(account_id))
    return _with_accounts(row, user)


def _require_account(row: PaymentGatewayAccount) -> str:
    if not row.stripe_account_id or row.status == GatewayStatus.DISCONNECTED:
        from numo9.i18n.errors import CatalogueError

        from .errors import NOT_CONNECTED

        raise CatalogueError(NOT_CONNECTED)
    assert_mode(row)
    return row.stripe_account_id


def onboarding_session(row: PaymentGatewayAccount) -> str:
    return gateway_for(row).create_account_session(_require_account(row))


def onboarding_link(row: PaymentGatewayAccount, *, refresh_url: str, return_url: str) -> str:
    return gateway_for(row).create_account_link(
        _require_account(row), refresh_url=refresh_url, return_url=return_url
    )


def dashboard_link(row: PaymentGatewayAccount) -> str:
    return gateway_for(row).create_login_link(_require_account(row))


def refresh(row: PaymentGatewayAccount) -> PaymentGatewayAccount:
    from .handlers import after_status_change

    data = gateway_for(row).retrieve_account(_require_account(row))
    with transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=row.pk)
        before = apply_account(row, data)
        after_status_change(row, before)
    return row
