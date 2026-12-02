"""I-03-T15 — LossCarryForward: the full-claim fixture stores a 1,300.00 non-capital loss carried
forward from the posted claim (created, applied, remaining)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.cca_posting import post_claims
from numo9.assets.models import CCAPool, LossCarryForward
from numo9.tenancy.context import org_context

from .asset_helpers import org_with_chart
from .cca_helpers import full_claim_pools, journal, ni_500

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    books = org_with_chart()
    ni_500(books)
    full_claim_pools(books)
    return books


def test_full_claim_fixture_stores_1300(org: Any) -> None:
    claims = post_claims(org, 2026)
    with org_context(org):
        row = LossCarryForward.objects.get(tax_year=2026)
    assert (row.amount_created, row.applied, row.remaining) == (D("1300.00"), D("0"), D("1300.00"))
    assert row.claim_set_id == claims.pk
    assert str(row) == "Non-capital loss of the tax year 2026"


def test_optimal_claim_stores_no_loss(org: Any) -> None:
    with org_context(org):
        for pool in CCAPool.objects.filter(tax_year=2026):
            pool.claim = D("500.00") if pool.class_no == "8" else D("0.00")
            pool.save()
    post_claims(org, 2026)
    with org_context(org):
        assert not LossCarryForward.objects.exists()


def test_loss_year_carries_the_whole_loss() -> None:
    books = org_with_chart("Loss Year Ltd.")
    journal(books, [("6080", "200.00", "0"), ("1010", "0", "200.00")])
    full_claim_pools(books)
    post_claims(books, 2026)
    with org_context(books):
        assert LossCarryForward.objects.get(tax_year=2026).remaining == D("2000.00")


def test_rules_remaining_applied_and_one_per_year(org: Any) -> None:
    with org_context(org):
        row = LossCarryForward(organisation=org, tax_year=2025, amount_created=D("900.00"))
        row.save()
        row.applied = D("400.00")
        row.save()
        assert LossCarryForward.objects.get(pk=row.pk).remaining == D("500.00")
        row.applied = D("901.00")
        with pytest.raises(IntegrityError), transaction.atomic():
            row.save()
        with pytest.raises(IntegrityError), transaction.atomic():
            LossCarryForward(organisation=org, tax_year=2025, amount_created=D("1")).save()


def test_tenant_scoped_and_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    post_claims(org, 2026)
    with org_context(org_with_chart("Other Co.")):
        assert not LossCarryForward.objects.exists()
    with org_context(org):
        row = LossCarryForward.objects.get()
        assert AuditEvent.objects.filter(
            action="assets.losscarryforward.created", object_id=str(row.public_id)
        ).exists()
