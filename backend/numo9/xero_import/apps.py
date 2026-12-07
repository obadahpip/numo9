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
        # Every Xero export type is a B-03 import entity "xero.<type>" (T-01-T12).
        from .columns import register_entities

        register_entities()

        # The loaders (T-01-T31 … T43) plug into the dry run and the import orchestrator.
        from .loaders import register_all

        register_all()

        # Tenant sweep (A-01-T09): rows the generic factory can't fill.
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import notices  # noqa: F401 - registers the notification events (T-01-T14)

        SWEEP_FACTORIES["xero_import.ImportBatch"] = _sweep_batch
        SWEEP_FACTORIES["xero_import.ImportFile"] = _sweep_file
        SWEEP_FACTORIES["xero_import.ExternalRef"] = _sweep_ref
        SWEEP_FACTORIES["xero_import.MappingDecision"] = _sweep_decision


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


def _sweep_ref(organisation: Any) -> Any:
    """A link from a Xero account ID to the sweep batch itself (any org-owned record will do)."""
    from django.contrib.contenttypes.models import ContentType

    from numo9.tenancy.context import org_context

    from .models import ExternalRef, ImportBatch

    batch = _sweep_batch(organisation)
    with org_context(organisation):
        ref, _created = ExternalRef.objects.get_or_create(
            organisation=organisation,
            source="xero",
            external_type="sweep",
            external_id="sweep",
            defaults={
                "target_ct": ContentType.objects.get_for_model(ImportBatch),
                "target_id": str(batch.public_id),
            },
        )
        return ref


def _sweep_decision(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .decisions import propose

    batch = _sweep_batch(organisation)
    with org_context(organisation):
        return propose(batch, "account", "1500", {"subtype": "inventory"}, "sweep")
