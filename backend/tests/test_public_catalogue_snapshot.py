"""Q-01-T07 — static fallback snapshot of the public catalogue (manage.py export_public_catalogue).

The website renders this snapshot (with "prices as of") when the live API is down; it must be the
API's own answer, in both languages.
"""

from __future__ import annotations

import datetime
import json
from io import StringIO
from pathlib import Path

import pytest
from django.core.cache import cache
from django.core.management import call_command
from rest_framework.test import APIClient

from numo9.catalogue.models import Product
from numo9.packages.models import Package, PackagePrice, PackageProduct, PackageStatus

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clear() -> None:
    cache.clear()


@pytest.fixture
def growth() -> Package:
    package = Package.objects.create(
        code="growth", name_i18n={"en-CA": "Growth", "fr-CA": "Croissance"}
    )
    PackageProduct.objects.create(package=package, product=Product.objects.get(code="payroll"))
    package.status = PackageStatus.ACTIVE
    package.save()
    PackagePrice.objects.create(
        package=package,
        interval="month",
        amount_cents=4900,
        effective_from=datetime.date(2026, 1, 1),
    )
    return package


def test_snapshot_holds_both_languages_as_the_api_answers(growth: Package, tmp_path: Path) -> None:
    out = tmp_path / "snapshot.json"
    call_command("export_public_catalogue", "--out", str(out), stderr=StringIO())
    snapshot = json.loads(out.read_text("utf-8"))
    assert snapshot["snapshot_version"] == 1 and snapshot["generated_at"]
    english = APIClient().get("/api/public/v1/catalogue/", HTTP_ACCEPT_LANGUAGE="en-CA").json()
    french = APIClient().get("/api/public/v1/catalogue/", HTTP_ACCEPT_LANGUAGE="fr-CA").json()
    for body in (snapshot["en"], snapshot["fr"], english, french):
        body.pop("generated_at")
    assert snapshot["en"] == english
    assert snapshot["fr"] == french
    assert snapshot["fr"]["packages"][0]["name"] == "Croissance"
    assert snapshot["en"]["packages"][0]["prices"]["month"]["amount_cents"] == 4900


def test_writes_to_stdout_without_out(growth: Package) -> None:
    stdout = StringIO()
    call_command("export_public_catalogue", stdout=stdout)
    assert json.loads(stdout.getvalue())["en"]["as_of"]
