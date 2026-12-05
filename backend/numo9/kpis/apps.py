from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class KpisConfig(AppConfig):
    """Management-accounting KPIs (H-13): KPI definitions bound to a fixed catalogue of data
    sources and evaluated with the Formula Registry (ADR-0014)."""

    name = "numo9.kpis"
    label = "kpis"
    verbose_name = _("Management KPIs")

    def ready(self) -> None:
        from . import sources

        sources.register_catalogue()
