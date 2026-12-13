"""Companion apps as U-01 products (W-02-T05, ADR-0022).

Every app is sold as the catalogue product ``app.<key>`` (kind ``companion``); its feature keys
(``app.<key>.<area>.<action>``) come from the manifest's ``feature_keys``:

- ``link_product(app, feature_keys)`` creates or finds the product and the feature keys and keeps
  the product's status in step with the app's: ``available`` → ``active`` (entitled when the
  package includes it, an override grants it, founding covers it, or an add-on installation is
  active), ``draft`` / ``planned`` → ``planned`` (never entitled), ``retired`` → ``retired``;
- ``installed_addons(organisation, now)`` — the engine's add-on provider: the products of the
  organisation's add-on installations that are not uninstalled;
- ``not_in_founding()`` — the engine's founding exclusion: products of apps not marked
  ``included_in_founding`` (U-08 "all products" covers companion apps only when marked).

Registered with ``numo9.entitlements.providers`` when the app loads; installation and app changes
invalidate the entitlement cache (``connect_signals``).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from django.db.models.signals import post_delete, post_save

from numo9.catalogue.models import FeatureKey, Product, ProductKind, ProductStatus

from .models import AppStatus, Billing, CompanionApp, InstallStatus

PRODUCT_STATUS = {
    AppStatus.AVAILABLE: ProductStatus.ACTIVE,
    AppStatus.DRAFT: ProductStatus.PLANNED,
    AppStatus.PLANNED: ProductStatus.PLANNED,
    AppStatus.RETIRED: ProductStatus.RETIRED,
}


def link_product(app: CompanionApp, feature_keys: Iterable[str] = ()) -> Product:
    """The app's product (created when missing), its status synced, its feature keys present."""
    product = Product.objects.filter(code=app.product_code).first()
    wanted = PRODUCT_STATUS[AppStatus(app.status)]
    if product is None:
        product = Product(
            code=app.product_code, kind=ProductKind.COMPANION, status=wanted, sort=100 + app.sort
        )
        product.save()
    elif product.status != wanted:
        product.status = wanted
        product.save()
    for key in sorted(set(feature_keys)):
        if not FeatureKey.objects.filter(key=key).exists():
            FeatureKey(key=key, product=product).save()
    if app.product_id != product.pk:
        app.product = product
        app.save()
    return product


def installed_addons(organisation: Any, now: datetime) -> set[str]:
    from .models import AppInstallation

    rows = AppInstallation._base_manager.filter(
        organisation_id=organisation.pk,
        billing=Billing.ADDON,
        deleted_at__isnull=True,
    ).exclude(status=InstallStatus.UNINSTALLED)
    return {f"app.{key}" for key in rows.values_list("app__key", flat=True)}


def not_in_founding() -> set[str]:
    return {
        f"app.{key}"
        for key in CompanionApp.objects.filter(included_in_founding=False).values_list(
            "key", flat=True
        )
    }


def _installation_changed(sender: Any, instance: Any, **kwargs: Any) -> None:
    if kwargs.get("raw"):
        return
    from numo9.entitlements.cache import bump_organisation

    bump_organisation(str(instance.organisation.public_id))


def _app_changed(sender: Any, instance: Any, **kwargs: Any) -> None:
    if not kwargs.get("raw"):
        from numo9.entitlements.cache import bump_global

        bump_global()


def connect_signals() -> None:
    from numo9.entitlements.providers import register_addons, register_founding_exclusion

    from .models import AppInstallation

    register_addons(installed_addons)
    register_founding_exclusion(not_in_founding)
    for name, signal in (("save", post_save), ("delete", post_delete)):
        signal.connect(
            _installation_changed, sender=AppInstallation, dispatch_uid=f"apps_install_{name}"
        )
        signal.connect(_app_changed, sender=CompanionApp, dispatch_uid=f"apps_app_{name}")
