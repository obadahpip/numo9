from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _

#: The record types of the register's audit history (I-01-T15; depreciation runs, I-02-T08).
ASSET_AUDIT_TYPES = ("assets.FixedAsset", "assets.AssetType", "assets.DepreciationRun")


class AssetsConfig(AppConfig):
    """Fixed assets & CCA (I-01…I-05). I-01 adds the asset register: the Schedule II capital cost
    allowance classes (platform data, ``CCAClass``), the organisation's asset types tied to its
    chart of accounts (``AssetType``) and the fixed assets themselves (``FixedAsset``) with their
    accounting-book and tax-book settings."""

    name = "numo9.assets"
    label = "assets"
    verbose_name = _("Fixed assets")

    def ready(self) -> None:
        # The CCA classes exist after every migrate and flush (test databases are flushed between
        # transactional tests): missing versions are added, existing rows are kept (I-01-T03).
        post_migrate.connect(_seed_after_migrate, sender=self)

        from numo9.ledger.template import CHART_LOADED

        from .defaults import on_chart_loaded

        if on_chart_loaded not in CHART_LOADED:
            # The default asset types come with the Canadian chart template (I-01-T05).
            CHART_LOADED.append(on_chart_loaded)

        from numo9.workspace.saved_views import register_list

        # Saved views of the asset register (I-01-T16).
        register_list("assets.register", _("Fixed assets"))

        from numo9.audit.query import register_scope

        # The register's history in the audit viewer: ``?scope=assets`` (I-01-T15).
        register_scope("assets", ASSET_AUDIT_TYPES)

        from numo9.imports.fields import register_entity
        from numo9.imports.runs import register_runner

        from .importing import ASSET_IMPORT, import_assets

        # Fixed-asset import (I-01-T20) on the B-03 framework.
        register_entity(ASSET_IMPORT)
        register_runner(ASSET_IMPORT.key, import_assets)

        from .template_parser import register as register_template_entities

        # Client depreciation template files (I-04-T03): header suggestions and mapping checks.
        register_template_entities()

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import continuity_report  # noqa: F401 — registers the K-01 report (I-02-T13)
        from .continuity import run_accumulated
        from .reconciliation import register_accumulated_source

        # Posted depreciation runs explain the accumulated amortization accounts (I-02-T10).
        register_accumulated_source(run_accumulated)

        # Rows the tenant-isolation sweep makes for the asset endpoints (I-01-T04, T06).
        SWEEP_FACTORIES["assets.AssetType"] = _sweep_asset_type
        SWEEP_FACTORIES["assets.FixedAsset"] = _sweep_fixed_asset
        SWEEP_FACTORIES["assets.DepreciationRun"] = _sweep_depreciation_run  # I-02-T11


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .cca import seed_cca_classes

    registry = kwargs.get("apps") or global_apps
    try:
        registry.get_model("assets", "CCAClass")
    except LookupError:  # migrated back before assets 0001
        return
    seed_cca_classes(registry)


def _sweep_account(organisation: Any, subtype: str, name: str) -> Any:
    from numo9.ledger.models import Account

    taken = Account._base_manager.filter(organisation=organisation).count()
    account = Account(
        organisation=organisation,
        code=f"S{taken:04d}",
        name_i18n={"en-ca": f"Sweep {name}"},
        subtype=subtype,
    )
    account.save()
    return account


def _sweep_asset_type(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import AssetType

    with org_context(organisation):
        row = AssetType(
            organisation=organisation,
            name=f"Sweep type {uuid.uuid4().hex[:8]}",
            cost_account=_sweep_account(organisation, "fixed_asset", "equipment"),
            accum_dep_account=_sweep_account(
                organisation, "accumulated_amortisation", "accumulated amortization"
            ),
            dep_expense_account=_sweep_account(organisation, "amortisation", "amortization"),
            default_useful_life_months=60,
        )
        row.save()
        return row


def _sweep_fixed_asset(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import FixedAsset

    asset_type = _sweep_asset_type(organisation)
    with org_context(organisation):
        row = FixedAsset(
            organisation=organisation,
            name="Sweep asset",
            asset_type=asset_type,
            purchase_date=dt.date(2026, 6, 1),
            in_service_date=dt.date(2026, 6, 1),
            cost=Decimal("1000.00"),
            useful_life_months=60,
        )
        row.save()
        return row


def _sweep_depreciation_run(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .run_models import DepreciationRun

    with org_context(organisation):
        row = DepreciationRun(organisation=organisation, period_end=dt.date(2026, 6, 30))
        row.save()
        return row
