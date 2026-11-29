"""K-05-T05 — exceptions and approvals widget services (integration): their counts are the lists'
own counts — the exceptions widget's count per severity equals the assurance findings list
filtered by that severity (and its total the unfiltered list) on the teardown fixture after a
run; acknowledging a finding keeps it counted (still active), marking it a false positive drops
it; the approvals widget equals the approvals inbox of the same person (what they may approve,
by kind), and another person's widget follows their own inbox."""

from __future__ import annotations

from typing import Any

import pytest
from django.test import Client

from numo9.assurance.models import ExceptionFinding, FindingStatus
from numo9.assurance.runner import run
from numo9.dashboard.attention import approvals, exceptions
from numo9.tenancy.context import org_context
from tests.assurance_helpers import NOW, at, refined
from tests.test_approvals_inbox import books as books  # noqa: F401  (the fixture)

pytestmark = pytest.mark.django_db


def listed(client: Client, org: Any, **query: str) -> int:
    answer = client.get(f"/api/v1/o/{org.public_id}/assurance/findings", query)
    assert answer.status_code == 200, answer.content
    count: int = answer.json()["count"]
    return count


def test_exception_counts_equal_the_findings_list() -> None:
    world = refined()
    org = world["org"]
    with at(NOW):
        run(org, now=NOW)
    client = Client()
    client.force_login(world["owner"])

    def check() -> dict[str, Any]:
        data = exceptions(org)
        for row in data["severities"]:
            assert row["count"] == listed(client, org, severity=row["severity"]), row
        assert data["total"] == listed(client, org)
        return data

    first = check()
    assert first["total"] >= 7  # the teardown issues (K-09-T25)
    with org_context(org):
        finding = ExceptionFinding.objects.filter(status=FindingStatus.OPEN).first()
        assert finding is not None
        ExceptionFinding.objects.filter(pk=finding.pk).update(status=FindingStatus.ACKNOWLEDGED)
    assert check()["total"] == first["total"]  # acknowledged: still listed, still counted
    with org_context(org):
        ExceptionFinding.objects.filter(pk=finding.pk).update(
            status=FindingStatus.FALSE_POSITIVE, reason="Mapped outside Numo9"
        )
    assert check()["total"] == first["total"] - 1


def test_approval_counts_equal_the_inbox(books: dict[str, Any]) -> None:  # noqa: F811
    org = books["org"]
    for person in ("ava", "bo", "sal"):
        user = books[person]
        client = Client()
        client.force_login(user)
        inbox = client.get(f"/api/v1/o/{org.public_id}/approvals").json()
        data = approvals(user, org)
        assert data["waiting"] == inbox["counts"]["can_approve"], person
        assert data["total"] == inbox["counts"]["total"], person
        kinds = {k["kind"]: k for k in inbox["kinds"] if k["count"]}
        assert {k["kind"]: (k["count"], k["can_approve"]) for k in data["kinds"]} == {
            kind: (k["count"], k["can_approve"]) for kind, k in kinds.items()
        }
    # bo may approve the 2,400.00 journal (limit 5,000); the 7,500.00 one is above it
    assert approvals(books["bo"], org)["waiting"] == 1
    assert approvals(books["bo"], org)["kinds"][0]["href"].endswith("approvals?kind=journal")
