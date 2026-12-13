"""Installation services of companion apps (W-02-T08 install; later tasks add uninstall,
re-consent, upgrade, kill switches — ADR-0022 § Installation).

``install(organisation, key, user=…, consent=[scopes])`` — in one transaction:

1. ``user`` may manage the organisation's settings (Owner / Admin: ``organisation.settings.manage``)
   — otherwise ``companion_apps.not_allowed`` (403);
2. the app is ``available`` (``planned`` → "coming soon", 409), not switched off, with an approved
   version that is not switched off (409 otherwise);
3. the organisation is in full mode and not in a payment grace period (read-only or past due →
   ``companion_apps.billing_blocked``, 402, explicit message);
4. the app's product is entitled (package, override, founding when the app is marked) → billed
   ``included``; else the app is sold as an add-on (``addon_price_monthly`` set, CAD 0.00
   allowed) → billed ``addon`` (an outbox event tells billing to add it to the Stripe
   subscription); else ``companion_apps.not_in_package`` (402, names the app and the fix);
5. ``consent`` is exactly the version's scopes (the person saw and accepted every one; anything
   else → ``companion_apps.consent_required``) — stored with the person and the time;
6. an installation already active is returned as it is (no duplicate; the database's partial
   unique constraint settles a race);
7. a confidential **client-credentials OAuth client** (W-01 ``oauth.register``) is created with
   the granted scopes and bound to the installation (its secret kept encrypted for Numo9's app
   runtime); the audit log records ``companion_apps.installation.installed``.

Installations on demo organisations are ``sandbox`` (U-07, T15): their client is the demo's,
so every write lands in the demo's own data (watermarked, never real books); they are left out
of platform metrics (``metrics.install_counts``) and refused (403) if the organisation stops
being a demo (``enforcement``).

Re-installing (T12): while an installation is active, installing again returns it unchanged
(idempotent); after an uninstall it creates a **new** installation of the latest approved
version, with a new consent to that version's scopes (re-consent when they changed) — the
uninstalled row stays (``history``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.audit import service as audit
from numo9.i18n.errors import api_error
from numo9.tenancy.context import org_context

from . import errors
from .models import (
    AppInstallation,
    AppStatus,
    AppVersion,
    Billing,
    CompanionApp,
    InstallStatus,
)

MANAGE = "organisation.settings.manage"

#: Called inside the install transaction (T10: webhook subscriptions of the manifest).
ON_INSTALLED: list[Any] = []


@dataclass(frozen=True)
class Offer:
    """How an organisation could get an app now: ``included``, ``addon`` or None (gated)."""

    billing: str | None
    reason: str  # "" when installable; else an error code


def app_by_key(key: str) -> CompanionApp:
    app = CompanionApp.objects.select_related("product").filter(key=key).first()
    if app is None:
        raise api_error(errors.APP_NOT_FOUND)
    return app


def can_manage(user: Any, organisation: Any) -> bool:
    from numo9.rbac.resolver import has_perm

    return bool(user is not None and getattr(user, "is_authenticated", False)) and has_perm(
        user, organisation, MANAGE
    )


def current_installation(organisation: Any, app: CompanionApp) -> AppInstallation | None:
    with org_context(organisation):
        found: AppInstallation | None = (
            AppInstallation.objects.filter(app=app, deleted_at__isnull=True)
            .exclude(status=InstallStatus.UNINSTALLED)
            .select_related("app_version", "pending_version")
            .first()
        )
        return found


def installable_version(app: CompanionApp) -> AppVersion | None:
    version = app.latest_approved()
    if version is None or version.is_disabled:
        return None
    return version


def offer(organisation: Any, app: CompanionApp) -> Offer:
    """Whether and how ``organisation`` can install ``app`` now (tile state and install check)."""
    from numo9.entitlements.cache import entitlements_for
    from numo9.entitlements.engine import FULL
    from numo9.entitlements.models import SubscriptionStatus

    if app.status == AppStatus.PLANNED:
        return Offer(None, errors.COMING_SOON.code)
    if app.status != AppStatus.AVAILABLE or app.is_disabled or installable_version(app) is None:
        return Offer(None, errors.NOT_AVAILABLE.code)
    answer = entitlements_for(organisation)
    if answer.mode != FULL or answer.reason == SubscriptionStatus.PAST_DUE:
        return Offer(None, errors.BILLING_BLOCKED.code)
    if app.product_code in answer.products:
        return Offer(Billing.INCLUDED, "")
    if app.addon_price_monthly is not None:
        return Offer(Billing.ADDON, "")
    return Offer(None, errors.NOT_IN_PACKAGE.code)


def _refuse(code: str, app: CompanionApp) -> Exception:
    from numo9.i18n.errors import CATALOGUE

    return api_error(CATALOGUE[code], app=app.display_name())


def _create_client(organisation: Any, app: CompanionApp, scopes: list[str], user: Any) -> Any:
    from numo9.public_api import oauth
    from numo9.public_api.models import GrantKind

    return oauth.register(
        organisation,
        name=f"{app.display_name('en')} (Numo9 app)"[:100],
        grant=GrantKind.CLIENT_CREDENTIALS,
        scopes=scopes,
        created_by=user,
    )


def _addon_event(installation: AppInstallation, event_type: str) -> None:
    """Billing's outbox (ADR-0022 § Entitlement): the Stripe add-on starts or ends after commit."""
    from numo9.jobs.outbox import emit

    app = installation.app
    emit(
        installation.organisation,
        event_type,
        key=f"{event_type}:{installation.public_id}",
        aggregate=("companion_apps.installation", str(installation.public_id)),
        payload={
            "installation": str(installation.public_id),
            "app": app.key,
            "product": app.product_code,
            "price_monthly": str(app.addon_price_monthly or "0.00"),
            "currency": "CAD",
        },
    )


