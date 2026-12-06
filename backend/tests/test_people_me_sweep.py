"""M-06-T04 — isolation sweep extension: every /me/ endpoint requested as one employee with the
other employee's (same organisation) records → 404, and no answer shows the other's data.

Acceptance: the sweep is green over ``numo9.people.me_urls`` — every endpoint covered (an object
route without sweep objects fails), and a deliberately leaky self-service view fails it.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.urls import path
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from numo9.catalogue.drf import CORE, requires_feature
from numo9.files.models import Document
from numo9.leave import requests as leave_requests
from numo9.people.me_sweep import me_endpoints, run_me_sweep
from numo9.people.self_service import SelfServiceScope
from numo9.purchases.models import ExpenseClaim
from numo9.rbac.drf import requires_permission
from numo9.tenancy.context import org_context
from tests.me_helpers import self_service_org
from tests.timesheet_helpers import entry

pytestmark = pytest.mark.django_db
ME_URLS = "numo9.people.me_urls"


def sweep_objects(t: dict[str, Any]) -> dict[str, tuple[str, str]]:
    org = t["org"]
    ids: dict[str, list[str]] = {}
    with org_context(org):
        for key in ("maya", "omar"):
            worker, user = t[key], t[f"u_{key}"]
            line = t["run"].lines.get(worker=worker)
            request = leave_requests.create(
                worker, t["vacation"], dt.date(2026, 12, 28), dt.date(2026, 12, 29), user=user
            )
            claim = ExpenseClaim(organisation=org, claimant=user, title=f"Taxi {key}")
            claim.save()
            time = entry(user, t["project"], dt.date(2026, 11, 23), 60)
            upload = Document.objects.create(
                organisation=org,
                file_key=f"org/{key}.pdf",
                name=f"void-cheque-{key}.pdf",
                mime="application/pdf",
                size=1000,
                created_by=user,
            )
            for name, value in (
                ("me-pay-stub", line.public_id),
                ("me-pay-stub-pdf", line.public_id),
                ("me-slip", t[f"issue_{key}"].public_id),
                ("me-slip-pdf", t[f"issue_{key}"].public_id),
                ("me-leave-request", request.public_id),
                ("me-leave-request-cancel", request.public_id),
                ("me-claim", claim.public_id),
                ("me-claim-submit", claim.public_id),
                ("me-timesheet", time.public_id),
                ("me-upload-finalize", upload.public_id),
            ):
                ids.setdefault(name, []).append(str(value))
    return {name: (a, b) for name, (a, b) in ids.items()}


@pytest.fixture
def t() -> dict[str, Any]:
    return self_service_org()


def test_every_me_endpoint_is_isolated_between_two_employees(t: dict[str, Any]) -> None:
    people = {"a": (t["maya"], t["u_maya"]), "b": (t["omar"], t["u_omar"])}
    objects = sweep_objects(t)
    results = run_me_sweep(ME_URLS, people, objects)
    assert len(results) == len(me_endpoints(ME_URLS)) == 23
    assert [(r.route, r.problems) for r in results if not r.ok] == []
    stub = next(r for r in results if r.name == "me-pay-stub")
    assert stub.statuses["a:GET"] == 404 and stub.statuses["own:GET"] == 200
    # And the other way round.
    people = {"a": (t["omar"], t["u_omar"]), "b": (t["maya"], t["u_maya"])}
    swapped = {name: (b, a) for name, (a, b) in objects.items()}
    assert all(r.ok for r in run_me_sweep(ME_URLS, people, swapped))


def test_an_uncovered_object_route_fails(t: dict[str, Any]) -> None:
    people = {"a": (t["maya"], t["u_maya"]), "b": (t["omar"], t["u_omar"])}
    objects = sweep_objects(t)
    objects.pop("me-slip")
    failed = [r for r in run_me_sweep(ME_URLS, people, objects) if not r.ok]
    assert [r.name for r in failed] == ["me-slip"]
    assert "no sweep objects" in failed[0].problems[0]


class LeakyStubs(SelfServiceScope, APIView):
    """Forgets the scope: reads any line of the organisation by id (test only)."""

    @requires_permission("organisation.profile.view")
    @requires_feature(CORE)
    def get(self, request: Request, org: Any, public_id: Any) -> Response:
        from numo9.payroll.run_models import PayRunLine

        self.self_worker(request)
        line = PayRunLine.objects.select_related("worker").get(public_id=public_id)
        return Response({"id": str(line.public_id), "worker": line.worker.display_name})


urlpatterns = [
    path("api/v1/o/<uuid:org>/me/leaky/<uuid:public_id>", LeakyStubs.as_view(), name="me-leaky")
]


def test_a_leaky_view_fails_the_sweep(t: dict[str, Any]) -> None:
    people = {"a": (t["maya"], t["u_maya"]), "b": (t["omar"], t["u_omar"])}
    objects = {"me-leaky": sweep_objects(t)["me-pay-stub"]}
    [result] = run_me_sweep(__name__, people, objects)
    assert not result.ok
    assert any("expected 404" in p for p in result.problems)
    assert result.statuses["a:GET"] == 200
