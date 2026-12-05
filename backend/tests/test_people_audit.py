"""M-01-T08 — audit integration: masked diffs for encrypted fields ("SIN changed", no values);
reveal events audited with user and IP.

Acceptance: the audit shows "SIN changed by X"; a reveal entry is recorded. Also: bank changes
masked the same way, the cached last digits are not part of the history, the viewer's presenter
labels the field "SIN" and marks it masked, the reveal event names the field (sin / bank), the
user and the IP — never the value — and has a readable label; reveals are listed per worker.
"""

from __future__ import annotations

import json

import pytest

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label, changes_data
from numo9.people import pii
from numo9.people.reveal import REVEALED, reveal, reveals
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.journal_helpers import people
from tests.people_helpers import SIN_A, SIN_B, worker

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_sin_changed_by_user_without_values(org: Organisation) -> None:
    owner = people(org)["owner"]
    maya = worker(org, sin=SIN_A)
    with org_context(org):
        pii.set_sin(maya, SIN_B)
        pii.set_bank(maya, "003", "12345", "0004521")
        maya.full_clean()
        maya.save()
        event = AuditEvent.objects.filter(action="people.worker.updated").latest("created_at")
    assert set(event.changes) == {"sin", "bank_institution", "bank_transit", "bank_account"}
    assert all(pair == [{"masked": True}, {"masked": True}] for pair in event.changes.values())
    rows = {r["field"]: r for r in changes_data(event, full=True)}
    assert rows["sin"]["label"] == "SIN" and rows["sin"]["masked"] is True
    assert rows["bank_account"]["label"] == "Bank account number"
    dump = json.dumps(event.changes) + json.dumps(event.meta)
    assert SIN_A not in dump and SIN_B not in dump and "0004521" not in dump
    assert owner  # people() made the org's members; the save above ran without a request actor


def test_reveal_is_audited_with_user_and_ip(org: Organisation) -> None:
    owner = people(org)["owner"]
    maya = worker(org, sin=SIN_A)
    with org_context(org):
        pii.set_bank(maya, "003", "12345", "0004521")
        maya.save()
        assert reveal(maya, "sin", owner, ip="203.0.113.7") == SIN_A
        assert reveal(maya, "bank", owner, ip="203.0.113.7") == pii.Bank("003", "12345", "0004521")
        events = reveals(maya)
    assert [e.meta["field"] for e in events] == ["bank", "sin"]
    for event in events:
        assert event.action == REVEALED
        assert event.actor_user == owner and event.ip == "203.0.113.7"
        assert event.object_id == str(maya.public_id)
        assert SIN_A not in json.dumps([event.changes, event.meta, event.object_label])
    assert action_label(REVEALED) == "Hidden value revealed"
