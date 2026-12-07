"""T-01-T07 — MappingDecision: proposals with reasons, accept / change / skip dated and
attributed, every answer in the audit log (A-04), one decision per batch, kind and key; a
changed suggestion reopens an answered decision."""

from __future__ import annotations

import datetime as dt

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from numo9.audit.models import AuditEvent
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.tenancy.sweep import SWEEP_FACTORIES
from numo9.xero_import.decisions import decide, final_values, propose
from numo9.xero_import.models import ImportBatch, MappingDecision
from tests.journal_helpers import people

pytestmark = pytest.mark.django_db
RETYPE = {"type": "asset", "subtype": "inventory"}
REASON = "Named Inventory but typed Current Asset: stock needs an Inventory account."


@pytest.fixture
def batch() -> ImportBatch:
    org = Organisation.objects.create(name="Northbay Trail Outfitters")
    with org_context(org):
        made: ImportBatch = ImportBatch.objects.create(
            organisation=org, conversion_date=dt.date(2026, 7, 1)
        )
    return made


def test_answers_are_audited(batch: ImportBatch) -> None:
    org = batch.organisation
    accountant = people(org)["owner"]
    with org_context(org):
        decision = propose(batch, "account", "1500", RETYPE, REASON)
        assert (decision.decision, decision.reason, final_values(decision)) == (
            "pending",
            REASON,
            None,
        )
        decide(decision, "accepted", user=accountant)
        decision.refresh_from_db()
        assert decision.final == RETYPE and decision.decided_by == accountant
        assert decision.decided_at is not None and final_values(decision) == RETYPE
        events = AuditEvent.objects.filter(
            object_type="xero_import.MappingDecision", object_id=str(decision.public_id)
        ).order_by("id")
        actions = [e.action for e in events]
        assert actions == [
            "xero_import.mappingdecision.created",
            "xero_import.mappingdecision.updated",
        ]
        assert events.last().changes["decision"] == ["pending", "accepted"]  # type: ignore[union-attr]


def test_change_skip_and_validation(batch: ImportBatch) -> None:
    with org_context(batch.organisation):
        gifi = propose(batch, "gifi", "5590", {"gifi": "8760"}, "Template row")
        with pytest.raises(ValidationError):
            decide(gifi, "changed")
        decide(gifi, "changed", final={"gifi": "8764"})
        assert final_values(gifi) == {"gifi": "8764"}
        skipped = decide(
            propose(batch, "tax", "Tax Exempt", {"code": "purchase.exempt"}), "skipped"
        )
        assert final_values(skipped) is None
        with pytest.raises(ValidationError):
            decide(skipped, "maybe")


def test_one_per_key_and_reopen_on_new_suggestion(batch: ImportBatch) -> None:
    with org_context(batch.organisation):
        decision = propose(batch, "account", "1500", RETYPE, REASON)
        decide(decision, "accepted")
        same = propose(batch, "account", "1500", RETYPE, REASON)
        assert same.pk == decision.pk and same.decision == "accepted"
        again = propose(batch, "account", "1500", {"type": "asset", "subtype": "prepayment"}, "x")
        assert again.pk == decision.pk and again.decision == "pending" and again.final == {}
        with pytest.raises(IntegrityError), transaction.atomic():
            MappingDecision.objects.create(
                organisation=batch.organisation, batch=batch, kind="account", source_key="1500"
            )


def test_sweep_factory(batch: ImportBatch) -> None:
    assert isinstance(
        SWEEP_FACTORIES["xero_import.MappingDecision"](batch.organisation), MappingDecision
    )
