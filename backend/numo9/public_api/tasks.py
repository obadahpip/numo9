"""Background tasks of the public API (W-01): retention purges (T10 idempotency records; T27
the request log), webhook delivery (T23)."""

from __future__ import annotations

from typing import Any

from numo9.jobs.queues import DEFAULT
from numo9.jobs.runtime import platform_job


def _organisations() -> Any:
    from numo9.tenancy.models import Organisation

    return Organisation.objects.order_by("pk").iterator()


@platform_job(name="numo9.public_api.purge", queue=DEFAULT, atomic=False)
def purge() -> dict[str, int]:
    """Daily: idempotency records older than 24 h; ledger-export files past their 24 hours
    (T20); request-log rows older than 30 days (T27). Rows are organisation-owned with row-level
    security, so each organisation's rows are handled in its own tenant context."""
    from . import exports
    from .idempotency import purge_expired
    from .requestlog import purge_expired as purge_log

    deleted = expired = logged = 0
    for organisation in _organisations():
        deleted += purge_expired(organisation)
        expired += exports.purge_expired(organisation)
        logged += purge_log(organisation)
    return {"idempotency_records": deleted, "ledger_exports": expired, "request_log": logged}


@platform_job(name="numo9.public_api.webhooks", queue=DEFAULT, atomic=False)
def relay_webhooks() -> dict[str, int]:
    """Every minute: fan committed outbox events out to webhook endpoints and send what is due
    (W-01-T23, ``numo9.public_api.delivery``)."""
    from .delivery import relay

    return relay()
