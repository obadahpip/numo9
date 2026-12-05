from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class HrdocsConfig(AppConfig):
    """HR documents & letters (M-05, People: HR).

    ``LetterTemplate`` (M-05-T02) — an organisation's letter templates (five built-ins seeded per
    organisation, English with French slots); merge-field registry and sandboxed rendering
    (M-05-T03); Letter PDFs (M-05-T04); generated letters attached to the worker's documents and
    optionally emailed (M-05-T05). Kept apart from ``numo9.people`` (the worker master)."""

    name = "numo9.hrdocs"
    label = "hrdocs"
    verbose_name = _("HR documents")
