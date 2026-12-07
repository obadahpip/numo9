"""Event subscriptions (O-04-T09): every source change enqueues a regeneration of the
organisation's calendar — debounced per organisation over 30 s.

``enqueue(organisation, reason)`` — once the change commits — starts the organisation job
``numo9.deadlines.regenerate`` (``tasks.regenerate_job``) with the idempotency key of the current
30-second window and a 30-second countdown: a burst of changes (a bulk switch, a regeneration of
G-03a periods, a pay run posting many remittances) gives **one** job per organisation per
window, run after the burst — so the calendar reflects the change within one job cycle. A
problem enqueuing is logged; it never breaks the source's own save. The nightly job (O-04-T10)
catches anything missed.

Subscriptions (``connect``, from ``DeadlinesConfig.ready``):

- **G-03a cycle change** — a ``FilingCycle`` saved or deleted (``switch_frequency``), a custom
  (out-of-cycle) ``FilingPeriod`` added or removed, a period filed or paid, the nightly
  roll-forward's due-soon / overdue events (``filing_service.FILING_EVENTS``);
- **G-03b stop / restart** — a ``RegistrationStatusEvent`` saved; a ``TaxRegistration`` saved;
- **G-03 / G-04 mark-filed** — a ``TaxReturn`` saved;
- **N-07 schedule change** — a ``RemitterProfile`` saved; a remittance's deadline event
  (``remittances.events.DEADLINE_HOOKS``: computed, re-dated, paid);
- **G-08 instalment change** — a ``TaxComputation`` / ``TaxComputationVersion`` saved (a
  confirmed version brings the balance and the instalment schedule);
- **G-09 paid** — ``taxpayments.downstream.PAID_HOOKS``: the deadline of the obligation is marked
  paid at once (``status.mark_paid``) and the calendar regenerated;
- **O-02 due change** — an ``Engagement`` saved (due date, status) or deleted;
- year-end slips filed (N-08 ``SlipFiling`` saved), G-09 obligations saved (amounts).
"""

from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger("numo9.deadlines.events")

DEBOUNCE_SECONDS = 30


def window(now: float | None = None) -> int:
    """The current debounce window (30-second bucket)."""
    return int((now if now is not None else time.time()) // DEBOUNCE_SECONDS)


def enqueue(organisation: Any, reason: str = "") -> None:
    """Once the change commits, start (once per window) the organisation's regeneration job."""
    from django.db import transaction

    if organisation is None:
        return
    # robust: a broker problem is logged at commit, never raised into the source's save
    transaction.on_commit(lambda: start(organisation, reason), robust=True)


def start(organisation: Any, reason: str = "") -> Any:
    """Start the job of the current window (``start_job``: one run per idempotency key)."""
    from numo9.jobs.runtime import start_job

    from .tasks import regenerate_job

    try:
        return start_job(
            regenerate_job,
            organisation=organisation,
            key=f"regenerate:{window()}",
            countdown=DEBOUNCE_SECONDS,
            reason=reason[:80],
        )
    except Exception:  # pragma: no cover - logged; the nightly run catches up
        logger.exception("deadline regeneration of %s not queued (%s)", organisation.pk, reason)
        return None


def _organisation_of(instance: Any) -> Any:
    from numo9.tenancy.models import Organisation

    organisation_id = getattr(instance, "organisation_id", None)
    return Organisation.objects.filter(pk=organisation_id).first() if organisation_id else None


def _handler(reason: str) -> Any:
    def handle(sender: Any, instance: Any, **kwargs: Any) -> None:
        enqueue(_organisation_of(instance), reason)

    handle.__name__ = f"on_{reason}"
    return handle


def on_period_saved(sender: Any, instance: Any, **kwargs: Any) -> None:
    """A custom period (G-03a-T12) or a filed / paid period; regular periods follow their cycle."""
    if instance.kind == "custom" or instance.status in ("filed", "paid"):
        enqueue(_organisation_of(instance), "filing_period")


def on_period_deleted(sender: Any, instance: Any, **kwargs: Any) -> None:
    if instance.kind == "custom":
        enqueue(_organisation_of(instance), "filing_period")


def on_filing_event(period: Any, state: str) -> None:
    """``filing_service.FILING_EVENTS`` hook (due soon / overdue)."""
    enqueue(_organisation_of(period), "filing_attention")


def on_remittance_deadline(remittance: Any, payload: dict[str, Any]) -> None:
    """``remittances.events.DEADLINE_HOOKS`` hook."""
    enqueue(_organisation_of(remittance), "remittance")


def on_obligation_paid(obligation: Any, payload: dict[str, Any]) -> None:
    """``taxpayments.downstream.PAID_HOOKS`` hook: paid now, regenerated after."""
    from .status import mark_paid

    mark_paid(obligation, payload)
    enqueue(_organisation_of(obligation), "tax_payment_paid")


SIGNALS: tuple[tuple[str, str, str], ...] = (
    # (model label, signal, reason)
    ("tax.FilingCycle", "save", "filing_cycle"),
    ("tax.FilingCycle", "delete", "filing_cycle"),
    ("tax.RegistrationStatusEvent", "save", "stop_restart"),
    ("orgsettings.TaxRegistration", "save", "registration"),
    ("tax.TaxReturn", "save", "return"),
    ("remittances.RemitterProfile", "save", "remitter_profile"),
    ("corptax.TaxComputation", "save", "corporate"),
    ("corptax.TaxComputationVersion", "save", "corporate"),
    ("practice.Engagement", "save", "engagement"),
    ("practice.Engagement", "delete", "engagement"),
    ("yearend.SlipFiling", "save", "slips"),
    ("taxpayments.TaxObligation", "save", "obligation"),
    ("taxpayments.TaxPayment", "save", "tax_payment"),  # a payment scheduled: work started
)

_HANDLERS: dict[str, Any] = {}


def connect() -> None:
    from django.apps import apps
    from django.db.models.signals import post_delete, post_save

    from numo9.remittances.events import DEADLINE_HOOKS
    from numo9.tax.filing_service import FILING_EVENTS
    from numo9.tax.models import FilingPeriod
    from numo9.taxpayments.downstream import PAID_HOOKS

    for label, kind, reason in SIGNALS:
        handler = _HANDLERS.setdefault(reason, _handler(reason))
        signal = post_save if kind == "save" else post_delete
        signal.connect(
            handler,
            sender=apps.get_model(label),
            dispatch_uid=f"deadlines_{label}_{kind}",
        )
    post_save.connect(on_period_saved, sender=FilingPeriod, dispatch_uid="deadlines_period_save")
    post_delete.connect(
        on_period_deleted, sender=FilingPeriod, dispatch_uid="deadlines_period_delete"
    )
    if on_filing_event not in FILING_EVENTS:
        FILING_EVENTS.append(on_filing_event)
    if on_remittance_deadline not in DEADLINE_HOOKS:
        DEADLINE_HOOKS.append(on_remittance_deadline)
    if on_obligation_paid not in PAID_HOOKS:
        PAID_HOOKS.append(on_obligation_paid)
