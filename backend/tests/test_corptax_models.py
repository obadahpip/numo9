"""G-08-T04 — TaxComputation + TaxComputationVersion: inputs snapshot, step results, status
Draft/Confirmed, ledger version; a confirmed version is immutable (model and database)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, InternalError, transaction
from django.utils import timezone

from numo9.corptax.models import (
    CorptaxError,
    TaxComputation,
    TaxComputationVersion,
    VersionStatus,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def computation(org: Any, year: int = 2026) -> TaxComputation:
    with org_context(org):
        row = TaxComputation(
            organisation=org,
            tax_year=year,
            year_start=dt.date(year, 1, 1),
            year_end=dt.date(year, 12, 31),
        )
        row.save()
        return row


def version(row: TaxComputation, number: int = 1, **values: Any) -> TaxComputationVersion:
    with org_context(row.organisation):
        found = TaxComputationVersion(
            organisation=row.organisation,
            computation=row,
            number=number,
            inputs={"ccpc": True},
            steps={"taxable_income": "170000.00"},
            total_tax=D("19883.01"),
            ledger_version="12.0.99.x",
            **values,
        )
        found.save()
        return found


def test_draft_version_holds_snapshot_and_can_change(org: Any) -> None:
    found = version(computation(org))
    assert found.status == VersionStatus.DRAFT and found.inputs == {"ccpc": True}
    found.total_tax = D("1.00")
    found.save()
    with org_context(org):
        assert TaxComputationVersion.objects.get(pk=found.pk).total_tax == D("1.00")


def test_confirmed_version_is_immutable(org: Any) -> None:
    found = version(computation(org))
    found.status = VersionStatus.CONFIRMED
    found.confirmed_at = timezone.now()
    found.save()  # the confirmation itself is allowed
    found.total_tax = D("0.00")
    with pytest.raises(CorptaxError) as error:
        found.save()
    assert error.value.error_dict["status"][0].code == "tax.corporate.version_confirmed"
    with pytest.raises(CorptaxError):
        found.delete()
    with org_context(org):
        with pytest.raises((IntegrityError, InternalError)), transaction.atomic():
            TaxComputationVersion._base_manager.filter(pk=found.pk).update(total_tax=D("5"))
        with pytest.raises((IntegrityError, InternalError)), transaction.atomic():
            TaxComputationVersion._base_manager.filter(pk=found.pk).delete()
        assert TaxComputationVersion.objects.get(pk=found.pk).total_tax == D("19883.01")


def test_database_rules(org: Any) -> None:
    row = computation(org)
    version(row, 1)
    with org_context(org):
        with pytest.raises(IntegrityError), transaction.atomic():
            version(row, 1)  # number unique per computation
        with pytest.raises(IntegrityError), transaction.atomic():
            computation(org)  # one computation per year
        with pytest.raises(IntegrityError), transaction.atomic():
            TaxComputationVersion._base_manager.filter(computation=row).update(status="confirmed")
        with pytest.raises(IntegrityError), transaction.atomic():
            TaxComputation._base_manager.filter(pk=row.pk).update(loss_to_apply=D("-1"))


def test_tenant_scoped(org: Any) -> None:
    version(computation(org))
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not TaxComputation.objects.exists()
        assert not TaxComputationVersion.objects.exists()
    assert str(computation(other)) == "Corporate tax, tax year 2026"
