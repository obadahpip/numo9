from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PacksConfig(AppConfig):
    """Management packs and engagement report templates (K-06): pack definitions (an ordered list
    of sections from the section registry), pack runs (one PDF per run, draft or published) and
    the Canadian engagement report templates (Notice to Reader legacy, Compilation, Review)."""

    name = "numo9.packs"
    label = "packs"
    verbose_name = _("Management packs")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import builtin_sections  # noqa: F401  # registers K-06's own section types

        SWEEP_FACTORIES["packs.PackDefinition"] = _sweep_definition
        SWEEP_FACTORIES["packs.PackRun"] = _sweep_run


def _sweep_definition(organisation: Any) -> Any:
    import uuid

    from numo9.tenancy.context import org_context

    from .models import PackDefinition

    with org_context(organisation):
        return PackDefinition.objects.create(
            organisation=organisation, name=f"Sweep {uuid.uuid4().hex[:8]}"
        )


def _sweep_run(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import PackRun

    with org_context(organisation):
        return PackRun.objects.create(
            organisation=organisation,
            definition=_sweep_definition(organisation),
            params={"date_from": "2026-01-01", "date_to": "2026-12-31", "book": "accounting"},
        )
