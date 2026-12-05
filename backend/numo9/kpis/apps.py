from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class KpisConfig(AppConfig):
    """Management-accounting KPIs (H-13): KPI definitions bound to a fixed catalogue of data
    sources and evaluated with the Formula Registry (ADR-0014)."""

    name = "numo9.kpis"
    label = "kpis"
    verbose_name = _("Management KPIs")

    def ready(self) -> None:
        from numo9.formulas.seeding import declare

        from . import defaults, sources
        from .registry import declare_kpis

        sources.register_catalogue()
        # The starter set (H-13-T05): default formulas re-seeded by the Formula Registry, KPI
        # definitions by our own hook, after every migrate and flush (existing rows are kept).
        declare(*defaults.FORMULAS)
        declare_kpis(*defaults.SPECS)
        post_migrate.connect(_seed_after_migrate, sender=self)

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["kpis.KpiCostAccount"] = _sweep_cost_account


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .registry import seed_declared

    seed_declared(kwargs.get("apps") or global_apps)


def _sweep_cost_account(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import KpiCostAccount

    with org_context(organisation):
        row = KpiCostAccount(organisation=organisation, kind="fixed", subtype="amortisation")
        row.save()
        return row
