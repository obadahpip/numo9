"""Shared helpers for the companion-app tests (W-02)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

MANIFESTS = Path(__file__).resolve().parents[1] / "numo9" / "companion_apps" / "manifests"


def manifest(source: str = "bank", /, **changes: Any) -> dict[str, Any]:
    """A shipped manifest (``numo9/companion_apps/manifests/<source>.json``) with ``changes``."""
    data: dict[str, Any] = json.loads((MANIFESTS / f"{source}.json").read_text(encoding="utf-8"))
    data = copy.deepcopy(data)
    data.update(changes)
    return data


def registry_app(key: str = "bank", version: str = "1.0.0", scopes: list[str] | None = None) -> Any:
    """A bare app with one approved version (no registration service)."""
    from django.utils import timezone

    from numo9.companion_apps.models import AppStatus, AppVersion, CompanionApp, VersionStatus

    app = CompanionApp.objects.filter(key=key).first() or CompanionApp.objects.create(
        key=key,
        name={"en": f"Numo9 {key.title()}", "fr": f"Numo9 {key.title()}"},
        description={"en": "x", "fr": "x"},
        status=AppStatus.AVAILABLE,
    )
    AppVersion.objects.create(
        app=app,
        version=version,
        manifest=manifest(key=key, version=version, product_key=f"app.{key}"),
        scopes=scopes if scopes is not None else ["accounting:read"],
        status=VersionStatus.APPROVED,
        approved_at=timezone.now(),
    )
    return app


def registered(source: str = "bank", **changes: Any) -> Any:
    """Register (and approve) a shipped manifest through the registration service."""
    from numo9.companion_apps.registry import register

    return register(manifest(source, **changes), approve=True)


def install_app(org: Any, user: Any, key: str = "bank") -> Any:
    from numo9.companion_apps.models import CompanionApp
    from numo9.companion_apps.services import install

    version = CompanionApp.objects.get(key=key).latest_approved()
    assert version is not None
    installation, _ = install(org, key, user=user, consent=list(version.scopes))
    return installation


def app_token(installation: Any, scope: str | None = None) -> str:
    """A client-credentials access token of the installation's OAuth client."""
    from django.test import Client

    data = {
        "grant_type": "client_credentials",
        "client_id": installation.oauth_application.client_id,
        "client_secret": installation.client_secret,
    }
    if scope:
        data["scope"] = scope
    response = Client().post("/oauth/token/", data)
    assert response.status_code == 200, response.content
    token: str = response.json()["access_token"]
    return token


def call(token: str, method: str, path: str, data: Any = None) -> Any:
    from django.test import Client

    browser = Client()
    send = getattr(browser, method.lower())
    kwargs: dict[str, Any] = {"headers": {"Authorization": f"Bearer {token}"}}
    if data is not None:
        kwargs.update(data=data, content_type="application/json")
    return send(path, **kwargs)
