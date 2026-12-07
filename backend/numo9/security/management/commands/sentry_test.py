"""``manage.py sentry_test`` — send one test exception to Sentry (S-04-T03 acceptance).

Run on a deployed host after each new Sentry project or DSN change::

    docker compose exec backend python manage.py sentry_test
    docker compose exec worker python manage.py sentry_test   # the Celery project

It raises and captures ``Numo9SentryTest`` (message names the release), flushes, and prints the
event id, environment, release and service so the operator can find it in Sentry (search
``release:<tag>``). Exits with an error when Sentry is not configured (no DSN), so a silent
misconfiguration is visible. The event goes through the same scrubbing as every other event.
"""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Numo9SentryTest(Exception):
    """The test exception (never raised outside this command)."""


class Command(BaseCommand):
    help = "Send a test exception to Sentry and print its event id and release tag."

    def handle(self, *args: Any, **options: Any) -> None:
        import sentry_sdk

        client = sentry_sdk.get_client()
        if not client.is_active() or not client.options.get("dsn"):
            raise CommandError("Sentry is not configured: set SENTRY_DSN (and NUMO9_RELEASE).")
        release = client.options.get("release") or "(none)"
        environment = client.options.get("environment") or "(none)"
        try:
            raise Numo9SentryTest(f"Numo9 Sentry test exception — release {release}")
        except Numo9SentryTest as error:
            with sentry_sdk.new_scope() as scope:
                scope.set_tag("sentry_test", "true")
                event_id = sentry_sdk.capture_exception(error)
        client.flush(timeout=10)
        if not event_id:
            raise CommandError("Sentry dropped the test event (before_send or sampling).")
        self.stdout.write(
            f"sent event {event_id} environment={environment} release={release}"
            f" — search Sentry for release:{release}"
        )
