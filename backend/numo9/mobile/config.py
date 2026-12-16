"""The app's start-up configuration (Y-01-T15): ``GET /api/v1/mobile/config``.

What the app asks before (and after) signing in:

- **versions** — per platform, the oldest supported version (``minimum``), the newest in the
  stores (``latest``) and the store link. They come from ``MobileReleasePolicy`` (one row, edited
  in the platform console with ``platform.flags.manage``: ``GET/PUT
  /api/v1/platform/mobile/release``, audited), else from the settings — so raising the minimum
  needs no deploy. With the app's ``X-Client`` header the answer also says, for that app,
  ``update_required`` (older than the minimum: the app shows only "Update Numo9") and
  ``update_available``;
- **flags** — the U-06 feature flags (django-waffle, ``platform.flags``), on or off for this
  request: everyone / the signed-in person / their practices / the organisation of
  ``X-Numo9-Org`` (only one the person can open; another is ignored, never revealed);
- **urls** — support, privacy, terms and status pages.

Open to signed-out callers (the version check runs before sign-in); flags then only reflect
"on for everyone".
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from django.conf import settings
from django.db import transaction

from .client import is_older, parse_client
from .models import ANDROID, IOS, PLATFORMS, MobileReleasePolicy

FIELDS = ("min_version_ios", "min_version_android", "latest_version_ios", "latest_version_android")


def _defaults() -> dict[str, str]:
    return {
        "min_version_ios": str(settings.NUMO9_MOBILE_MIN_VERSION_IOS),
        "min_version_android": str(settings.NUMO9_MOBILE_MIN_VERSION_ANDROID),
        "latest_version_ios": "",
        "latest_version_android": "",
    }


def release_policy() -> dict[str, str]:
    """The saved values, each falling back to the settings when empty."""
    values = _defaults()
    row = MobileReleasePolicy.objects.filter(pk=1).first()
    if row is not None:
        for name in FIELDS:
            saved = getattr(row, name)
            if saved:
                values[name] = saved
    return values


def update_release_policy(data: dict[str, str], actor: Any = None) -> dict[str, str]:
    """Save the console's values (empty = back to the setting) and audit the change."""
    from numo9.audit.service import record

    with transaction.atomic():
        row, _ = MobileReleasePolicy.objects.select_for_update().get_or_create(pk=1)
        before = {name: getattr(row, name) for name in FIELDS}
        for name in FIELDS:
            if name in data:
                setattr(row, name, data[name] or "")
        row.updated_by = actor if getattr(actor, "is_authenticated", False) else None
        row.save()
        changes = {
            name: [before[name], getattr(row, name)]
            for name in FIELDS
            if before[name] != getattr(row, name)
        }
        record(
            "mobile.release_policy.updated",
            organisation=None,
            obj=row,
            actor=actor,
            changes=changes,
        )
    return release_policy()


def _store_url(platform: str) -> str:
    if platform == IOS:
        return str(settings.NUMO9_MOBILE_STORE_URL_IOS)
    return str(settings.NUMO9_MOBILE_STORE_URL_ANDROID)


def versions() -> dict[str, dict[str, str | None]]:
    policy = release_policy()
    return {
        platform: {
            "minimum": policy[f"min_version_{platform}"],
            "latest": policy[f"latest_version_{platform}"] or None,
            "store_url": _store_url(platform),
        }
        for platform in (IOS, ANDROID)
    }


def client_status(header: str | None, table: dict[str, dict[str, str | None]]) -> Any:
    client = parse_client(header)
    if client is None or client["platform"] not in PLATFORMS:
        return None
    row = table[client["platform"]]
    version = client["app_version"]
    return {
        **client,
        "update_required": is_older(version, row["minimum"] or ""),
        "update_available": is_older(version, row["latest"] or ""),
    }


def flags_for(request: Any) -> tuple[dict[str, bool], Any]:
    """The flags for the request's person and — if they can open it — its organisation."""
    from numo9.platform.flags import active_flags
    from numo9.tenancy.access import can_access

    user = getattr(request, "user", None)
    signed_in = user is not None and getattr(user, "is_authenticated", False)
    organisation = getattr(request, "organisation", None)
    if organisation is not None and not (signed_in and can_access(user, organisation)):
        organisation = None
    view = SimpleNamespace(
        user=user,
        organisation=organisation,
        acting_practice=getattr(request, "acting_practice", None) if organisation else None,
    )
    return active_flags(view), organisation


def app_config(request: Any) -> dict[str, Any]:
    table = versions()
    flags, organisation = flags_for(request)
    return {
        "versions": table,
        "client": client_status(request.headers.get("X-Client"), table),
        "flags": flags,
        "organisation": str(organisation.public_id) if organisation is not None else None,
        "urls": {
            "support": str(settings.NUMO9_SUPPORT_URL),
            "privacy": str(settings.NUMO9_PRIVACY_URL),
            "terms": str(settings.NUMO9_TERMS_URL),
            "status": str(settings.NUMO9_STATUS_URL),
        },
    }
