"""T-02-T01 — UAT models: ``UATRun``, ``UATRow``, ``UATEvidence``.

Acceptance: the migration applies; the records are platform-owner scoped (platform data on the
tenancy allow-list, no organisation); the database refuses an incomplete signature, a blocked
row without a reason, a result without a tester, a failed row without a defect link, a gap row
outside the GAP component and evidence that doesn't match its kind.
"""

from __future__ import annotations

from typing import Any

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from numo9.tenancy.checks import PLATFORM_MODELS
from numo9.uat.models import REF, UATEvidence, UATRow, UATRun
from tests.workspace_helpers import user

pytestmark = pytest.mark.django_db


def _run(**fields: Any) -> UATRun:
    fields.setdefault("name", "Phase 5 UAT")
    return UATRun.objects.create(phase=5, **fields)


def _row(run: UATRun, **fields: object) -> UATRow:
    values: dict[str, object] = {
        "component": "D",
        "deliverable": "D-03b",
        "ref": "D-03b-AC1",
        "kind": "criterion",
        "criterion": "editing invoice 101 (CAD 1,130.00) to CAD 1,017.00 produces 101-1",
    }
    values.update(fields)
    return UATRow.objects.create(run=run, **values)


def _refused(make: object) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make()  # type: ignore[operator]


def test_platform_scoped_and_migrated() -> None:
    for name in ("UATRun", "UATRow", "UATEvidence"):
        model = apps.get_model("uat", name)
        assert f"uat.{name}" in PLATFORM_MODELS
        assert not any(field.name == "organisation" for field in model._meta.get_fields())
    run = _run()
    row = _row(run)
    assert (
        row.status == "not_started"
        and run.status == "open"
        and str(row) == "Phase 5 UAT · D-03b-AC1"
    )


def test_reference_format() -> None:
    for ok in ("D-03b-AC1", "FN-01-AC12", "gap-27", "A-01-AC3"):
        assert REF.match(ok)
    for bad in ("D-03b", "gap-7", "gap-127", "d-03-AC1", "D-03b-AC"):
        assert not REF.match(bad)
    with pytest.raises(ValidationError):
        UATRow(run=_run(), component="D", ref="D-03b", kind="criterion", criterion="x").full_clean()


def test_row_rules_enforced_by_the_database() -> None:
    run = _run()
    tester = user("tester@profitex.ca")
    now = timezone.now()
    _row(run)
    _refused(lambda: _row(run))  # same ref twice in a run
    _refused(lambda: _row(run, ref="D-03b-AC2", status="blocked"))  # no reason
    _refused(lambda: _row(run, ref="D-03b-AC3", blocked_reason="environment"))  # not blocked
    _refused(lambda: _row(run, ref="D-03b-AC4", status="passed"))  # no tester
    _refused(  # failed without a defect link
        lambda: _row(run, ref="D-03b-AC5", status="failed", tester=tester, tested_at=now)
    )
    _refused(lambda: _row(run, ref="gap-27", kind="gap"))  # gap rows belong to GAP
    blocked = _row(
        run,
        ref="D-03b-AC6",
        status="blocked",
        blocked_reason="client_input",
        tester=tester,
        tested_at=now,
    )
    failed = _row(
        run,
        ref="D-03b-AC7",
        status="failed",
        tester=tester,
        tested_at=now,
        defect_url="https://github.com/gma/numo9/issues/1",
    )
    gap = _row(run, ref="gap-27", kind="gap", component="GAP", deliverable="")
    assert {blocked.status, failed.status, gap.kind} == {"blocked", "failed", "gap"}


def test_signature_rules() -> None:
    signer = user("owner@profitex.ca")
    _refused(lambda: _run(name="a", status="signed"))
    _refused(lambda: _run(name="b", status="signed", signed_by=signer, signed_at=timezone.now()))
    _refused(  # accepted with minor defects needs the list
        lambda: _run(
            name="c",
            status="accepted_minor",
            signed_by=signer,
            signed_at=timezone.now(),
            signed_name="Owner",
        )
    )
    _refused(lambda: _run(name="d", status="deemed"))  # deemed needs the delivery date
    signed = _run(
        name="e", status="signed", signed_by=signer, signed_at=timezone.now(), signed_name="Owner"
    )
    assert signed.signed_name == "Owner"


def test_evidence_matches_kind() -> None:
    row = _row(_run())
    _refused(lambda: UATEvidence.objects.create(row=row, kind="file"))
    _refused(lambda: UATEvidence.objects.create(row=row, kind="text"))
    _refused(lambda: UATEvidence.objects.create(row=row, kind="link", text="x"))
    UATEvidence.objects.create(
        row=row, kind="file", file_key="uat/r/x/shot.png", filename="shot.png", size=10
    )
    UATEvidence.objects.create(row=row, kind="text", text="AR changed by -113.00")
    UATEvidence.objects.create(row=row, kind="link", url="https://ci.example/run/1")
    assert row.evidence.count() == 3
