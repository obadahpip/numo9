"""Provider credentials and webhook secrets (P-06-T18) — the one module that reads them in clear.

Credentials are **platform-level** (ADR-0017): a ``ProviderAccount`` per provider key with its
``credentials`` (JSON) and ``webhook_secret`` stored encrypted (S-03 ``EncryptedField``), or — for
deployments configured by environment — the ``NUMO9_TAXPAY_*`` settings. The account wins when it
is active. Nothing here logs, prints or puts a value into an exception (``.semgrep/
numo9-taxproviders.yml``, mirrored by ``tests/test_taxproviders_security.py``).
"""

from __future__ import annotations

import json
from typing import Any

from django.conf import settings


def account(provider_key: str) -> Any:
    from .models import ProviderAccount

    return ProviderAccount.objects.filter(provider_key=provider_key, active=True).first()


def credentials(provider_key: str) -> dict[str, Any]:
    """The provider's credentials as a dict ({} when none)."""
    row = account(provider_key)
    if row is None or not row.credentials:
        return {}
    try:
        data = json.loads(row.credentials)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def webhook_secret(provider_key: str) -> str:
    row = account(provider_key)
    if row is not None and row.webhook_secret:
        return str(row.webhook_secret)
    return str(getattr(settings, f"NUMO9_TAXPAY_WEBHOOK_SECRET_{provider_key.upper()}", "") or "")


def base_url(provider_key: str, setting: str = "") -> str:
    row = account(provider_key)
    if row is not None and row.base_url:
        return str(row.base_url)
    return str(getattr(settings, setting, "") or "") if setting else ""
