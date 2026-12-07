from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate


class CatalogueConfig(AppConfig):
    """Product catalogue and feature keys (U-01)."""

    name = "numo9.catalogue"
    label = "catalogue"
    verbose_name = "Product catalogue"

    def ready(self) -> None:
        # Seeded products and keys exist after every migrate and flush (test databases are
        # flushed between transactional tests): missing rows are created, changed ones kept.
        post_migrate.connect(_seed_after_migrate, sender=self)


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    import importlib

    from django.apps import apps as global_apps

    # The migration state's (historical) models, like the data migration itself: seeding is not
    # an audited change (U-01-T14 audits changes made to the catalogue afterwards). Later phases'
    # keys (0004 items, H-01; 0005 finance loans, FN-01; 0006 project time, J-02; 0007 fixed assets,
    # I-01; 0008 budgets, K-04; 0009 the CCA claim, I-03; 0010 inventory analytics, H-09; 0011
    # sheets, L-01; 0012 finance credit terms, FN-04; 0013 the EOQ engine, H-11; 0014 GIFI export,
    # G-07; 0015 payroll core, N-01; 0016 finance reports, FN-05; 0017 inventory pricing, H-12; 0018
    # HR core, M-01; 0019 corporate tax, G-08; 0020 payroll core write, N-02; 0021 HR documents,
    # M-05; 0022 leave, M-03; 0023 worker classification, N-11; 0024 year-end, N-08; 0025 tax
    # payments, P-06 / G-09; 0026 practice services, O-01; 0027 practice engagements, O-02; 0028
    # online payments, P-01; 0029 practice document requests, O-03; 0030 practice deadlines, O-04;
    # 0031 practice tasks, O-06; 0032 client portal, O-05) are re-seeded the same way.
    for module in (
        "0003_seed_catalogue",
        "0004_items_feature_keys",
        "0005_finance_feature_keys",
        "0006_project_time_feature_keys",
        "0007_fixed_assets_feature_keys",
        "0008_budgets_feature_keys",
        "0009_tax_cca_feature_keys",
        "0010_inventory_analytics_feature_keys",
        "0011_sheets_feature_keys",
        "0012_finance_credit_terms_feature_keys",
        "0013_inventory_eoq_feature_keys",
        "0014_tax_gifi_feature_keys",
        "0015_payroll_core_feature_keys",
        "0016_finance_reports_feature_keys",
        "0017_inventory_pricing_feature_keys",
        "0018_hr_core_feature_keys",
        "0019_tax_corporate_feature_keys",
        "0020_payroll_core_write_feature_key",
        "0021_hr_documents_feature_keys",
        "0022_hr_leave_feature_keys",
        "0023_payroll_classification_feature_keys",
        "0024_payroll_yearend_feature_keys",
        "0025_tax_payments_feature_keys",
        "0026_practice_services_feature_keys",
        "0027_practice_engagements_feature_keys",
        "0028_accounting_online_payments_feature_keys",
        "0029_practice_requests_feature_keys",
        "0030_practice_deadlines_feature_keys",
        "0031_practice_tasks_feature_keys",
        "0032_portal_feature_keys",
    ):
        seed = importlib.import_module(f"numo9.catalogue.migrations.{module}").seed
        seed(kwargs.get("apps") or global_apps, missing_only=True)
