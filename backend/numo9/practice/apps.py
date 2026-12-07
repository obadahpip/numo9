from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PracticeConfig(AppConfig):
    """Practice management (Phase 4, component O — the free Practice set). O-01-T02 adds the
    practice's own settings (its billing organisation) on the ``PracticeOwnedModel`` base; O-01
    the service catalogue; O-02 engagements."""

    name = "numo9.practice"
    label = "practice"
    verbose_name = _("Practice management")
