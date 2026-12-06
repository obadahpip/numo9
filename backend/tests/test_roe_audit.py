"""N-09-T11 — the ROE events in the audit viewer: labels (EN and FR) and ``?scope=roe``; the
status changes of the workflow are in the audit trail with their diffs."""

from __future__ import annotations

import pytest
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.audit.query import SCOPES
from numo9.roe.workflow import mark_ready, submit
from numo9.tenancy.context import org_context
from tests.roe_helpers import make_roe, roe_org


def test_audit_viewer_labels_and_scope() -> None:
    assert action_label("roe.roe.exported") == "Record of Employment exported for ROE Web"
    assert action_label("roe.roe.created") == "Record of Employment started"
    with translation.override("fr-ca"):
        assert action_label("roe.roe.exported") == "Relevé d’emploi exporté pour RE Web"
    assert set(SCOPES["roe"]) == {"roe.ROE"}


@pytest.mark.django_db
def test_workflow_is_audited() -> None:
    org = roe_org()
    roe = make_roe(org)
    mark_ready(roe)
    submit(roe, "W12345678")
    with org_context(org):
        changes = [
            e.changes for e in AuditEvent.objects.filter(action="roe.roe.updated").order_by("id")
        ]
    assert changes[0]["status"] == ["draft", "ready"]
    assert changes[-1]["status"] == ["ready", "submitted"]
    assert changes[-1]["serial_number"] == ["", "W12345678"]