def install(
    organisation: Any, key: str, *, user: Any, consent: list[str] | None
) -> tuple[AppInstallation, bool]:
    """Install ``key`` for ``organisation`` (module docstring); returns (installation, created)."""
    from numo9.demo.exclusions import is_demo

    app = app_by_key(key)
    if not can_manage(user, organisation):
        raise api_error(errors.NOT_ALLOWED)
    existing = current_installation(organisation, app)
    if existing is not None:
        return existing, False
    decided = offer(organisation, app)
    if decided.billing is None:
        raise _refuse(decided.reason, app)
    version = installable_version(app)
    assert version is not None  # noqa: S101 - offer() checked it
    if consent is None or sorted(set(consent)) != sorted(version.scopes):
        raise api_error(errors.CONSENT_REQUIRED, app=app.display_name())
    now = timezone.now()
    try:
        with transaction.atomic(), org_context(organisation):
            client, secret = _create_client(organisation, app, list(version.scopes), user)
            installation = AppInstallation(
                organisation=organisation,
                app=app,
                app_version=version,
                status=InstallStatus.INSTALLED,
                granted_scopes=list(version.scopes),
                consent_by=user,
                consent_at=now,
                oauth_client=client,
                oauth_application=client.application,
                client_secret=secret or "",
                billing=decided.billing,
                sandbox=is_demo(organisation),
                created_by=user,
            )
            installation.save()
            for hook in ON_INSTALLED:
                hook(installation)
            if installation.billing == Billing.ADDON:
                _addon_event(installation, "companion_app.addon.started")
            audit.record(
                "companion_apps.installation.installed",
                obj=installation,
                actor=user,
                meta={
                    "app": app.key,
                    "version": version.version,
                    "scopes": list(version.scopes),
                    "billing": installation.billing,
                    "sandbox": installation.sandbox,
                },
            )
    except IntegrityError:  # a concurrent install won the race: return it
        found = current_installation(organisation, app)
        if found is None:
            raise
        return found, False
    return installation, True


# ---- uninstall (W-02-T11) ----------------------------------------------------------------------


def revoke_tokens(application: Any) -> int:
    """Revoke every access and refresh token of the client (RFC 7009 semantics, as
    ``/oauth/revoke/``): the next call with any of them answers 401."""
    from oauth2_provider.models import get_access_token_model, get_refresh_token_model

    if application is None:
        return 0
    count = 0
    refresh_model = get_refresh_token_model()
    for refresh in refresh_model.objects.filter(application=application, revoked__isnull=True):
        refresh.revoke()
        count += 1
    for access in get_access_token_model().objects.filter(application=application):
        access.revoke()
        count += 1
    return count


def end_installation(
    installation: AppInstallation, *, user: Any = None, reason: str = "uninstalled"
) -> AppInstallation:
    """The uninstall itself, in the caller's transaction (also the incident command's)."""
    from numo9.public_api import oauth

    from .webhooks import unsubscribe

    now = timezone.now()
    client = installation.oauth_client
    revoked = revoke_tokens(installation.oauth_application)
    if client is not None and client.disabled_at is None:
        oauth.disable(client)
    hooks = unsubscribe(installation, now)
    installation.status = InstallStatus.UNINSTALLED
    installation.uninstalled_at = now
    installation.uninstalled_by = user if getattr(user, "pk", None) else None
    installation.oauth_application = None
    installation.client_secret = ""
    installation.pending_version = None
    installation.save()
    if installation.billing == Billing.ADDON:
        _addon_event(installation, "companion_app.addon.ended")
    audit.record(
        "companion_apps.installation.uninstalled",
        obj=installation,
        actor=user,
        meta={
            "app": installation.app.key,
            "tokens_revoked": revoked,
            "webhooks_removed": hooks,
            "billing": installation.billing,
            "reason": reason,
        },
    )
    return installation


def uninstall(organisation: Any, key: str, *, user: Any) -> AppInstallation:
    """Uninstall ``key`` (ADR-0022 § Uninstall): one transaction — tokens revoked and the client
    disabled, webhook endpoints removed with their pending deliveries, an add-on ended (outbox for
    Stripe), status ``uninstalled`` with who and when, audit. Records the app created stay."""
    app = app_by_key(key)
    if not can_manage(user, organisation):
        raise api_error(errors.NOT_ALLOWED)
    with transaction.atomic(), org_context(organisation):
        installation = (
            AppInstallation.objects.select_for_update()
            .filter(app=app, deleted_at__isnull=True)
            .exclude(status=InstallStatus.UNINSTALLED)
            .first()
        )
        if installation is None:
            raise api_error(errors.NOT_INSTALLED, app=app.display_name())
        return end_installation(installation, user=user)


# ---- re-install and history (W-02-T12) ---------------------------------------------------------


def history(organisation: Any, app: CompanionApp) -> list[AppInstallation]:
    """Every installation of ``app`` in ``organisation``, newest first — uninstalled ones too
    (re-installing creates a new row; the old one is kept for history)."""
    with org_context(organisation):
        return list(
            AppInstallation.objects.filter(app=app, deleted_at__isnull=True)
            .select_related("app_version", "consent_by", "uninstalled_by")
            .order_by("-created_at", "-pk")
        )
