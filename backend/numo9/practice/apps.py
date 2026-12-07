from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PracticeConfig(AppConfig):
    """Practice management (Phase 4, component O — the free Practice set). O-01-T02 adds the
    practice's own settings (its billing organisation) on the ``PracticeOwnedModel`` base; O-01
    the service catalogue; O-02 engagements (registered as the services' usage counter); O-03
    document requests (sent automatically when an engagement starts); O-06 staff tasks (generated
    from deliverables, deadlines and uploads to review)."""

    name = "numo9.practice"
    label = "practice"
    verbose_name = _("Practice management")

    def ready(self) -> None:
        from .catalogue import register_usage_counter
        from .engagements import usage_count

        # A service on engagements can't be deleted (O-01-T13 seam, O-02-T02).
        register_usage_counter(usage_count)

        from . import events, notify, states

        # engagement.engaged queued domain event for the O-06 tasks / O-03 requests (O-02-T08).
        if events.on_transition not in states.TRANSITION_HOOKS:
            states.TRANSITION_HOOKS.append(events.on_transition)
        # Owner asked to sign, staff told it's engaged (O-02-T16).
        if notify.on_transition not in states.TRANSITION_HOOKS:
            states.TRANSITION_HOOKS.append(notify.on_transition)

        from . import autorequests

        # The services' document request sent when the engagement starts (O-03-T12).
        if autorequests.on_engaged not in events.ENGAGED_HOOKS:
            events.ENGAGED_HOOKS.append(autorequests.on_engaged)

        from .requests_widget import register as register_requests_tile

        # "Outstanding document requests" on the practice home (O-03-T13, V-04).
        register_requests_tile()

        from . import task_generators

        # Staff tasks from engagement deliverables and uploads to review (O-06-T04).
        task_generators.connect()

        from . import task_rules

        # A done source (deadline paid, engagement completed…) completes its tasks (O-06-T05).
        task_rules.connect()

        from . import task_access

        # An assignee who loses access flags the task "needs reassignment" (O-06-T06).
        task_access.connect()

        from .tasks_widget import register as register_task_counter

        # Open / overdue tasks per staff member on the practice home's workload (O-06-T11, V-04).
        register_task_counter()

        from .search import register as register_search

        # Sent requests in the organisation's global search (O-03-T14, A-09).
        register_search()
