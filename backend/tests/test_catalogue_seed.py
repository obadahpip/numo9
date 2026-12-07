"""Catalogue seed (U-01-T04): 7 products (+ planned companion apps) and the Phase 0–1 keys;
idempotent — running the seed twice leaves the same rows."""

from __future__ import annotations

import importlib
from typing import Any

import pytest
from django.apps import apps

from numo9.catalogue.models import FeatureKey, Product, split_key

pytestmark = pytest.mark.django_db

seed_migration = importlib.import_module("numo9.catalogue.migrations.0003_seed_catalogue")

PRODUCTS = ["accounting", "tax", "payroll", "inventory", "finance", "practice", "portal"]
COMPANIONS = ["app.commerce", "app.bank", "app.receipts"]


def snapshot() -> tuple[list[Any], list[Any]]:
    products = list(
        Product.objects.order_by("code").values_list(
            "id", "public_id", "code", "name_i18n_key", "kind", "status", "sort"
        )
    )
    keys = list(
        FeatureKey.objects.order_by("key").values_list(
            "id",
            "public_id",
            "key",
            "product__code",
            "description_i18n_key",
            "is_read_only",
            "sort",
        )
    )
    return products, keys


def test_seven_products_and_planned_companion_apps() -> None:
    main_and_free = Product.objects.exclude(kind="companion")
    assert list(main_and_free.values_list("code", flat=True)) == PRODUCTS
    assert dict(main_and_free.values_list("code", "kind")) == {
        **dict.fromkeys(PRODUCTS[:5], "main"),
        "practice": "free_set",
        "portal": "free_set",
    }
    assert set(main_and_free.values_list("status", flat=True)) == {"active"}
    companions = Product.objects.filter(kind="companion")
    assert list(companions.values_list("code", flat=True)) == COMPANIONS
    assert set(companions.values_list("status", flat=True)) == {"planned"}


def test_phase_0_1_keys_are_seeded_and_well_formed() -> None:
    keys = list(FeatureKey.objects.select_related("product"))
    prefixes = {k.product.code for k in keys}
    # Phase 2 adds the items keys (catalogue 0004, H-01-T10): accounting.items_basic, inventory;
    # and the loan register's (catalogue 0005, FN-01-T11): finance.loans; timesheets (catalogue
    # 0006, J-02-T07): accounting.project_time; fixed assets (catalogue 0007, I-01-T14):
    # accounting.fixed_assets; budgets (catalogue 0008, K-04-T05): accounting.budgets; the CCA
    # claim (catalogue 0009, I-03-T19): tax.cca; sheets (catalogue 0011, L-01-T13):
    # accounting.sheets; credit terms (catalogue 0012, FN-04-T11):
    # finance.credit_terms; the EOQ engine (catalogue 0013, H-11-T11): inventory.eoq; the GIFI
    # export (catalogue 0014, G-07-T08): tax.gifi. Phase 3: the payroll constants (catalogue 0015,
    # N-01-T06): payroll.core; finance reports (catalogue 0016, FN-05-T11): finance.reports.
    # Margins & pricing (catalogue 0017, H-12-T10): inventory.pricing.
    # The HR worker master (catalogue 0018, M-01-T10): payroll.hr_core.
    # The corporate tax computation (catalogue 0019, G-08-T14): tax.corporate.
    # Running payroll — approve and post pay runs (catalogue 0020, N-02-T18): payroll.core.write.
    # HR documents & letters (catalogue 0021, M-05-T05): payroll.hr_documents.
    # Leave (catalogue 0022, M-03-T10): payroll.hr_leave.
    # Worker classification (catalogue 0023, N-11-T08): payroll.classification.
    # Year-end slips (catalogue 0024, N-08-T20): payroll.yearend.
    # Practice service catalogue (catalogue 0026, O-01-T06): practice.services.
    # Practice service catalogue (catalogue 0025, O-01-T06): practice.services.
    # Practice engagements (catalogue 0027, O-02-T11): practice.engagements.
    # Practice document requests (catalogue 0029, O-03-T07): practice.requests.
    # Practice deadlines (catalogue 0030, O-04-T12): practice.deadlines.
    # Practice tasks (catalogue 0031, O-06-T07): practice.tasks.
    # Client portal (catalogue 0032, O-05-T02): portal.home, portal.messages, portal.approvals.
    assert prefixes == {
        "accounting",
        "tax",
        "practice",
        "portal",
        "inventory",
        "finance",
        "payroll",
    }
    for feature in keys:
        product, _area, action = split_key(feature.key)
        assert product == feature.product.code
        assert feature.is_read_only is (action == "read")
        assert feature.description_i18n_key == f"catalogue.feature.{feature.key}"
    seeded = {k.key for k in keys}
    # gap 51: projects, expense claims and document capture are in Accounting, not add-ons.
    assert {
        "accounting.projects.write",
        "accounting.project_time.approve",
        "accounting.fixed_assets.write",
        "accounting.budgets.write",
        "accounting.expense_claims.write",
        "accounting.documents.write",
        "accounting.invoice_reminders.write",
        "accounting.journals.approve",
        "tax.returns.approve",
        "tax.cca.write",
        "tax.gifi.write",
        "payroll.core.read",
    } <= seeded
    # Tax payments (catalogue 0025, P-06-T15 / G-09): tax.payments.
    assert len(seeded) == len(keys) == 120


def test_seed_is_idempotent() -> None:
    before = snapshot()
    seed_migration.seed(apps)
    seed_migration.seed(apps)
    assert snapshot() == before


def test_seed_restores_changed_rows_without_duplicates() -> None:
    Product.objects.filter(code="tax").update(sort=999)
    FeatureKey.objects.filter(key="tax.codes.read").delete()
    seed_migration.seed(apps)
    assert Product.objects.get(code="tax").sort == 20
    assert FeatureKey.objects.filter(key="tax.codes.read").count() == 1
    assert Product.objects.count() == 10


def test_after_migrate_missing_rows_come_back_and_changes_stay() -> None:
    from numo9.catalogue.apps import _seed_after_migrate

    Product.objects.filter(code="finance").update(status="retired")
    FeatureKey.objects.filter(key="portal.requests.write").delete()
    _seed_after_migrate(apps.get_app_config("catalogue"))
    assert Product.objects.get(code="finance").status == "retired"  # the owner's change stays
    assert FeatureKey.objects.filter(key="portal.requests.write").exists()
