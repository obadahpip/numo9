"""G-08-T20 — disclaimer copy and the audit of who confirmed: the API carries the disclaimer, an
unconfirmed computation is an estimate, and every confirmation is in the audit log with the user,
the version, the totals, the journal, the attestation text and the disclaimer version."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from numo9.audit.models import AuditEvent
from numo9.corptax.disclaimer import DISCLAIMER_VERSION, attestation_text, disclaimer
from numo9.corptax.provision import confirm
from numo9.corptax.versions import compute
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .corptax_helpers import journal, t2_books
from .purchase_helpers import member

pytestmark = pytest.mark.django_db


@pytest.fixture
def ctx() -> dict[str, Any]:
    org = org_with_chart()
    t2_books(org)
    accountant = member(org, "lea@tremblay-cpa.ca", "owner")
    client = APIClient()
    client.force_authenticate(accountant)
    return {
        "org": org,
        "api": client,
        "user": accountant,
        "url": f"/api/v1/o/{org.public_id}/tax/corporate/2026",
    }


def test_disclaimer_copy() -> None:
    text = disclaimer()
    assert "does not give tax advice" in text["body"]
    assert "estimate for accountant review" in text["body"]
    assert "Not included" in text["not_included"]
    assert text["version"] == DISCLAIMER_VERSION
    assert "not tax advice" in attestation_text()


def test_api_labels_estimate_and_carries_the_disclaimer(ctx: dict[str, Any]) -> None:
    body = ctx["api"].get(ctx["url"]).data
    assert body["label"] == "estimate" and body["disclaimer"]["version"] == DISCLAIMER_VERSION
    body = ctx["api"].post(f"{ctx['url']}/compute", {}, format="json").data
    assert body["label"] == "estimate" and "not give tax advice" in body["disclaimer"]["body"]


def test_confirmation_is_audited_with_the_user(ctx: dict[str, Any]) -> None:
    api, url, org = ctx["api"], ctx["url"], ctx["org"]
    api.post(f"{url}/compute", {}, format="json")
    done = api.post(f"{url}/confirm", {"version": 1, "attested": True}, format="json")
    assert done.status_code == 201
    with org_context(org):
        event = AuditEvent.objects.get(action="corptax.computation.confirmed")
    assert event.actor_user == ctx["user"]
    assert event.object_type == "corptax.TaxComputation"
    meta = event.meta
    assert meta["version"] == 1 and meta["total_tax"] == "20877.16"
    assert meta["provision_posted"] == "20877.16" and meta["journal"]
    assert meta["attestation"] == attestation_text()
    assert meta["disclaimer_version"] == DISCLAIMER_VERSION
    assert meta["confirmed_by"] == "Lea"
    # A reconfirmation is a second event naming its own version and difference.
    journal(org, [("1010", "1000.00", "0", "both"), ("4000", "0", "1000.00", "both")])
    compute(org, 2026)
    confirm(org, 2026, number=2, user=ctx["user"], attested=True)
    with org_context(org):
        events = list(
            AuditEvent.objects.filter(action="corptax.computation.confirmed").order_by("id")
        )
    assert [e.meta["version"] for e in events] == [1, 2]
    assert events[1].meta["provision_posted"] == "116.96"
    assert events[1].meta["previous_total"] == "20877.16"
