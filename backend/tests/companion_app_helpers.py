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
