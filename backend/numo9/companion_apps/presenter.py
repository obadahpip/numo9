"""What the screens and APIs show of companion apps (W-02-T16, T17): public-safe dicts, texts in
the request's language. Never the client secret, never a token."""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.public_api.scopes import SCOPES

from .models import AppInstallation, AppVersion, Billing, CompanionApp, InstallStatus
from .services import Offer, offer

#: Tile states (Phase 8 §3.1 rule 4): never a silent redirect.
INSTALLED, INCLUDED, ADDON, COMING_SOON, UNAVAILABLE = (
    "installed",
    "included",
    "addon",
    "coming_soon",
    "unavailable",
)


def scope_rows(names: list[str]) -> list[dict[str, Any]]:
    """Each scope in plain language with read / write (Phase 8 §3.5 microcopy)."""
    rows = []
    for name in sorted(names):
        scope = SCOPES.get(name)
        rows.append(
            {
                "name": name,
                "label": str(scope.label) if scope else name,
                "description": str(scope.description) if scope else "",
                "access": "read" if scope is None or scope.access == "read" else "write",
            }
        )
    return rows


def price(app: CompanionApp) -> str | None:
    return f"{app.addon_price_monthly:.2f}" if app.addon_price_monthly is not None else None


def person(user: Any) -> dict[str, str] | None:
    if user is None:
        return None
    return {"id": str(user.public_id), "name": user.name or user.email}


def _moment(value: Any) -> str | None:
    return value.isoformat() if value else None


def installation_body(row: AppInstallation) -> dict[str, Any]:
    pending: AppVersion | None = row.pending_version
    added = sorted(set(pending.scopes) - set(row.granted_scopes)) if pending else []
    return {
        "id": str(row.public_id),
        "app": row.app.key,
        "status": row.status,
        "version": row.app_version.version,
        "granted_scopes": scope_rows(list(row.granted_scopes)),
        "billing": row.billing,
        "sandbox": row.sandbox,
        "consent_by": person(row.consent_by),
        "consent_at": _moment(row.consent_at),
        "installed_at": _moment(row.created_at),
        "suspended_at": _moment(row.suspended_at),
        "suspended_reason": row.suspended_reason,
        "uninstalled_at": _moment(row.uninstalled_at),
        "uninstalled_by": person(row.uninstalled_by),
        "pending_upgrade": (
            {
                "version": pending.version,
                "scopes": scope_rows(list(pending.scopes)),
                "added_scopes": scope_rows(added),
                "deadline": _moment(row.app_version.retire_deadline),
            }
            if pending
            else None
        ),
    }


def _state(app: CompanionApp, current: AppInstallation | None, decided: Offer) -> str:
    if current is not None:
        return INSTALLED
    if decided.reason == "companion_apps.coming_soon":
        return COMING_SOON
    if decided.billing == Billing.INCLUDED:
        return INCLUDED
    if decided.billing == Billing.ADDON:
        return ADDON
    return UNAVAILABLE


def _reason_text(code: str, app: CompanionApp) -> str:
    if not code:
        return ""
    from numo9.i18n.errors import CATALOGUE

    return CATALOGUE[code].text(app=app.display_name())


def tile(app: CompanionApp, organisation: Any, current: AppInstallation | None) -> dict[str, Any]:
    decided = offer(organisation, app)
    state = _state(app, current, decided)
    version = app.latest_approved()
    return {
        "key": app.key,
        "name": app.display_name(),
        "summary": app.display_description(),
        "icon": app.icon,
        "publisher": "Numo9",
        "state": state,
        "price_monthly": price(app),
        "currency": "CAD",
        "installable": current is None and decided.billing is not None,
        "reason": decided.reason if state == UNAVAILABLE else "",
        "reason_text": _reason_text(decided.reason, app) if state == UNAVAILABLE else "",
        "version": version.version if version else None,
        "installation": (
            {
                "id": str(current.public_id),
                "status": current.status,
                "billing": current.billing,
                "pending_consent": current.pending_consent,
            }
            if current
            else None
        ),
    }


def detail(
    app: CompanionApp,
    organisation: Any,
    current: AppInstallation | None,
    history: list[AppInstallation],
) -> dict[str, Any]:
    version = app.latest_approved()
    body = tile(app, organisation, current)
    body.update(
        {
            "description": app.display_description(),
            "scopes": scope_rows(list(version.scopes)) if version else [],
            "events": list(version.events) if version else [],
            "billing_summary": billing_summary(app, body["state"]),
            "stops_on_uninstall": [
                _("Its access to this organisation's data, at once"),
                _("Syncing and background jobs"),
                _("Webhook notifications to the app"),
            ],
            "stays_on_uninstall": [
                _("Everything the app already created (for example imported statement lines)"),
                _("The activity history and the audit log"),
            ],
            "current": installation_body(current) if current else None,
            "history": [
                installation_body(row) for row in history if row.status == InstallStatus.UNINSTALLED
            ],
        }
    )
    return body


def billing_summary(app: CompanionApp, state: str) -> str:
    if state == INCLUDED:
        return _("Included in your package: no change to your bill.")
    if state == ADDON:
        return _("Adds CAD %(price)s a month to your subscription, prorated.") % {
            "price": price(app)
        }
    return ""
