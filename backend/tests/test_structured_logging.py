"""S-04-T02 — structured JSON logs carry request_id, org_id, user_id and job_id; the PII masking
filter keeps SIN, bank, card numbers and tokens out. Acceptance: a log sample contains the ids;
the SIN test value never appears."""

from __future__ import annotations

import io
import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
import structlog
from django.http import HttpRequest, JsonResponse
from django.test import Client, override_settings
from django.urls import path

from numo9.accounts.models import User
from numo9.jobs.runtime import org_job, start_job
from numo9.security.logging import SHARED_PROCESSORS, formatter_processors
from numo9.tenancy.models import Organisation
from tests.job_helpers import deliver

SIN = "046 454 286"  # valid check digit (Luhn) — the test value that must never appear
SIN_PLAIN = "046454286"
CARD = "4242 4242 4242 4242"
BANK = "12345-003-1234567"
FAKE_TOKEN = "Bearer " + "abcdef" + "1234567890abcdef"

log = structlog.get_logger("numo9.test.request")
stdlib_log = logging.getLogger("numo9.test.request.stdlib")


def _log_view(request: HttpRequest, org: Any) -> JsonResponse:
    # A structlog event and a standard-library record, both with PII in them.
    log.info("payroll.employee.saved", sin=SIN, note=f"SIN {SIN} card {CARD}")
    stdlib_log.warning("bank %s token %s plain %s", BANK, FAKE_TOKEN, SIN_PLAIN)
    return JsonResponse({"ok": True})


def _plain_view(request: HttpRequest) -> JsonResponse:
    log.info("public.page.viewed")
    return JsonResponse({"ok": True})


urlpatterns = [
    path("api/v1/o/<uuid:org>/logtest", _log_view),
    path("api/v1/logtest", _plain_view),
]


@org_job(name="tests.logging.org_job")
def logging_job(*, org_id: str) -> dict[str, bool]:
    log.info("job.step", detail=f"employee SIN {SIN}")
    return {"ok": True}


@pytest.fixture
def captured() -> Iterator[io.StringIO]:
    """The project's scrubbing JSON formatter on the root logger, into a buffer."""
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processors=formatter_processors(json=True), foreign_pre_chain=SHARED_PROCESSORS
        )
    )
    handler.addFilter(logging.Filter("numo9.test"))
    root = logging.getLogger()
    old_level = root.level
    # First, before the console handler: its scrubbing filter rewrites the shared record.
    root.handlers.insert(0, handler)
    root.setLevel(logging.INFO)
    structlog.contextvars.clear_contextvars()
    yield stream
    root.removeHandler(handler)
    root.setLevel(old_level)
    structlog.contextvars.clear_contextvars()


def _lines(stream: io.StringIO) -> list[dict[str, Any]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _assert_no_pii(raw: str) -> None:
    for value in (
        SIN,
        SIN_PLAIN,
        "046-454-286",
        CARD,
        "4242424242424242",
        BANK,
        "1234567890abcdef",
    ):
        assert value not in raw, value


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__)
def test_request_log_lines_carry_ids_and_never_the_sin(captured: io.StringIO) -> None:
    org = Organisation.objects.create(name="Logging Test Inc.")
    user = User.objects.create_user("logs@example.ca", password="x" * 12, name="Lou Logs")
    client = Client()
    client.force_login(user)

    response = client.get(f"/api/v1/o/{org.public_id}/logtest", HTTP_X_REQUEST_ID="req-abc-12345")

    assert response.status_code == 200
    assert response["X-Request-ID"] == "req-abc-12345"
    raw = captured.getvalue()
    lines = _lines(captured)
    assert {line["event"] for line in lines} >= {"payroll.employee.saved"}
    assert len(lines) == 2
    for line in lines:  # every line: JSON with the request, organisation and user ids
        assert line["request_id"] == "req-abc-12345"
        assert line["org_id"] == str(org.public_id)
        assert line["user_id"] == str(user.public_id)
        assert line["level"] in {"info", "warning"}
        assert "timestamp" in line
    assert "logs@example.ca" not in raw  # the user is a public id, never an email
    _assert_no_pii(raw)
    assert "[REDACTED]" in raw


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__)
def test_request_outside_an_organisation_has_null_org_and_user(captured: io.StringIO) -> None:
    response = Client().get("/api/v1/logtest")

    assert response.status_code == 200
    [line] = _lines(captured)
    assert line["request_id"] == response["X-Request-ID"]
    assert line["org_id"] is None  # org_id is on every line, null when there is none
    assert line["user_id"] is None


@pytest.mark.django_db
@override_settings(ROOT_URLCONF=__name__)
def test_ids_do_not_leak_into_the_next_request(captured: io.StringIO) -> None:
    org = Organisation.objects.create(name="Leak Test Inc.")
    Client().get(f"/api/v1/o/{org.public_id}/logtest")
    captured.truncate(0)
    captured.seek(0)

    Client().get("/api/v1/logtest")

    [line] = _lines(captured)
    assert line["org_id"] is None


@pytest.mark.django_db
def test_job_log_lines_carry_job_org_and_user_ids(
    captured: io.StringIO, sent: list[dict[str, Any]]
) -> None:
    org = Organisation.objects.create(name="Job Logs Inc.")
    user = User.objects.create_user("jobs@example.ca", password="x" * 12, name="Jo Jobs")
    run = start_job(logging_job, organisation=org, created_by=user, key="logs")

    deliver(logging_job, sent[0])

    raw = captured.getvalue()
    [step] = [line for line in _lines(captured) if line["event"] == "job.step"]
    assert step["job_id"] == str(run.public_id)
    assert step["job_task"] == "tests.logging.org_job"
    assert step["org_id"] == str(org.public_id)
    assert step["user_id"] == str(user.public_id)
    _assert_no_pii(raw)
