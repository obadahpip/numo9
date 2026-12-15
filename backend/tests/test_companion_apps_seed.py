"""W-02-T25 — seeding the registry: three records (Numo9 Bank available, Numo9 Receipts
first-party mobile, Numo9 Commerce planned), idempotent."""

from __future__ import annotations

from io import StringIO

import pytest
from django.core.management import call_command

from numo9.catalogue.models import Product, ProductStatus
from numo9.companion_apps.models import AppStatus, AppVersion, CompanionApp, VersionStatus
from numo9.companion_apps.registry import lint
from numo9.companion_apps.seed import MANIFESTS, SEED

pytestmark = pytest.mark.django_db


def test_shipped_manifests_pass_lint() -> None:
    for name in SEED:
        assert lint((MANIFESTS / f"{name}.json").read_bytes()) == [], name


def test_seed_creates_the_three_apps_once() -> None:
    for _ in range(2):
        call_command("seed_companion_apps", stdout=StringIO())
    apps = {app.key: app for app in CompanionApp.objects.all()}
    assert set(apps) == {"bank", "receipts", "commerce"}
    assert apps["bank"].status == AppStatus.AVAILABLE
    assert apps["receipts"].status == AppStatus.AVAILABLE
    assert apps["commerce"].status == AppStatus.PLANNED
    assert AppVersion.objects.count() == 3
    assert set(AppVersion.objects.values_list("status", flat=True)) == {VersionStatus.APPROVED}
    assert Product.objects.get(code="app.commerce").status == ProductStatus.PLANNED
    assert Product.objects.get(code="app.bank").status == ProductStatus.ACTIVE
    receipts = AppVersion.objects.get(app__key="receipts").manifest
    assert receipts["platforms"] == ["ios", "android"]
