"""Notification events and category defaults (A-07-T02).

An **event** is something that happened that people are told about — ``notify()`` is always
called with an event key, never with free text:

    register_event("jobs.finished", NotificationCategory.JOBS,
                   title_key="notifications.job.finished")

- ``category`` decides whose preferences apply (``NotificationPreference``) and the defaults
  below when someone has not chosen;
- ``title_key`` is the message of the catalogue (``texts``) — the same key is stored on the
  in-app notification and renders the email subject and text;
- ``channels`` the event goes to by default (``notify(channels=…)`` may narrow them);
- ``mandatory`` events ignore preferences (a new sign-in on the account, a payment that failed):
  people cannot turn off what they must know.

**Defaults per category** (a person who never opened the preferences page): every category in the
app; by email only what needs attention outside the app — security, approvals, billing and the
account itself. Security is *locked*: both channels, always (the preferences page shows it
greyed out). **Push** (Y-01-T26) goes with every event that goes in the app, to people with a
signed-in phone: on by default except background jobs and documents; a locked category always.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .models import NotificationCategory, NotificationChannel

C = NotificationCategory
IN_APP = NotificationChannel.IN_APP.value
EMAIL = NotificationChannel.EMAIL.value
PUSH = NotificationChannel.PUSH.value


@dataclass(frozen=True)
class CategoryDefault:
    in_app: bool = True
    email: bool = False
    locked: bool = False  # preferences cannot change it
    push: bool = True  # to the person's phones, when they use the app (Y-01-T26)


DEFAULTS: dict[str, CategoryDefault] = {
    C.SYSTEM: CategoryDefault(in_app=True, email=True),
    C.SECURITY: CategoryDefault(in_app=True, email=True, locked=True),
    C.JOBS: CategoryDefault(in_app=True, email=False, push=False),
    C.DOCUMENTS: CategoryDefault(in_app=True, email=False, push=False),
    C.APPROVALS: CategoryDefault(in_app=True, email=True),
    C.REMINDERS: CategoryDefault(in_app=True, email=False),
    C.BILLING: CategoryDefault(in_app=True, email=True),
}


class UnknownEvent(LookupError):
    """``notify()`` was called with an event key nobody registered."""


@dataclass(frozen=True)
class NotificationEvent:
    key: str
    category: str
    title_key: str
    channels: tuple[str, ...] = (IN_APP, EMAIL)
    mandatory: bool = False
    extra: dict[str, str] = field(default_factory=dict)


_events: dict[str, NotificationEvent] = {}


def register_event(
    key: str,
    category: str,
    *,
    title_key: str,
    channels: tuple[str, ...] = (IN_APP, EMAIL),
    mandatory: bool = False,
) -> NotificationEvent:
    if category not in NotificationCategory.values:
        raise ValueError(f"Unknown notification category {category!r}")
    event = NotificationEvent(key, category, title_key, tuple(channels), mandatory)
    _events[key] = event
    return event


def get_event(key: str) -> NotificationEvent:
    try:
        return _events[key]
    except KeyError:
        raise UnknownEvent(key) from None


def all_events() -> list[NotificationEvent]:
    return sorted(_events.values(), key=lambda e: e.key)


# ---- events of Phase 0 modules (messages in texts.py) ------------------------------------------

register_event("jobs.finished", C.JOBS, title_key="notifications.job.finished")
register_event("jobs.failed", C.JOBS, title_key="notifications.job.failed")
register_event("documents.quarantined", C.DOCUMENTS, title_key="notifications.document.quarantined")
# System messages (A-07-T11): sign-in alerts and payment problems can't be turned off.
register_event(
    "security.new_device", C.SECURITY, title_key="notifications.security.new_device", mandatory=True
)
register_event(
    "billing.payment_failed",
    C.BILLING,
    title_key="notifications.billing.payment_failed",
    mandatory=True,
)
register_event(
    "billing.read_only", C.BILLING, title_key="notifications.billing.read_only", mandatory=True
)
register_event("trial.ending", C.BILLING, title_key="notifications.trial.ending")
# Receipt of a paid Numo9 invoice (U-04-T08): the owner, in the app and by email.
register_event("billing.receipt", C.BILLING, title_key="notifications.billing.receipt")
# Lock dates (A-05-T13, flow F6): the organisation's admins are told when a lock moves.
register_event("settings.lock_changed", C.SYSTEM, title_key="notifications.settings.lock_changed")

# ---- credit limits (B-01-T13) ------------------------------------------------------------------
register_event(
    "contacts.credit_override_requested",
    C.APPROVALS,
    title_key="notifications.contacts.credit_override_requested",
)
register_event(
    "contacts.credit_override_approved",
    C.APPROVALS,
    title_key="notifications.contacts.credit_override_approved",
)
register_event(
    "contacts.credit_override_rejected",
    C.APPROVALS,
    title_key="notifications.contacts.credit_override_rejected",
)

# ---- practice messages (V-03-T06) --------------------------------------------------------------
register_event("practice.message", C.SYSTEM, title_key="notifications.practice.message")

# ---- quotes (D-02-T15) ----------------------------------------------------------------------
register_event("sales.quote.accepted", C.APPROVALS, title_key="notifications.sales.quote.accepted")
register_event("sales.quote.declined", C.APPROVALS, title_key="notifications.sales.quote.declined")

# ---- recurring invoices (D-04-T05) ------------------------------------------------------------
register_event(
    "sales.recurring_invoice.failed", C.JOBS, title_key="notifications.sales.recurring.failed"
)
# Skip rules (D-04-T06): a skipped occurrence and the end of a schedule.
register_event(
    "sales.recurring_invoice.skipped", C.JOBS, title_key="notifications.sales.recurring.skipped"
)
register_event(
    "sales.recurring_invoice.ended", C.JOBS, title_key="notifications.sales.recurring.ended"
)

# ---- invoice reminders (D-07-T05): a step's escalation ----------------------------------------
register_event(
    "sales.reminder.escalated", C.REMINDERS, title_key="notifications.sales.reminder.escalated"
)

# ---- recurring bills (E-03-T02): the shared generator's events ---------------------------------
register_event(
    "purchases.recurring_bill.failed", C.JOBS, title_key="notifications.purchases.recurring.failed"
)
register_event(
    "purchases.recurring_bill.skipped",
    C.JOBS,
    title_key="notifications.purchases.recurring.skipped",
)
register_event(
    "purchases.recurring_bill.ended", C.JOBS, title_key="notifications.purchases.recurring.ended"
)

# ---- filing periods (G-03a-T17) ---------------------------------------------------------------
register_event("tax.filing.due_soon", C.REMINDERS, title_key="notifications.tax.filing.due_soon")
register_event("tax.filing.overdue", C.REMINDERS, title_key="notifications.tax.filing.overdue")

# ---- timesheets (J-02-T11): a timer left running 10 hours, once per timer ----------------------
register_event(
    "timesheets.timer.long_running",
    C.REMINDERS,
    title_key="notifications.timesheets.timer.long_running",
)

# ---- loan postings (FN-03-T04, T09): a payment held by a lock date or a closed period, overdue --
register_event(
    "finance.loan.payment_held", C.REMINDERS, title_key="notifications.finance.payment_held"
)
register_event(
    "finance.loan.payment_overdue", C.REMINDERS, title_key="notifications.finance.payment_overdue"
)

# ---- receipt capture from the app (Y-02-T33): reading finished, to the uploader's phone ---------
register_event("capture.item.ready", C.REMINDERS, title_key="notifications.capture.ready")
register_event(
    "capture.item.read_failed", C.REMINDERS, title_key="notifications.capture.read_failed"
)
