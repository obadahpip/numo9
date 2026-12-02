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
