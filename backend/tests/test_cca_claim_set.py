"""I-03-T04 — CCAClaimSet: one per organisation and tax year; Draft → Posted → Reopened →
Posted, every other move refused."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.models import AssetsError, CCAClaimSet, ClaimStatus
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart, posted_journal
from .cca_helpers import claim_set

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Any:
    return org_with_chart()


def journal(org: Any) -> Any:
    return posted_journal(org, [("6500", "10.00", "0"), ("1621", "0", "10.00")])


def move(row: Any, status: str, **values: Any) -> Any:
    with org_context(row.organisation):
        row.status = status
        for key, value in values.items():
            setattr(row, key, value)
        row.save()
        return row


def test_allowed_moves_draft_posted_reopened_posted(org: Any) -> None:
    row = claim_set(org)
    assert row.status == ClaimStatus.DRAFT and row.editable
    assert (row.year_start, row.year_end) == (dt.date(2026, 1, 1), dt.date(2026, 12, 31))
    move(row, ClaimStatus.POSTED, journal=journal(org))
    assert not row.editable
    move(row, ClaimStatus.REOPENED, reversal_journal=journal(org), reopen_reason="Client asked")
    assert row.editable
    move(row, ClaimStatus.POSTED, journal=journal(org))
    with org_context(org):
        assert CCAClaimSet.objects.get(pk=row.pk).status == ClaimStatus.POSTED


@pytest.mark.parametrize(
    ("path", "refused"),
    [
        ((), ClaimStatus.REOPENED),  # draft → reopened
        ((ClaimStatus.POSTED,), ClaimStatus.DRAFT),  # posted → draft
        ((ClaimStatus.POSTED, ClaimStatus.REOPENED), ClaimStatus.DRAFT),  # reopened → draft
    ],
)
def test_other_moves_are_refused(org: Any, path: tuple[str, ...], refused: str) -> None:
    row = claim_set(org)
    entry = journal(org)
    for status in path:
        move(row, status, journal=entry, reversal_journal=entry, reopen_reason="Client asked")
    with pytest.raises(AssetsError) as error:
        move(row, refused)
    assert error.value.error_dict["status"][0].code == "tax.cca.status_transition"
    with org_context(org):
        assert CCAClaimSet.objects.get(pk=row.pk).status == (path[-1] if path else "draft")


def test_a_new_set_starts_as_a_draft(org: Any) -> None:
    with pytest.raises(AssetsError):
        claim_set(org, status=ClaimStatus.POSTED, journal=journal(org))


def test_one_per_year_and_posted_has_journal(org: Any) -> None:
    claim_set(org, 2026)
    with pytest.raises(IntegrityError), transaction.atomic():
        claim_set(org, 2026)
    claim_set(org, 2027)
    claim_set(org_with_chart("Other Co."), 2026)
    row = claim_set(org, 2025)
    with pytest.raises(IntegrityError), transaction.atomic():
        move(row, ClaimStatus.POSTED)  # no journal
    row = claim_set(org, 2024)
    move(row, ClaimStatus.POSTED, journal=journal(org))
    with pytest.raises(IntegrityError), transaction.atomic():
        move(row, ClaimStatus.REOPENED)  # no reversal, no reason


def test_short_first_year_and_year_end_rule(org: Any) -> None:
    row = claim_set(org, 2026, first_day=dt.date(2026, 7, 1))
    assert row.year_start == dt.date(2026, 7, 1)
    with org_context(org):
        row.year_end = dt.date(2027, 12, 31)
        with pytest.raises(AssetsError) as error:
            row.clean()
    assert error.value.error_dict["year_end"][0].code == "tax.cca.year_end"


def test_claim_sets_are_tenant_scoped_and_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    row = claim_set(org)
    with org_context(org_with_chart("Other Co.")):
        assert not CCAClaimSet.objects.filter(pk=row.pk).exists()
    with org_context(org):
        assert AuditEvent.objects.filter(
            action="assets.ccaclaimset.created", object_id=str(row.public_id)
        ).exists()
