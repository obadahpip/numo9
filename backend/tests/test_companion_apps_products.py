"""W-02-T05 — a companion app is a U-01 product (``app.<key>``) with feature keys; the founding
rule covers it only when marked.

Acceptance: the entitlement engine resolves the app product for an organisation whose package
includes it; founding organisations get it only for apps ``included_in_founding``; an add-on
installation entitles it; a planned app is never entitled."""

from __future__ import annotations

from typing import Any

import pytest

from numo9.catalogue.models import FeatureKey, Product, ProductKind, ProductStatus
from numo9.companion_apps.models import (
    AppInstallation,
    AppStatus,
    Billing,
    CompanionApp,
    InstallStatus,
)
from numo9.companion_apps.products import link_product
from numo9.entitlements.cache import entitlements_for
from numo9.entitlements.engine import resolve_entitlements
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.companion_app_helpers import registry_app
from tests.entitlement_helpers import package, subscribe

pytestmark = pytest.mark.django_db
KEYS = ["app.bank.statements.read", "app.bank.statements.write"]


def available_bank(**fields: Any) -> CompanionApp:
    app = registry_app("bank")
    for name, value in fields.items():
        setattr(app, name, value)
    app.status = AppStatus.AVAILABLE
    app.save()
    link_product(app, KEYS)
    return app  # type: ignore[no-any-return]


def test_link_product_creates_the_companion_product_and_keys() -> None:
    app = available_bank()
    product = Product.objects.get(code="app.bank")
    assert (product.kind, product.status) == (ProductKind.COMPANION, ProductStatus.ACTIVE)
    assert app.product == product
    assert sorted(FeatureKey.objects.filter(product=product).values_list("key", flat=True)) == KEYS
    app.status = AppStatus.PLANNED
    app.save()
    link_product(app)
    assert Product.objects.get(code="app.bank").status == ProductStatus.PLANNED


def test_package_with_the_app_product_entitles_it() -> None:
    available_bank()
    org = Organisation.objects.create(name="Maple")
    subscribe(org, package("growth", ["accounting", "app.bank"]))
    answer = resolve_entitlements(org)
    assert "app.bank" in answer.products
    assert set(KEYS) <= answer.features


def test_founding_covers_only_marked_apps() -> None:
    available_bank(included_in_founding=True)
    org = Organisation.objects.create(name="Founding Co")
    subscribe(org, package("starter", ["accounting"]), founding=True)
    assert "app.bank" in resolve_entitlements(org).products
    app = CompanionApp.objects.get(key="bank")
    app.included_in_founding = False
    app.save()
    assert "app.bank" not in resolve_entitlements(org).products
    assert "app.bank" not in entitlements_for(org).products  # the change bumped the cache


def test_addon_installation_entitles_until_uninstalled() -> None:
    app = available_bank(addon_price_monthly="0.00")
    org = Organisation.objects.create(name="Maple")
    subscribe(org, package("starter", ["accounting"]))
    assert "app.bank" not in entitlements_for(org).products
    with org_context(org):
        row = AppInstallation(
            organisation=org, app=app, app_version=app.latest_approved(), billing=Billing.ADDON
        )
        row.save()
    assert "app.bank" in entitlements_for(org).products
    with org_context(org):
        row.status = InstallStatus.UNINSTALLED
        row.save()
    assert "app.bank" not in entitlements_for(org).products


def test_planned_app_is_never_entitled() -> None:
    app = registry_app("commerce")
    app.status = AppStatus.PLANNED
    app.save()
    link_product(app)
    org = Organisation.objects.create(name="Founding Co")
    subscribe(org, package("starter", ["accounting"]), founding=True)
    assert "app.commerce" not in resolve_entitlements(org).products
