from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate


class TaxConfig(AppConfig):
    """Tax engine (G): effective-dated Canadian sales-tax components and codes that every
    document calculates from (G-01), place-of-supply defaulting (G-02)."""

    name = "numo9.tax"
    label = "tax"
    verbose_name = "Sales tax"

    def ready(self) -> None:
        # The return-form editions exist after every migrate and flush (G-04-T01).
        post_migrate.connect(_seed_after_migrate, sender=self)

        from numo9.ledger.template import CHART_LOADED

        from .seed import on_chart_loaded

        if on_chart_loaded not in CHART_LOADED:
            CHART_LOADED.append(on_chart_loaded)  # install the tax table with the chart (G-01-T04)

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["tax.TaxCode"] = _sweep_code
        SWEEP_FACTORIES["tax.TaxComponent"] = _sweep_component
        SWEEP_FACTORIES["tax.TaxSettings"] = _sweep_settings
        SWEEP_FACTORIES["tax.TaxReturn"] = _sweep_return

        from numo9.ledger import services as ledger

        from .returns import record_late_adjustment, tax_lock_guard

        if tax_lock_guard not in ledger.POSTING_GUARDS:
            ledger.POSTING_GUARDS.append(tax_lock_guard)  # the Tax lock on postings (G-03-T07)
        if record_late_adjustment not in ledger.POSTED_HOOKS:
            ledger.POSTED_HOOKS.append(record_late_adjustment)  # late adjustments (G-03-T08)
        from .tax_lines import record_tax_lines

        if record_tax_lines not in ledger.POSTED_HOOKS:
            ledger.POSTED_HOOKS.append(record_tax_lines)  # the posted tax lines (G-05-T02)

        from numo9.ledger import recode_execute

        from .tax_lines import copy_for_repost, reposting

        recode_execute.REPOST_CONTEXT.append(reposting)
        recode_execute.REPOSTED_HOOKS.append(copy_for_repost)

        from .history import register_history

        register_history()  # one attributed history of every tax object (G-06-T06)

        from . import reports  # noqa: F401 — the tax reports in the K-01 catalogue (G-05)
        from .recode import register_recode_exclusions

        register_recode_exclusions()  # find & recode exclusions (C-07-T03)


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .return_forms import seed_return_forms

    registry = kwargs.get("apps") or global_apps
    try:
        registry.get_model("tax", "ReturnLine")
    except LookupError:  # migrated back before the return forms
        return
    seed_return_forms(registry)


def _sweep_code(organisation: Any) -> Any:
    from .models import TaxCode
    from .seed import ensure_tax_table

    ensure_tax_table(organisation)
    return TaxCode._base_manager.filter(organisation=organisation, code="sales.ON.standard").first()


def _sweep_component(organisation: Any) -> Any:
    from .models import TaxComponent
    from .seed import ensure_tax_table

    ensure_tax_table(organisation)
    return TaxComponent._base_manager.filter(organisation=organisation, key="gst").first()


def _sweep_settings(organisation: Any) -> Any:
    from .settings import tax_settings

    return tax_settings(organisation)


def _sweep_return(organisation: Any) -> Any:
    """A draft return on a quarterly GST/HST registration (G-03-T10)."""
    import datetime as dt

    from numo9.orgsettings.models import TaxRegistration
    from numo9.tenancy.context import org_context

    from .filing_service import switch_frequency
    from .models import FilingPeriod, TaxReturn

    with org_context(organisation):
        existing = TaxReturn._base_manager.filter(organisation=organisation).first()
        if existing is not None:
            return existing
        reg = TaxRegistration._base_manager.filter(organisation=organisation, type="rt").first()
        if reg is None:
            reg = TaxRegistration(
                organisation=organisation,
                type="rt",
                number="123456782RT0001",
                effective_from=dt.date(2026, 1, 1),
            )
            reg.save()
    period = FilingPeriod._base_manager.filter(registration=reg).order_by("start").first()
    if period is None:
        periods, _warnings = switch_frequency(
            reg, "quarterly", dt.date(2026, 1, 1), today=dt.date(2026, 6, 1)
        )
        period = periods[0]
    with org_context(organisation):
        row: Any = TaxReturn(organisation=organisation, registration=reg, period=period)
        row.save()
    return row
