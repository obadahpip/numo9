"""W-02-T27 — the "no third-party marketplace" guard (client decision 4, Phase 8 risk 5; CI step).

1. A publisher other than Numo9 can't be registered — by the manifest schema, the registration
   service, ``manage.py register_companion_app``, the console API, the model and the database.
2. No external listing exists: no backend route and no web-app route is a marketplace, an app
   store or a third-party listing; the organisation's catalogue only ever shows apps by Numo9 —
   no ratings, reviews, vendors or external links.
"""

from __future__ import annotations

import json
import re
from io import StringIO
from pathlib import Path

import pytest
from django.conf import settings
from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import Client

from numo9.companion_apps import presenter
from numo9.companion_apps.manifest import THIRD_PARTY, ManifestInvalid
from numo9.companion_apps.models import CompanionApp, RegistryError
from numo9.companion_apps.registry import lint, register
from numo9.companion_apps.seed import seed
from numo9.tenancy.sweep import iter_endpoints
from tests.companion_app_helpers import manifest
from tests.public_api_helpers import org_and_owner
from tests.test_platform_guard import platform_user

pytestmark = pytest.mark.django_db

LISTING = re.compile(
    r"market-?place|app-?store|app[_-]?market|third[_-]?party|vendors?|partner[_-]?apps|"
    r"listings?|integrations?/directory",
    re.IGNORECASE,
)
REPO = Path(settings.BASE_DIR).parent
THIRD_PARTY_PUBLISHERS = ["acme", "xero", "Numo9 Partner", "numo9-community", ""]


@pytest.mark.parametrize("publisher", THIRD_PARTY_PUBLISHERS)
def test_no_third_party_publisher_can_be_registered_anywhere(
    publisher: str, tmp_path: Path
) -> None:
    data = manifest(publisher=publisher)
    assert lint(data)[0].code == THIRD_PARTY
    with pytest.raises(ManifestInvalid):
        register(data, approve=True)
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="Only Numo9-owned apps can be registered"):
        call_command("register_companion_app", str(path), stdout=StringIO())
    staff = platform_user(f"owner-{len(publisher)}@numo9.ca")
    refused = staff.post(
        "/api/v1/platform/companion-apps", {"manifest": data}, content_type="application/json"
    )
    assert refused.status_code == 400
    assert refused.json()["problems"][0]["code"] == THIRD_PARTY
    assert not CompanionApp.objects.exists()


def test_model_and_database_refuse_another_publisher() -> None:
    seed()
    app = CompanionApp.objects.get(key="bank")
    app.publisher = "acme"
    with pytest.raises(RegistryError):
        app.save()
    with pytest.raises(IntegrityError), transaction.atomic():
        CompanionApp.objects.filter(pk=app.pk).update(publisher="acme")
    assert set(CompanionApp.objects.values_list("publisher", flat=True)) == {"numo9"}


def test_no_backend_route_is_an_external_listing() -> None:
    offenders = [e.display for e in iter_endpoints() if LISTING.search(e.route)]
    assert offenders == []


def test_no_web_app_route_is_an_external_listing() -> None:
    app_dir = REPO / "frontend" / "src" / "app"
    offenders = [
        str(path.relative_to(app_dir))
        for path in app_dir.rglob("page.tsx")
        if LISTING.search(str(path.relative_to(app_dir)))
    ]
    assert offenders == []


def test_the_catalogue_shows_only_numo9_apps_without_marketplace_fields() -> None:
    seed()
    org, owner = org_and_owner()
    browser = Client()
    browser.force_login(owner)
    tiles = browser.get(f"/api/v1/o/{org.public_id}/apps").json()["apps"]
    assert {t["key"] for t in tiles} == {"bank", "receipts", "commerce"}
    assert {t["publisher"] for t in tiles} == {"Numo9"}
    forbidden = {"rating", "ratings", "reviews", "vendor", "developer", "install_count", "url"}
    assert all(forbidden.isdisjoint(tile) for tile in tiles)
    detail = browser.get(f"/api/v1/o/{org.public_id}/apps/bank").json()
    assert forbidden.isdisjoint(detail) and detail["publisher"] == "Numo9"
    assert presenter.INSTALLED == "installed"


def test_app_screens_link_to_no_external_store() -> None:
    sources = [
        *(REPO / "frontend" / "src" / "companion-apps").glob("*.tsx"),
        *(REPO / "frontend" / "src" / "console" / "companion-apps").glob("*.tsx"),
    ]
    assert sources
    external = re.compile(r"https?://(?!(?:[\w-]+\.)?numo9\.ca)", re.IGNORECASE)
    offenders = [
        str(path.name)
        for path in sources
        if not path.name.endswith(".test.tsx") and external.search(path.read_text("utf-8"))
    ]
    assert offenders == []
