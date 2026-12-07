"""S-04-T03 — Sentry per service with release tagging, Celery integration and PII scrubbing.

Acceptance "test exception visible with release tag" needs the production Sentry projects; here
the SDK sends to a capturing transport, which proves what would arrive: the release, the
environment, the service tag and a scrubbed message.
"""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
from django.core.management import CommandError, call_command
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.transport import Transport

from numo9.security.logging import init_sentry, sentry_dsn, sentry_options

DSN = "https://public@o0.ingest.example.invalid/1"
CELERY_DSN = "https://public@o0.ingest.example.invalid/2"
SIN = "046 454 286"


class CaptureTransport(Transport):
    def __init__(self, options: dict[str, Any] | None = None) -> None:
        super().__init__(options)
        self.events: list[dict[str, Any]] = []

    def capture_envelope(self, envelope: Any) -> None:
        for item in envelope.items:
            if item.headers.get("type") == "event":
                self.events.append(json.loads(item.payload.get_bytes()))


@pytest.fixture
def transport() -> Iterator[CaptureTransport]:
    capture = CaptureTransport()
    yield capture
    sentry_sdk.get_global_scope().remove_tag("service")
    sentry_sdk.init()  # disabled again for the other tests


def _init(transport: CaptureTransport, service: str = "backend") -> None:
    from unittest import mock

    original = sentry_sdk.init
    with mock.patch.object(
        sentry_sdk, "init", lambda **options: original(**options, transport=transport)
    ):
        assert init_sentry(DSN, environment="prod", release="v1.0.0", service=service)


def test_celery_processes_report_to_their_own_project() -> None:
    assert sentry_dsn("backend", DSN, CELERY_DSN) == DSN
    assert sentry_dsn("celery-worker", DSN, CELERY_DSN) == CELERY_DSN
    assert sentry_dsn("celery-beat", DSN, CELERY_DSN) == CELERY_DSN
    assert sentry_dsn("celery-worker", DSN, "") == DSN  # no Celery project yet: backend's


def test_options_include_celery_and_the_release() -> None:
    options = sentry_options(DSN, environment="prod", release="v1.0.0")
    assert options["release"] == "v1.0.0"
    assert any(isinstance(i, CeleryIntegration) for i in options["integrations"])
    assert options["include_local_variables"] is False


def test_no_dsn_no_sentry() -> None:
    assert init_sentry("", environment="prod", release="v1.0.0") is False


def test_exception_arrives_with_release_environment_service_and_scrubbed(
    transport: CaptureTransport,
) -> None:
    _init(transport, service="celery-worker")
    try:
        raise ValueError(f"payroll run failed for SIN {SIN}")
    except ValueError as error:
        sentry_sdk.capture_exception(error)
    sentry_sdk.flush()

    [event] = transport.events
    assert event["release"] == "v1.0.0"
    assert event["environment"] == "prod"
    assert event["tags"]["service"] == "celery-worker"
    raw = json.dumps(event)
    assert SIN not in raw and "046454286" not in raw
    assert "[REDACTED]" in raw


def test_sentry_test_command_sends_a_tagged_event(transport: CaptureTransport) -> None:
    _init(transport)
    out = io.StringIO()
    call_command("sentry_test", stdout=out)

    [event] = transport.events
    assert event["release"] == "v1.0.0"
    assert event["tags"]["sentry_test"] == "true"
    assert event["exception"]["values"][0]["type"] == "Numo9SentryTest"
    assert event["event_id"] in out.getvalue()
    assert "release=v1.0.0" in out.getvalue()


def test_sentry_test_command_refuses_without_a_dsn() -> None:
    sentry_sdk.init()
    with pytest.raises(CommandError, match="not configured"):
        call_command("sentry_test")
