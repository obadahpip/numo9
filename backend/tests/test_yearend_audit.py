"""N-08-T25 — the year-end events in the audit viewer: labels (EN and FR), ``?scope=yearend``,
and the business events written by review / generate / validate / amend / cancel."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import xmlschema
from django.utils import translation

from numo9.audit.models import AuditEvent
from numo9.audit.presenter import action_label
from numo9.audit.query import SCOPES
from numo9.tenancy.context import org_context
from numo9.yearend import workflow
from numo9.yearend.amendments import cancel_slip, change_slip
from numo9.yearend.audit import ACTIONS
from numo9.yearend.models import SlipType
from numo9.yearend.validation import validate_filing
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db
TEST_SCHEMA = Path(__file__).parent / "fixtures" / "yearend" / "t4_test_schema.xsd"


def test_audit_viewer_labels_and_scope() -> None:
    assert action_label("yearend.slip.amended") == "Slip amended after filing"
    assert action_label("yearend.filing.generated") == "Year-end XML return written"
    with translation.override("fr-ca"):
        assert action_label("yearend.slip.cancelled") == "Feuillet annulé après la production"
    assert {"yearend.Slip", "yearend.SlipFiling", "yearend.SlipYear"} <= set(SCOPES["yearend"])


def test_business_events_are_recorded() -> None:
    data: dict[str, Any] = filing_org()
    year = data["year"]
    maya = slip(
        year,
        slip_type=SlipType.T4,
        worker=data["maya"],
        province="ON",
        boxes=MAYA_T4,
        details=T4_DETAILS,
    )
    luc = slip(
        year,
        slip_type=SlipType.T4,
        worker=data["luc"],
        province="QC",
        boxes=LUC_T4,
        details=T4_DETAILS,
    )
    workflow.review(year)
    [filing] = workflow.generate(year)
    validate_filing(filing, schema=xmlschema.XMLSchema(str(TEST_SCHEMA)), version="test")
    change_slip(maya, boxes={**MAYA_T4, "14": "68500.00", "44": "700.00"}, reason="Bonus")
    cancel_slip(luc, reason="Issued in error")
    with org_context(data["org"]):
        events = list(
            AuditEvent.objects.filter(action__in=list(ACTIONS))
            .order_by("created_at", "id")
            .values_list("action", "meta")
        )
    actions = [a for a, _ in events]
    assert actions == [
        "yearend.slip_year.reviewed",
        "yearend.filing.generated",
        "yearend.slip_year.generated",
        "yearend.filing.validated",
        "yearend.slip.amended",
        "yearend.slip.cancelled",
    ]
    meta = dict(events)
    assert meta["yearend.filing.generated"]["reference"] == "N9000001"
    assert meta["yearend.slip_year.generated"]["references"] == ["N9000001"]
    assert meta["yearend.filing.validated"]["valid"] is True
    assert meta["yearend.slip.amended"]["boxes"] == ["14", "44"]
    assert meta["yearend.slip.cancelled"]["reason"] == "Issued in error"
    assert "046454286" not in str(events)  # no SIN in the audit trail
