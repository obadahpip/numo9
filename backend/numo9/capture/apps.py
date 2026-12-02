from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CaptureConfig(AppConfig):
    """Receipt and bill capture (E-05): documents of the A-06 inbox are read by an extraction
    provider (ADR-0012) and proposed as draft bills, expense claims or fixed assets with a
    confidence per field; nothing is created until a person confirms."""

    name = "numo9.capture"
    label = "capture"
    verbose_name = _("Receipt and bill capture")

    def ready(self) -> None:
        from numo9.files.scanning import ON_CLEAN

        from . import tasks

        # Every clean PDF or image of the inbox is read (E-05-T11).
        if tasks.queue_reading not in ON_CLEAN:
            ON_CLEAN.append(tasks.queue_reading)

        # The capture items in the tenant sweep (E-05-T14); the asset form beside a document
        # is prefilled from its capture item (I-01-T12 hook).
        from numo9.assets.from_document import register_prefill
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import permissions  # noqa: F401 — registers the permissions
        from .services import asset_prefill

        SWEEP_FACTORIES["capture.ExtractionJob"] = _sweep_item
        register_prefill(asset_prefill)


def _sweep_item(organisation: Any) -> Any:
    from numo9.files import storage
    from numo9.files.models import Document, DocumentStatus
    from numo9.tenancy.context import org_context

    from .models import ExtractionJob, JobStatus

    with org_context(organisation):
        document = Document(
            organisation=organisation,
            name="sweep.pdf",
            file_key=storage.new_key(organisation, "sweep.pdf"),
            mime="application/pdf",
            status=DocumentStatus.CLEAN,
        )
        document.save()
        item = ExtractionJob(organisation=organisation, document=document, status=JobStatus.DONE)
        item.save()
        return item
