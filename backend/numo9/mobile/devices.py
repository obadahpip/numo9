"""Devices the app is signed in on (Y-01-T14): register, list, revoke, and their place in the
web app's session list (A-02-T07).

- ``register(user, data, token)`` — idempotent per ``(person, device_id)``: the first call creates
  the device, later calls update its model, versions and push token (and mark it seen). Called
  with the app's access token, it binds the device to that sign-in (the token's refresh-token
  family); a new sign-in on the same installation replaces the previous one, whose tokens are
  revoked. A push token is only ever on one device: the same token on another row (the phone
  changed hands, the app was reinstalled) is removed there.
- ``revoke(device)`` — signs the device out: ``revoked_at`` set and every token of its sign-in
  revoked (``RefreshToken.revoke_family``), so the app's next call is 401 and its refresh fails.
  The same happens when the person ends the device's row in the web app's session list
  (``SessionsView``): app rows carry **negative ids** there (``-pk``), so the list keeps allauth's
  integer ids and the existing "Sign out" / "Sign out other sessions" buttons cover the app too.
- ``seen(token, ip)`` — the device of an access token, marked seen at most once a minute.

Registration and revocation are platform audit events (no organisation):
``mobile.device.registered`` / ``mobile.device.revoked``.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.core.cache import cache
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from .models import PLATFORM_NAMES, MobileDevice

SEEN_EVERY = timedelta(minutes=1)
_SEEN_KEY = "numo9:mobile:seen:{}"
#: Fields of the app's registration body that update the device.
FIELDS = ("platform", "device_model", "os_version", "app_version")


def family_of(token: Any) -> Any:
    """The refresh-token family of an access token (None: no refresh token, e.g. revoked)."""
    from oauth2_provider.models import get_refresh_token_model

    return (
        get_refresh_token_model()
        .objects.filter(access_token=token)
        .values_list("token_family", flat=True)
        .first()
    )


def active(user: Any) -> QuerySet[MobileDevice]:
    return MobileDevice.objects.filter(user=user, revoked_at__isnull=True)


def _audit(action: str, device: MobileDevice, actor: Any, changes: dict[str, Any]) -> None:
    from numo9.audit.service import record

    record(action, organisation=None, obj=device, actor=actor, changes=changes)


def register(user: Any, data: dict[str, Any], token: Any = None) -> tuple[MobileDevice, bool]:
    """Create or update the person's device ``data["device_id"]``; returns (device, created)."""
    family = family_of(token) if token is not None else None
    now = timezone.now()
    with transaction.atomic():
        device = (
            MobileDevice.objects.select_for_update()
            .filter(user=user, device_id=data["device_id"])
            .first()
        )
        created = device is None
        if device is None:
            device = MobileDevice(user=user, device_id=data["device_id"])
        was_revoked = not created and device.revoked_at is not None
        for name in FIELDS:
            if name in data:
                setattr(device, name, data[name] or "")
        if "push_token" in data:
            new_token = data["push_token"] or ""
            if new_token != device.push_token:
                device.push_token_revoked_at = None
            device.push_token = new_token
        if family is not None and family != device.token_family:
            if device.token_family is not None and device.revoked_at is None:
                _revoke_family(device.token_family)  # one sign-in per installation
            device.token_family = family
        device.revoked_at = None
        device.last_seen_at = now
        device.save()
        if device.push_token:
            MobileDevice.objects.filter(push_token=device.push_token).exclude(pk=device.pk).update(
                push_token="", updated_at=now
            )
        if created or was_revoked:
            _audit(
                "mobile.device.registered",
                device,
                user,
                {"device": [None, device.name], "platform": [None, device.platform]},
            )
    cache.delete(_SEEN_KEY.format(getattr(token, "pk", "")))
    return device, created


def _revoke_family(family: Any) -> None:
    from oauth2_provider.models import get_refresh_token_model

    get_refresh_token_model().revoke_family(family)


def revoke(device: MobileDevice, actor: Any = None) -> MobileDevice:
    """Sign the device out (module docstring); revoking it again changes nothing."""
    with transaction.atomic():
        if device.revoked_at is None:
            device.revoked_at = timezone.now()
            device.save(update_fields=["revoked_at", "updated_at"])
            _audit(
                "mobile.device.revoked", device, actor, {"revoked_at": [None, device.revoked_at]}
            )
        if device.token_family is not None:
            _revoke_family(device.token_family)
    return device


def seen(token: Any, ip: str | None) -> str | None:
    """Public id of the access token's device (None: no device registered for this sign-in);
    its last-seen time and address are refreshed at most once a minute."""
    key = _SEEN_KEY.format(token.pk)
    cached = cache.get(key)
    if cached is not None:
        return str(cached) or None
    family = family_of(token)
    device = (
        active(token.user).filter(token_family=family).only("pk", "public_id").first()
        if family is not None
        else None
    )
    if device is not None:
        MobileDevice.objects.filter(pk=device.pk).update(last_seen_at=timezone.now(), last_ip=ip)
    public_id = str(device.public_id) if device is not None else ""
    cache.set(key, public_id, timeout=int(SEEN_EVERY.total_seconds()))
    return public_id or None


# ---- the web app's session list (A-02-T07) -----------------------------------------------------


def session_rows(user: Any) -> list[dict[str, Any]]:
    """The person's signed-in app devices as rows of allauth's session list."""
    rows = []
    for device in active(user):
        system = f"{PLATFORM_NAMES.get(device.platform, device.platform)} {device.os_version}"
        rows.append(
            {
                "id": -device.pk,
                "kind": "mobile",
                "device": device.name,
                "device_id": str(device.public_id),
                "ip": device.last_ip or "",
                "user_agent": f"Numo9 {device.app_version} · {system.strip()}",
                "created_at": device.created_at.timestamp(),
                "last_seen_at": device.last_seen_at.timestamp(),
                "is_current": False,
            }
        )
    return rows


def is_device_row(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value < 0


def revoke_rows(user: Any, ids: list[int]) -> int:
    """End the app rows ``ids`` (negative) of ``user``'s session list; others' are ignored."""
    devices = list(active(user).filter(pk__in=[-value for value in ids]))
    for device in devices:
        revoke(device, actor=user)
    return len(devices)
