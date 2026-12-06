"""Webhook endpoints of the public API (W-01-T22 …, ADR-0019 § Webhooks).

T22 — endpoint rules:

- ``check_url(url)`` — HTTPS only (a plain ``http://`` address is refused: payloads and
  signatures must not travel in clear); no credentials in the URL; host names that resolve
  inside our network (``localhost``, ``*.local``, ``*.internal``, single-label names) and literal
  loopback, private, link-local, multicast or reserved IP addresses are refused (SSRF), unless
  ``NUMO9_WEBHOOKS_ALLOW_PRIVATE`` is on (development only). The delivery worker checks the
  resolved address again before each request (T23).
- ``new_secret()`` — ``whsec_`` + 32 random bytes (base64url): shown in Settings › Developers,
  stored encrypted.
- ``create_endpoint(...)`` — validates and saves an endpoint with a fresh secret.
"""

from __future__ import annotations

import ipaddress
import secrets
from typing import Any
from urllib.parse import urlsplit

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

SECRET_PREFIX = "whsec_"  # noqa: S105 — a public marker, not a secret
INTERNAL_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home.arpa", ".svc")


def allow_private() -> bool:
    return bool(getattr(settings, "NUMO9_WEBHOOKS_ALLOW_PRIVATE", False))


def _refused(message: Any, code: str) -> ValidationError:
    return ValidationError(message, code=code)


def private_ip(value: str) -> bool:
    """True for loopback, private, link-local, multicast, reserved and unspecified addresses."""
    try:
        ip = ipaddress.ip_address(value.strip("[]"))
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def check_url(url: str) -> ValidationError | None:
    """The reason ``url`` can't receive webhooks, or None (module docstring)."""
    parts = urlsplit((url or "").strip())
    if parts.scheme != "https":
        return _refused(
            _("Use an HTTPS address (https://…): webhooks are never sent over plain HTTP."),
            "public_api.webhook.not_https",
        )
    host = (parts.hostname or "").lower()
    if not host:
        return _refused(_("Enter the full address, with its host name."), "public_api.webhook.host")
    if parts.username or parts.password:
        return _refused(
            _("Don't put a user name or password in the address: verify the signature instead."),
            "public_api.webhook.credentials",
        )
    if allow_private():
        return None
    internal = (
        host == "localhost"
        or host.endswith(INTERNAL_SUFFIXES)
        or ("." not in host and ":" not in host)
        or private_ip(host)
    )
    if internal:
        return _refused(
            _("This address is inside a private network. Use a public HTTPS address."),
            "public_api.webhook.private",
        )
    return None


def new_secret() -> str:
    return SECRET_PREFIX + secrets.token_urlsafe(32)


def create_endpoint(
    organisation: Any,
    *,
    url: str,
    events: list[str],
    description: str = "",
    created_by: Any = None,
) -> Any:
    """Save a new endpoint with a fresh signing secret (validation: the model's ``clean``)."""
    from numo9.tenancy.context import org_context

    from .models import WebhookEndpoint

    with org_context(organisation):
        endpoint = WebhookEndpoint(
            organisation=organisation,
            url=url.strip(),
            events=list(events),
            description=" ".join((description or "").split()),
            secret=new_secret(),
            created_by=created_by,
        )
        endpoint.save()
        return endpoint
