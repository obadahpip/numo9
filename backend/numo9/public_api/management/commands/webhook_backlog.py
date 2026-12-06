"""``manage.py webhook_backlog`` — the webhook delivery backlog (W-01-T37, runbook "Webhook
backlog" in docs/operations/webhook-backlog.md).

Prints the outbox events not fanned out yet (catalogue types only), then one line per endpoint
with scheduled deliveries: organisation, endpoint, status, scheduled / overdue counts, the oldest
overdue delivery and how long its endpoint has been failing. Read-only. ``--org <public id>``
limits it to one organisation; ``--json`` for scripts. Exit code 2 when the oldest overdue
delivery is older than ``--alert-minutes`` (default 30), for a cron / monitoring check.
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db.models import Count, Min, Q
from django.utils import timezone

from numo9.jobs.models import OutboxEvent
from numo9.public_api.events import SUBSCRIBABLE
from numo9.public_api.models import DeliveryStatus, WebhookDelivery, WebhookEndpoint
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def backlog(organisations: Any, now: Any = None) -> dict[str, Any]:
    now = now or timezone.now()
    undispatched = OutboxEvent._base_manager.filter(
        dispatched_at__isnull=True, event_type__in=SUBSCRIBABLE
    )
    oldest_event = undispatched.aggregate(oldest=Min("occurred_at"))["oldest"]
    rows: list[dict[str, Any]] = []
    for organisation in organisations:
        with org_context(organisation):
            pending = (
                WebhookDelivery.objects.filter(status=DeliveryStatus.PENDING)
                .values("endpoint")
                .annotate(
                    scheduled=Count("pk"),
                    overdue=Count("pk", filter=Q(scheduled_at__lte=now)),
                    oldest_due=Min("scheduled_at", filter=Q(scheduled_at__lte=now)),
                )
            )
            endpoints = {
                e.pk: e
                for e in WebhookEndpoint.objects.filter(pk__in=[p["endpoint"] for p in pending])
            }
            for item in pending:
                endpoint = endpoints[item["endpoint"]]
                oldest = item["oldest_due"]
                rows.append(
                    {
                        "organisation": str(organisation.public_id),
                        "endpoint": str(endpoint.public_id),
                        "url": endpoint.url,
                        "status": endpoint.status,
                        "scheduled": item["scheduled"],
                        "overdue": item["overdue"],
                        "oldest_overdue_minutes": (
                            round((now - oldest).total_seconds() / 60, 1) if oldest else 0
                        ),
                        "failing_since": (
                            endpoint.failing_since.isoformat() if endpoint.failing_since else None
                        ),
                        "failure_count": endpoint.failure_count,
                    }
                )
    rows.sort(key=lambda r: -r["oldest_overdue_minutes"])
    return {
        "undispatched_events": undispatched.count(),
        "oldest_undispatched_minutes": (
            round((now - oldest_event).total_seconds() / 60, 1) if oldest_event else 0
        ),
        "endpoints": rows,
    }


class Command(BaseCommand):
    help = "Show the webhook delivery backlog (read-only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--org", help="Organisation public id")
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--alert-minutes", type=float, default=30)

    def handle(self, *args: Any, **options: Any) -> None:
        organisations = Organisation.objects.order_by("pk")
        if options.get("org"):
            organisations = organisations.filter(public_id=options["org"])
        result = backlog(organisations.iterator())
        if options["json"]:
            self.stdout.write(json.dumps(result, indent=2))
        else:
            self.stdout.write(
                f"outbox: {result['undispatched_events']} events not fanned out "
                f"(oldest {result['oldest_undispatched_minutes']} min)"
            )
            for row in result["endpoints"]:
                self.stdout.write(
                    f"{row['organisation']} {row['endpoint']} [{row['status']}] {row['url']} "
                    f"scheduled={row['scheduled']} overdue={row['overdue']} "
                    f"oldest_overdue={row['oldest_overdue_minutes']}min "
                    f"failures={row['failure_count']} failing_since={row['failing_since']}"
                )
        worst = max(
            [r["oldest_overdue_minutes"] for r in result["endpoints"]]
            + [result["oldest_undispatched_minutes"]]
        )
        if worst > options["alert_minutes"]:
            raise SystemExit(2)
