"""Registration of companion apps (W-02-T06, ADR-0022).

One service behind both doors — Console › Companion apps (T17) and
``manage.py register_companion_app manifest.json``:

- ``register(manifest, actor=None, approve=False)`` — validates the manifest (``lint``: the JSON
  Schema, publisher = Numo9, then the scope validator of T07) and creates the app on first
  registration (status ``draft``) and a **draft** ``AppVersion`` holding the manifest snapshot.
  Registering the same version with the same manifest again returns it (idempotent); a different
  manifest under an existing version number is refused (a change is a new version). With
  ``approve`` the version is approved at once.
- ``approve(version, actor)`` — draft → approved: who and when, the app takes the manifest's
  texts, icon, founding flag, price and status (``available`` / ``planned`` / ``retired`` /
  ``draft``), its U-01 product and feature keys are linked (T05); an earlier approved version is
  retired with a 30-day deadline (installations move to the new one or are suspended, T13).
- ``set_status(app, status, actor)`` — the app's life cycle (available / planned / retired); the
  product follows.

A manifest whose publisher isn't Numo9 is refused everywhere with "Only Numo9-owned apps can be
registered." Every change is in the platform audit log (``PlatformAudited``).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .manifest import Manifest, ManifestInvalid, Problem, load, parse, validate
from .models import (
    RETIREMENT_WINDOW_DAYS,
    AppStatus,
    AppVersion,
    CompanionApp,
    VersionStatus,
)
from .products import link_product

VERSION_EXISTS = "companion_apps.version_exists"
NOT_DRAFT = "companion_apps.version_not_draft"

#: Further checks of a structurally valid manifest (T07 adds the scope validator).
LINTERS: list[Callable[[Manifest], list[Problem]]] = []

#: Called after a version is approved (T13: upgrade or re-consent of installations).
ON_APPROVED: list[Callable[[AppVersion], None]] = []


def lint(data: Any) -> list[Problem]:
    """Every problem of a manifest: structure first; the linters only for a valid structure."""
    problems = validate(data)
    if problems:
        return problems
    parsed = parse(data)
    found: list[Problem] = []
    for linter in LINTERS:
        found.extend(linter(parsed))
    return found


def checked(data: Any) -> Manifest:
    problems = lint(data)
    if problems:
        raise ManifestInvalid(problems)
    return parse(data)


def _apply(app: CompanionApp, manifest: Manifest) -> None:
    app.name = dict(manifest.name)
    app.description = dict(manifest.description)
    app.icon = manifest.icon
    app.included_in_founding = manifest.included_in_founding
    app.addon_price_monthly = manifest.addon_price_monthly


@transaction.atomic
def register(data: Any, *, actor: Any = None, approve: bool = False) -> AppVersion:
    manifest = checked(data)
    app = CompanionApp.objects.select_for_update().filter(key=manifest.key).first()
    if app is None:
        app = CompanionApp(key=manifest.key, status=AppStatus.DRAFT)
        _apply(app, manifest)
        app.save()
    raw = load(data)
    version = AppVersion.objects.filter(app=app, version=manifest.version).first()
    if version is not None:
        if version.manifest != raw:
            raise ManifestInvalid(
                [
                    Problem(
                        "version",
                        VERSION_EXISTS,
                        _("Version %(version)s is already registered: use a new version number.")
                        % {"version": manifest.version},
                    )
                ]
            )
    else:
        version = AppVersion(
            app=app,
            version=manifest.version,
            manifest=raw,
            scopes=list(manifest.scopes),
            events=list(manifest.events),
            created_by=actor if getattr(actor, "pk", None) else None,
        )
        version.save()
    if approve and version.status == VersionStatus.DRAFT:
        version = approve_version(version, actor=actor)
    return version


@transaction.atomic
def approve_version(version: AppVersion, *, actor: Any = None) -> AppVersion:
    version = AppVersion.objects.select_for_update().select_related("app").get(pk=version.pk)
    if version.status != VersionStatus.DRAFT:
        raise ManifestInvalid(
            [Problem("status", NOT_DRAFT, _("Only a draft version can be approved."))]
        )
    manifest = checked(version.manifest)  # the catalogue may have changed since registration
    now = timezone.now()
    app = version.app
    for earlier in app.versions.filter(status=VersionStatus.APPROVED).exclude(pk=version.pk):
        earlier.status = VersionStatus.RETIRED
        earlier.retired_at = now
        earlier.retire_deadline = now + timedelta(days=RETIREMENT_WINDOW_DAYS)
        earlier.save()
    version.status = VersionStatus.APPROVED
    version.approved_at = now
    version.approved_by = actor if getattr(actor, "pk", None) else None
    version.save()
    _apply(app, manifest)
    app.status = manifest.status
    app.save()
    link_product(app, manifest.feature_keys)
    for hook in ON_APPROVED:
        hook(version)
    return version


@transaction.atomic
def set_status(app: CompanionApp, status: str, *, actor: Any = None) -> CompanionApp:
    app = CompanionApp.objects.select_for_update().get(pk=app.pk)
    app.status = AppStatus(status)
    app.save()
    link_product(app)
    return app
