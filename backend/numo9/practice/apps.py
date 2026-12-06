from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PracticeConfig(AppConfig):
    """Practice management (Phase 4, component O — the free Practice set). O-01-T02 adds the
    practice's own settings (its billing organisation) on the ``PracticeOwnedModel`` base; O-01
    the service catalogue; O-02 engagements (registered as the services' usage counter)."""

    name = "numo9.practice"
    label = "practice"
    verbose_name = _("Practice management")

    def ready(self) -> None:
        from .catalogue import register_usage_counter
        from .engagements import usage_count

        # A service on engagements can't be deleted (O-01-T13 seam, O-02-T02).
        register_usage_counter(usage_count)

        from . import events, states

        # engagement.engaged queued domain event for the O-06 tasks / O-03 requests (O-02-T08).
        if events.on_transition not in states.TRANSITION_HOOKS:
            states.TRANSITION_HOOKS.append(events.on_transition)
