"""I-01-T06 — ``FixedAsset``: the register's asset with its book and tax settings.

Acceptance: the migration applies (every field of the task is a column, the constraints exist)
and the tenant manager scopes queries — an organisation sees only its own assets through the ORM,
raw SQL as an ordinary role sees only the active organisation's rows (row-level security), and
the tenant-sweep factory makes a row in each organisation. Also: automatic FA-0001 numbers,
unique numbers per organisation, the database checks, the bill-line link and the audit trail.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from numo9.assets.models import (
    AssetsError,
    AssetStatus,
    Convention,
    DepreciationMethod,
    FixedAsset,
    class_on,
)
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.asset_helpers import default_type, fixed_asset, org_with_chart
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db

TASK_FIELDS = (
    "number",
    "name",
    "asset_type_id",
    "serial_number",
    "location",
    "purchase_date",
    "in_service_date",
    "cost",
    "residual_value",
    "book_method",
    "book_rate",
    "useful_life_months",
    "convention",
    "cca_class_id",
    "half_year_rule",
    "aii_flag",
    "immediate_expensing",
    "status",
    "source_bill_line_id",
    "opening_accum_dep",
)


@pytest.fixture
def org() -> Organisation:
    return org_with_chart()


def codes_of(error: AssetsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


# ---- acceptance: migration applies ----------------------------------------------------------


def test_the_migration_created_every_field_and_constraint() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'assets_fixedasset'"
        )
        columns = {row[0] for row in cursor.fetchall()}
        cursor.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid = 'assets_fixedasset'::regclass"
        )
        constraints = {row[0] for row in cursor.fetchall()}
        cursor.execute("SELECT indexname FROM pg_indexes WHERE tablename = 'assets_fixedasset'")
        constraints |= {row[0] for row in cursor.fetchall()}  # expression unique = an index
    assert set(TASK_FIELDS) | {"organisation_id", "public_id", "deleted_at"} <= columns
    assert {
        "assets_fixedasset_number_unique",
        "assets_fixedasset_dates_ordered",
        "assets_fixedasset_amounts_not_negative",
        "assets_fixedasset_registered_cost_positive",
    } <= constraints


def test_an_asset_with_book_and_tax_settings(org: Organisation) -> None:
    class_8 = class_on("8", dt.date(2026, 7, 1))
    asset = fixed_asset(
        org,
        serial_number="RD-2291",
        location="Head office, Toronto",
        residual_value=Decimal("1600.00"),
        convention=Convention.HALF_MONTH,
        cca_class=class_8,
    )
    asset.refresh_from_db()
    assert asset.number == "FA-0001" and asset.status == AssetStatus.DRAFT
    assert (asset.book_method, asset.useful_life_months) == (DepreciationMethod.STRAIGHT_LINE, 84)
    assert asset.cca_class == class_8 and asset.half_year_rule
    assert not asset.aii_flag and not asset.immediate_expensing
    assert asset.opening_accum_dep == Decimal("0.00")
    assert asset.asset_type.cost_account.code == "1620"
    assert str(asset) == "FA-0001 · Reception desk and shelving"


# ---- acceptance: tenant manager scopes queries ------------------------------------------------


def test_the_tenant_manager_scopes_queries_to_the_active_organisation(org: Organisation) -> None:
    other = org_with_chart("Northern Lights Ltd.")
    ours = fixed_asset(org, name="Ours")
    theirs = fixed_asset(other, name="Theirs")
    with org_context(org):
        assert list(FixedAsset.objects.values_list("pk", flat=True)) == [ours.pk]
        assert not FixedAsset.objects.filter(pk=theirs.pk).exists()
    with org_context(other):
        assert list(FixedAsset.objects.values_list("pk", flat=True)) == [theirs.pk]


def test_row_level_security_limits_raw_sql(org: Organisation) -> None:
    assert rls_flags("assets_fixedasset") == (True, True)
    other = org_with_chart("Northern Lights Ltd.")
    fixed_asset(other, name="Theirs")
    fixed_asset(org, name="Ours 1")
    fixed_asset(org, name="Ours 2")
    with org_context(org), ordinary_role():
        assert raw_count("assets_fixedasset") == 2


def test_tenant_sweep_factory_makes_an_asset_in_each_organisation() -> None:
    from numo9.tenancy.sweep import make_row

    first = Organisation.objects.create(name="Sweep one")
    second = Organisation.objects.create(name="Sweep two")
    one, two = make_row(FixedAsset, first), make_row(FixedAsset, second)
    assert (one.organisation_id, two.organisation_id) == (first.pk, second.pk)
    assert isinstance(one, FixedAsset) and one.asset_type.organisation_id == first.pk
    with org_context(second):
        assert list(FixedAsset.objects.values_list("pk", flat=True)) == [two.pk]


def test_an_asset_type_of_another_organisation_is_refused(org: Organisation) -> None:
    other = org_with_chart("Northern Lights Ltd.")
    with pytest.raises(AssetsError) as refused:
        fixed_asset(org, default_type(other))
    assert codes_of(refused.value, "asset_type") == ["assets.asset.asset_type"]


# ---- numbers ----------------------------------------------------------------------------------


def test_numbers_are_given_in_order_and_never_reused(org: Organisation) -> None:
    first, second = fixed_asset(org), fixed_asset(org)
    assert (first.number, second.number) == ("FA-0001", "FA-0002")
    with org_context(org):
        second.soft_delete()
    assert fixed_asset(org).number == "FA-0003"
    assert fixed_asset(org_with_chart("Northern Lights Ltd.")).number == "FA-0001"


def test_a_typed_number_is_unique_in_the_organisation_case_ignored(org: Organisation) -> None:
    fixed_asset(org, number="VAN-1", name="Transit Connect")
    with pytest.raises(AssetsError) as refused:
        fixed_asset(org, number="van-1")
    assert codes_of(refused.value, "number") == ["assets.asset.number_taken"]
    assert "Transit Connect" in str(refused.value)


def test_the_database_refuses_a_duplicate_number(org: Organisation) -> None:
    first = fixed_asset(org)
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        FixedAsset.objects.bulk_create(
            [FixedAsset(organisation=org, asset_type=first.asset_type, number="fa-0001", name="X")]
        )


@pytest.mark.parametrize("number", ["has space", "-lead", "x" * 21])
def test_badly_formed_numbers_are_refused(org: Organisation, number: str) -> None:
    with pytest.raises(AssetsError) as refused:
        fixed_asset(org, number=number)
    assert codes_of(refused.value, "number") == ["assets.asset.number"]


# ---- database checks ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        {"cost": Decimal("-1")},
        {"residual_value": Decimal("-1")},
        {"opening_accum_dep": Decimal("-1")},
        {"in_service_date": dt.date(2026, 6, 1)},  # before the purchase date
        {"status": AssetStatus.REGISTERED, "cost": Decimal("0")},
        {"book_rate": Decimal("101")},
        {"convention": "weekly"},
    ],
)
def test_the_database_refuses_impossible_rows(org: Organisation, values: dict[str, object]) -> None:
    fields: dict[str, object] = {
        "number": "RAW-1",
        "name": "Raw",
        "purchase_date": dt.date(2026, 6, 20),
        "in_service_date": dt.date(2026, 7, 1),
        "cost": Decimal("100"),
        **values,
    }
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        FixedAsset.objects.bulk_create(
            [FixedAsset(organisation=org, asset_type=default_type(org), **fields)]
        )


# ---- links and audit -----------------------------------------------------------------------------


def test_the_type_cannot_be_deleted_while_an_asset_uses_it(org: Organisation) -> None:
    from django.db.models import ProtectedError

    asset = fixed_asset(org)
    with org_context(org), transaction.atomic(), pytest.raises(ProtectedError):
        asset.asset_type.delete()


def test_creation_is_in_the_audit_log(org: Organisation) -> None:
    from numo9.audit.models import AuditEvent

    asset = fixed_asset(org)
    with org_context(org):
        actions = list(
            AuditEvent.objects.filter(organisation=org, object_type="assets.FixedAsset")
            .order_by("id")
            .values_list("action", "object_label")
        )
    assert actions == [("assets.fixedasset.created", str(asset))]
