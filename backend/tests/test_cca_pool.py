"""I-03-T03 — CCAPool: one pool per organisation, tax year and class; claim within the maximum;
tenant-scoped (RLS) and audited."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.models import AssetsError, CCAPool, OpeningSource
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .cca_helpers import pool

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def org() -> Any:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


def test_unique_per_organisation_tax_year_and_class(org: Any) -> None:
    first = pool(org, 2026, "8", additions="10000.00", max_cca="1000.00")
    with pytest.raises(IntegrityError), transaction.atomic():
        pool(org, 2026, "8")
    # Another class, another year, another organisation: all free.
    pool(org, 2026, "10")
    pool(org, 2027, "8")
    pool(Organisation.objects.create(name="Other Co."), 2026, "8")
    # A deleted pool frees its class for the year.
    with org_context(org):
        first.delete()
    pool(org, 2026, "8")
    with org_context(org):
        assert CCAPool.objects.filter(tax_year=2026, class_no="8").count() == 1


def test_fields_defaults_and_order(org: Any) -> None:
    pool(org, 2026, "10.1")
    pool(
        org,
        2026,
        "8",
        opening_ucc="2666.67",
        additions="10000",
        adjustments="-5000",
        max_cca="1000",
        claim="1000",
        closing_ucc="11666.67",
    )
    pool(org, 2026, "10")
    with org_context(org):
        rows = list(CCAPool.objects.filter(tax_year=2026))
    assert [r.class_no for r in rows] == ["8", "10", "10.1"]
    eight = rows[0]
    assert eight.opening_source == OpeningSource.ROLLED
    assert eight.ucc_before_cca == D("12666.67") and eight.unclaimed == D("0.00")
    assert (eight.dispositions, eight.recapture, eight.terminal_loss) == (D("0"),) * 3
    assert str(eight) == "CCA class 8, tax year 2026"


@pytest.mark.parametrize(
    "values",
    [
        {"claim": "1801.00", "max_cca": "1800.00"},
        {"claim": "-1.00", "max_cca": "1800.00"},
        {"additions": "-1.00"},
        {"dispositions": "-1.00"},
        {"max_cca": "-1.00"},
        {"recapture": "-1.00"},
        {"terminal_loss": "-1.00"},
    ],
)
def test_database_refuses_impossible_amounts(org: Any, values: dict[str, str]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        pool(org, 2026, "8", **values)


def test_negative_ucc_and_adjustments_are_allowed(org: Any) -> None:
    row = pool(org, opening_ucc="-500.00", adjustments="-5000.00", closing_ucc="-500.00")
    assert row.closing_ucc == D("-500.00")


def test_class_number_format_and_clean(org: Any) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        pool(org, class_no="8a")
    row = CCAPool(organisation=org, tax_year=2026, class_no="8", max_cca=D("1800"), claim=D("1801"))
    with pytest.raises(AssetsError) as refused:
        row.clean()
    assert refused.value.error_dict["claim"][0].code == "tax.cca.claim_range"
    assert "1,800.00" in refused.value.error_dict["claim"][0].message
    bad = CCAPool(organisation=org, tax_year=2026, class_no="eight")
    with pytest.raises(AssetsError) as wrong:
        bad.clean()
    assert wrong.value.error_dict["class_no"][0].code == "tax.cca.class_no"


def test_pools_are_tenant_scoped_and_audited(org: Any) -> None:
    from numo9.audit.models import AuditEvent

    row = pool(org, max_cca="1000.00", claim="400.00")
    other = Organisation.objects.create(name="Other Co.")
    with org_context(other):
        assert not CCAPool.objects.filter(pk=row.pk).exists()
    with org_context(org):
        row.claim = D("500.00")
        row.save()
        assert AuditEvent.objects.filter(
            action="assets.ccapool.created", object_id=str(row.public_id)
        ).exists()
        assert AuditEvent.objects.filter(
            action="assets.ccapool.updated", object_id=str(row.public_id)
        ).exists()
