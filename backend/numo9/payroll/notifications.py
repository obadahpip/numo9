"""Pay-run approval notifications (N-02-T08, A-07).

- **Submitted** — everyone who may approve the run hears about it (in the app and by email, per
  their preferences): people whose pay-run approval limit covers its approval amount, never its
  preparer (``payroll.run_submitted``);
- **Sent to you** — over-limit approval: the next approvers named in the refusal hear that the
  run waits for them (``payroll.run_routed``);
- **Approved** / **sent back** — the preparer (creator and submitter) hears the decision, with
  the reason when it was sent back (``payroll.run_approved``, ``payroll.run_sent_back``).

Notifications go out when the transaction commits — once: a rolled-back action sends nothing.
"""

from __future__ import annotations

from functools import partial
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

SUBMITTED = "payroll.run_submitted"
ROUTED = "payroll.run_routed"
APPROVED = "payroll.run_approved"
SENT_BACK = "payroll.run_sent_back"

register_event(
    SUBMITTED, NotificationCategory.APPROVALS, title_key="notifications.payroll.submitted"
)
register_event(ROUTED, NotificationCategory.APPROVALS, title_key="notifications.payroll.routed")
register_event(APPROVED, NotificationCategory.APPROVALS, title_key="notifications.payroll.approved")
register_event(
    SENT_BACK, NotificationCategory.APPROVALS, title_key="notifications.payroll.sent_back"
)
register_text(
    "notifications.payroll.submitted",
    _("%(run)s is waiting for your approval"),
    _("%(person)s submitted a pay run of %(amount)s paid on %(pay_date)s (%(period)s)."),
)
register_text(
    "notifications.payroll.routed",
    _("%(run)s was sent to you for approval"),
    _(
        "%(person)s can approve pay runs up to %(limit)s; this one is %(amount)s, paid on "
        "%(pay_date)s. Please review and approve it."
    ),
)
register_text(
    "notifications.payroll.approved",
    _("%(run)s was approved"),
    _("%(person)s approved your pay run of %(amount)s. It can be posted now."),
)
register_text(
    "notifications.payroll.sent_back",
    _("%(run)s was sent back"),
    _("%(person)s sent your pay run back: %(reason)s"),
)


def link(run: Any) -> str:
    return f"/o/{run.organisation.public_id}/payroll/runs/{run.public_id}"


def _name(user: Any) -> str:
    return str(getattr(user, "name", "") or getattr(user, "email", "") or "")


def params(run: Any, actor: Any, **extra: Any) -> dict[str, Any]:
    from numo9.documents.formatting import format_money

    return {
        "run": str(run),
        "person": _name(actor),
        "amount": format_money(run.approval_amount),
        "pay_date": run.pay_date.isoformat(),
        "period": f"{run.period_start.isoformat()} – {run.period_end.isoformat()}",
        **extra,
    }


def _send(event: str, recipients: list[Any], run: Any, values: dict[str, Any]) -> None:
    from numo9.notifications.services import notify

    if recipients:
        notify(event, recipients, organisation=run.organisation, params=values, link=link(run))


def on_commit(event: str, recipients: list[Any], run: Any, values: dict[str, Any]) -> None:
    """Send ``event`` to ``recipients`` once the transaction commits."""
    transaction.on_commit(partial(_send, event, list(recipients), run, values))


def preparers(run: Any, *, besides: Any = None) -> list[Any]:
    """The run's creator and submitter (once each), not ``besides`` (the person deciding)."""
    found: list[Any] = []
    for user in (run.created_by, run.submitted_by):
        if user is not None and user not in found and user != besides:
            found.append(user)
    return found
