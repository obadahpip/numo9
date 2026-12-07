"""Celery tasks of online payments (discovered by ``app.autodiscover_tasks()``)."""

from __future__ import annotations

from typing import Any

from celery import shared_task

from numo9.jobs.queues import HIGH
from numo9.jobs.retry import backoff_delay

from .processing import EventFailed, process_event

TASK_NAME = "numo9.payments.process_connect_event"
MAX_RETRIES = 8


@shared_task(bind=True, name=TASK_NAME, queue=HIGH, max_retries=MAX_RETRIES, acks_late=True)  # type: ignore[untyped-decorator]
def process_connect_event(self: Any, event_pk: int) -> str:
    """Process one stored Connect event; retried with backoff while its handler fails."""
    try:
        return process_event(event_pk)
    except EventFailed as error:
        raise self.retry(countdown=backoff_delay(self.request.retries + 1), exc=error) from error


@shared_task(name="numo9.payments.ping_gateways")  # type: ignore[untyped-decorator]
def ping_gateways_task() -> dict[str, int]:
    """Background check of every connected account (P-01-T12): status + reachability."""
    from .health import ping_gateways

    return ping_gateways()


@shared_task(  # type: ignore[untyped-decorator]
    bind=True, name="numo9.payments.issue_receipt", max_retries=MAX_RETRIES, acks_late=True
)
def issue_receipt_task(self: Any, payment_pk: int, organisation_pk: int) -> str:
    """Issue (once) the receipt of a succeeded online payment (P-02-T10). The organisation is
    passed in: the payment table is behind row-level security."""
    from numo9.tenancy.context import org_context
    from numo9.tenancy.models import Organisation

    from .models import OnlinePayment
    from .receipts import issue_receipt

    organisation = Organisation.objects.filter(pk=organisation_pk).first()
    if organisation is None:
        return "missing"
    with org_context(organisation):
        payment = OnlinePayment.objects.filter(pk=payment_pk).first()
        if payment is None:
            return "missing"
        try:
            issue_receipt(payment)
        except Exception as error:
            raise self.retry(
                countdown=backoff_delay(self.request.retries + 1), exc=error
            ) from error
    return "issued"


@shared_task(name="numo9.payments.dispute_alerts")  # type: ignore[untyped-decorator]
def dispute_alerts_task() -> int:
    """Announce disputes needing a response (P-05-T09): within one job cycle (15 minutes)."""
    from .dispute_alerts import alert_disputes

    return alert_disputes()


@shared_task(  # type: ignore[untyped-decorator]
    bind=True, name="numo9.payments.charge_collection", max_retries=MAX_RETRIES, acks_late=True
)
def charge_collection_task(self: Any, collection_pk: int, organisation_pk: int) -> str:
    """One automatic-collection attempt (P-04-T07) — safe to run twice (idempotency key)."""
    from numo9.tenancy.models import Organisation

    from .autocollect import charge

    organisation = Organisation.objects.filter(pk=organisation_pk).first()
    if organisation is None:
        return "missing"
    return charge(collection_pk, organisation)


@shared_task(name="numo9.payments.auto_collect")  # type: ignore[untyped-decorator]
def auto_collect_task() -> dict[str, int]:
    """Hourly tick (P-04-T07): due collections of every connected organisation."""
    from .autocollect import run_due

    return run_due()
