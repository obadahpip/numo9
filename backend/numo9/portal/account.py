"""The portal's subscription & package panel (O-05-T09; gap 41 "package visible").

``account(organisation)`` — everything comes from the services that decide it, so the panel
**equals the U-03 resolution**:

- ``entitlements`` — ``entitlements.presenter.entitlements_data`` (U-03): mode (full / read-only),
  reason, package code and name, status, products and read-only products, founding, trial days
  left and trial end, grace end;
- ``subscription`` / ``pending_change`` / ``invoices`` — the U-04 billing overview
  (``billing.overview``): interval, price, renewal (``current_period_end``), cancellation at period
  end, payment method type, the next scheduled package change and the Numo9 invoices with their
  PDF / page links;
- ``founding`` — the U-08 slot number when the organisation is a founding member;
- ``matrix`` — every active product (main products and the free sets) with ``included`` /
  ``read_only`` (from the same entitlements) and each feature key with ``included`` — the key is
  in the resolved features — and its description;
- ``compare_href`` — the public package comparison.
"""

from __future__ import annotations

from typing import Any

from numo9.catalogue.models import FeatureKey, Product, ProductKind, ProductStatus
from numo9.catalogue.texts import product_name, text_for
from numo9.tenancy.context import org_context

COMPARE_HREF = "/pricing"


def matrix(state: dict[str, Any]) -> list[dict[str, Any]]:
    products = set(state["products"])
    read_products = set(state["read_products"])
    features = set(state["features"])
    rows: list[dict[str, Any]] = []
    shown = Product.objects.filter(
        status=ProductStatus.ACTIVE, kind__in=(ProductKind.MAIN, ProductKind.FREE_SET)
    ).order_by("sort", "code")
    keys = FeatureKey.objects.filter(product__in=shown).order_by("sort", "key")
    by_product: dict[int, list[FeatureKey]] = {}
    for key in keys:
        by_product.setdefault(key.product_id, []).append(key)
    for product in shown:
        rows.append(
            {
                "code": product.code,
                "name": product_name(product.code),
                "kind": product.kind,
                "included": product.code in products,
                "read_only": product.code in read_products and product.code not in products,
                "packages": state["packages_by_product"].get(product.code, []),
                "features": [
                    {
                        "key": key.key,
                        "description": text_for(key.description_i18n_key, key.key),
                        "included": key.key in features,
                    }
                    for key in by_product.get(product.pk, [])
                ],
            }
        )
    return rows


def account(organisation: Any) -> dict[str, Any]:
    from numo9.billing.overview import overview
    from numo9.entitlements.presenter import entitlements_data
    from numo9.founding.services import founding_slot_of

    state = entitlements_data(organisation)
    billing = overview(organisation)
    with org_context(organisation):
        slot = founding_slot_of(organisation) if state["founding"] else None
    keep = (
        "mode",
        "reason",
        "since",
        "package",
        "package_name",
        "status",
        "founding",
        "products",
        "read_products",
        "trial_ends_at",
        "trial_days_left",
        "grace_until",
    )
    return {
        "entitlements": {name: state.get(name) for name in keep},
        "product_names": state["product_names"],
        "subscription": billing["subscription"],
        "pending_change": billing["pending_change"],
        "invoices": billing["invoices"],
        "billing_available": billing["billing_available"],
        "founding": {"slot": slot.slot_no} if slot is not None else None,
        "matrix": matrix(state),
        "compare_href": COMPARE_HREF,
    }
