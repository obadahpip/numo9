"""K-03-T07 — bulk "send statements" from the aged receivables report: the customers chosen are
kept as one outstanding statement run as at the report's date and queued as the statement-run
job (202 — nothing is sent in the request); exactly the chosen contacts, none other; no
contact or an unknown one is refused."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.test import Client

from numo9.contacts.models import StatementRun, StatementRunStatus
from numo9.contacts.statement_runs import JOB
from numo9.tenancy.context import org_context
from tests.ar_aging_helpers import AS_AT, historical_books

pytestmark = pytest.mark.django_db


@pytest.fixture
def books() -> dict[str, Any]:
    return historical_books()


def test_bulk_statements_are_queued_for_the_selected_contacts(
    books: dict[str, Any], sent: list[dict[str, Any]]
) -> None:
    org = books["org"]
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{org.public_id}/reports/aging/statements"
    chosen = [str(books["on"].public_id), str(books["bc"].public_id)]
    answer = client.post(
        url, {"contacts": chosen, "as_of": AS_AT.isoformat()}, content_type="application/json"
    )
    assert answer.status_code == 202, answer.content
    body = answer.json()
    assert body["status"] == "queued" and body["contacts"] == 2
    with org_context(org):
        run = StatementRun.objects.get(public_id=body["run"])
        assert sorted(run.contacts) == sorted(chosen)
        assert run.kind == "outstanding" and run.as_at == AS_AT
        assert run.status == StatementRunStatus.RUNNING and run.job_run is not None
        assert str(run.job_run.public_id) == body["job"]
    jobs = [m for m in sent if m["task"] == JOB]
    assert len(jobs) == 1 and jobs[0]["kwargs"]["run_id"] == body["run"]

    one = client.post(url, {"contacts": chosen[:1]}, content_type="application/json")
    assert one.status_code == 202 and one.json()["contacts"] == 1


def test_refusals(books: dict[str, Any]) -> None:
    client = Client()
    client.force_login(books["owner"])
    url = f"/api/v1/o/{books['org'].public_id}/reports/aging/statements"
    bodies: list[dict[str, Any]] = [{"contacts": []}, {}, {"contacts": [str(uuid.uuid4())]}]
    for body in bodies:
        answer = client.post(url, body, content_type="application/json")
        assert answer.status_code == 400, body
        assert answer.json()["code"] == "contacts.run.contacts"
    bad_date = client.post(
        url,
        {"contacts": [str(books["on"].public_id)], "as_of": "30/06/2026"},
        content_type="application/json",
    )
    assert bad_date.status_code == 400
    with org_context(books["org"]):
        assert not StatementRun.objects.exists()
