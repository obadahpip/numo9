from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class XeroImportConfig(AppConfig):
    """Xero importer — "Move to Numo9" (T-01): import batches of Xero export files, their rows,
    Xero IDs kept for idempotent re-imports, mapping decisions with their reasons, the dry run.
    Design: docs/architecture/xero-import.md."""

    name = "numo9.xero_import"
    label = "xero_import"
    verbose_name = _("Xero importer")

    def ready(self) -> None:
        # Tenant sweep (A-01-T09): rows the generic factory can't fill.
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["xero_import.ImportBatch"] = _sweep_batch
        SWEEP_FACTORIES["xero_import.ImportFile"] = _sweep_file


def _sweep_batch(organisation: Any) -> Any:
    """The organisation's active batch (one per organisation), created when missing."""
    import datetime as dt

    from numo9.tenancy.context import org_context

    from .models import ImportBatch

    with org_context(organisation):
        found = ImportBatch.objects.active().first()
        if found is not None:
            return found
        return ImportBatch.objects.create(
            organisation=organisation, conversion_date=dt.date(2026, 7, 1)
        )


def _sweep_file(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import ImportFile

    batch = _sweep_batch(organisation)
    with org_context(organisation):
        found = ImportFile.objects.filter(batch=batch).first()
        if found is not None:
            return found
        return ImportFile.objects.create(
            organisation=organisation,
            batch=batch,
            name="sweep.csv",
            file_key=f"org/{organisation.public_id}/imports/sweep.csv",
            size=1,
            sha256="0" * 64,
        )
