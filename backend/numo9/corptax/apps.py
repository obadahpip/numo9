from typing import Any

from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _

#: The record types of the corporate tax audit history (G-08-T20).
CORPTAX_AUDIT_TYPES = (
    "corptax.TaxProfile",
    "corptax.ProvinceAllocation",
    "corptax.TaxComputation",
    "corptax.InstalmentPayment",
    "corptax.RateProposal",
)


class CorptaxConfig(AppConfig):
    """Corporate income tax computation (G-08): rates as effective-dated data, the organisation's
    tax profile, computations with immutable versions and the provision journal."""

    name = "numo9.corptax"
    label = "corptax"
    verbose_name = _("Corporate tax")

    def ready(self) -> None:
        # The seeded rates exist after every migrate and flush (test databases are flushed between
        # transactional tests): missing rows are added, existing rows are kept (G-08-T02).
        post_migrate.connect(_seed_after_migrate, sender=self)

        from numo9.assets.cca_feed import cca_claims_changed

        from . import statements  # noqa: F401 — registers the tax-purpose statements (K-08)
        from .versions import on_cca_changed

        # I-03's stale hook: a saved, posted or reopened CCA claim marks the year out of date.
        cca_claims_changed.connect(on_cca_changed, dispatch_uid="corptax.on_cca_changed")

        from numo9.audit.query import register_scope
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        # The corporate tax history in the audit viewer: ``?scope=corptax`` (G-08-T20).
        register_scope("corptax", CORPTAX_AUDIT_TYPES)
        # Rows the tenant-isolation sweep makes for the corporate tax endpoints (G-08-T14).
        SWEEP_FACTORIES["corptax.TaxComputation"] = _sweep_computation
        SWEEP_FACTORIES["corptax.InstalmentPayment"] = _sweep_payment
        SWEEP_FACTORIES["corptax.RateProposal"] = _sweep_proposal


def _seed_after_migrate(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .rates import seed_corporate_tax_rates

    registry = kwargs.get("apps") or global_apps
    try:
        registry.get_model("corptax", "CorporateTaxRate")
    except LookupError:  # migrated back before corptax 0001
        return
    seed_corporate_tax_rates(registry)


def sweep_year(organisation: Any) -> int:
    """A tax year that differs between the sweep's two organisations (the URL names the year)."""
    return 2000 + int(organisation.pk) % 900


def _sweep_computation(organisation: Any) -> Any:
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import TaxComputation

    year = sweep_year(organisation)
    with org_context(organisation):
        existing = TaxComputation.objects.filter(tax_year=year).first()
        if existing is not None:  # one per year: the sweep asks once per endpoint
            return existing
        row = TaxComputation(
            organisation=organisation,
            tax_year=year,
            year_start=dt.date(year, 1, 1),
            year_end=dt.date(year, 12, 31),
        )
        row.save()
        return row


def _sweep_payment(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import InstalmentPayment

    _sweep_computation(organisation)
    year = sweep_year(organisation)
    with org_context(organisation):
        row = InstalmentPayment(
            organisation=organisation,
            tax_year=year,
            paid_on=dt.date(year, 3, 31),
            amount=Decimal("100.00"),
        )
        row.save()
        return row


def _sweep_proposal(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import RateProposal

    with org_context(organisation):
        row = RateProposal(
            organisation=organisation,
            jurisdiction="ON",
            rate_type="general",
            rate=Decimal("11.5"),
            effective_from=dt.date(2030, 1, 1),
            note="Sweep",
        )
        row.save()
        return row
