"""I-02-T04: DepreciationRun / DepreciationLine — one posted run per organisation and period."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.models import DepreciationLine, DepreciationRun, RunStatus
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart, posted_journal
from .depreciation_helpers import registered_asset

pytestmark = pytest.mark.django_db
D = Decimal
NOV = dt.date(2026, 11, 30)


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def journal(org: Any) -> Any:
    return posted_journal(org, [("6500", "10.00", "0"), ("1621", "0", "10.00")])


def run(org: Any, status: str = RunStatus.POSTED, period_end: dt.date = NOV, **values: Any) -> Any:
    with org_context(org):
        row = DepreciationRun(
            organisation=org,
            period_end=period_end,
            status=status,
            journal=values.pop("journal", None)
            or (journal(org) if status != RunStatus.PREVIEW else None),
            **values,
        )
        row.save()
        return row


def test_one_posted_run_per_organisation_and_period(org: Any) -> None:
    first = run(org)
    assert str(first) == "Depreciation run to 2026-11-30"
    with pytest.raises(IntegrityError), transaction.atomic():
        run(org)
    # Previews and other periods are free; another organisation too.
    run(org, RunStatus.PREVIEW)
    run(org, RunStatus.PREVIEW)
    run(org, period_end=dt.date(2026, 12, 31))
    run(org_with_chart("Other Co."))
    # Once rolled back, the period can be posted again.
    with org_context(org):
        first.status = RunStatus.ROLLED_BACK
        first.reversal_journal = journal(org)
        first.rollback_reason = "Wrong useful life on FA-0107"
        first.save()
    again = run(org)
    assert again.pk != first.pk


def test_status_rules_at_the_database(org: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic(), org_context(org):
        DepreciationRun.objects.create(organisation=org, period_end=NOV, status=RunStatus.POSTED)
    with pytest.raises(IntegrityError), transaction.atomic():
        run(org, RunStatus.ROLLED_BACK)  # no reversal, no reason
    with pytest.raises(IntegrityError), transaction.atomic():
        run(org, RunStatus.PREVIEW, period_start=dt.date(2026, 12, 1))
    with pytest.raises(IntegrityError), transaction.atomic(), org_context(org):
        DepreciationRun.objects.create(organisation=org, period_end=NOV, status="draft")


def test_lines_roll_forward_one_per_asset_and_book(org: Any) -> None:
    posted = run(org)
    asset = registered_asset(org)

    def line(**values: Any) -> Any:
        fields: dict[str, Any] = {
            "organisation": org,
            "run": posted,
            "asset": asset,
            "asset_type": asset.asset_type,
            "method": "sl",
            "period_start": dt.date(2026, 7, 1),
            "period_end": NOV,
            "months": 5,
            "opening_accumulated": D("0.00"),
            "amount": D("595.24"),
            "closing_accumulated": D("595.24"),
            "closing_nbv": D("9404.76"),
            **values,
        }
        with org_context(org):
            return DepreciationLine.objects.create(**fields)

    created = line()
    with org_context(org):
        assert list(posted.lines.all()) == [created]
        assert list(asset.depreciation_lines.all()) == [created]
    with pytest.raises(IntegrityError), transaction.atomic():
        line()  # same run, asset and book
    with pytest.raises(IntegrityError), transaction.atomic():
        line(run=run(org, period_end=dt.date(2026, 12, 31)), closing_accumulated=D("595.25"))
    with pytest.raises(IntegrityError), transaction.atomic():
        line(run=run(org, period_end=dt.date(2027, 1, 31)), book="tax")
    with pytest.raises(IntegrityError), transaction.atomic():
        line(
            run=run(org, period_end=dt.date(2027, 2, 28)),
            amount=D("-1.00"),
            closing_accumulated=D("-1.00"),
        )


def test_runs_are_tenant_scoped_and_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    posted = run(org)
    other = org_with_chart("Other Co.")
    with org_context(other):
        assert not DepreciationRun.objects.filter(pk=posted.pk).exists()
    with org_context(org):
        assert AuditEvent.objects.filter(
            action="assets.depreciationrun.created", object_id=str(posted.public_id)
        ).exists()
