from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class CaptureConfig(AppConfig):
    """Receipt and bill capture (E-05): documents of the A-06 inbox are read by an extraction
    provider (ADR-0012) and proposed as draft bills, expense claims or fixed assets with a
    confidence per field; nothing is created until a person confirms."""

    name = "numo9.capture"
    label = "capture"
    verbose_name = _("Receipt and bill capture")
