"""I-01-T05 — default asset types created with the Canadian chart template.

Acceptance: a fresh organisation has 6 asset types mapped to template accounts, 0 unmapped. Also:
each type's accounts and CCA class (Furniture → 8, Computer equipment → 50, Vehicles → 10,
Leasehold → 13, Building → 1, Machinery and equipment → 8); the install is idempotent, survives a
renamed type and skips a type whose accounts the chart lacks; land has no type; any province.
"""

from __future__ import annotations

import pytest

from numo9.assets.defaults import (
    DEFAULT_TYPES,
    install_default_asset_types,
    unmapped_fixed_asset_accounts,
)
from numo9.assets.models import AssetType
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.asset_helpers import account, org_with_chart

pytestmark = pytest.mark.django_db

EXPECTED = {
    # name: (cost, accumulated, expense, CCA class)
    "Furniture and fixtures": ("1620", "1621", "6500", "8"),
    "Computer equipment": ("1630", "1631", "6500", "50"),
    "Vehicles": ("1640", "1641", "6500", "10"),
    "Leasehold improvements": ("1660", "1661", "6500", "13"),
    "Buildings": ("1610", "1611", "6500", "1"),
    "Machinery and equipment": ("1650", "1651", "6500", "8"),
}


def types_of(org: Organisation) -> list[AssetType]:
    with org_context(org):
        return list(
            AssetType.objects.select_related(
                "cost_account", "accum_dep_account", "dep_expense_account"
            )
        )


def test_a_fresh_organisation_has_six_types_mapped_to_template_accounts() -> None:
    org = org_with_chart()
    types = types_of(org)
    assert len(types) == 6
    mapped = {
        t.name: (
            t.cost_account.code,
            t.accum_dep_account.code,
            t.dep_expense_account.code,
            t.default_cca_class_no,
        )
        for t in types
    }
    assert mapped == EXPECTED
    for t in types:  # the accounts are the template's own rows
        assert t.cost_account.template_ref == f"ca_v1:{t.cost_account.code}"
        assert t.template_key and t.default_book_method == "sl" and t.default_useful_life_months
    assert unmapped_fixed_asset_accounts(org) == []  # 0 unmapped


def test_land_has_no_type_and_is_not_counted_as_unmapped() -> None:
    org = org_with_chart()
    land = account(org, "1600")
    assert land.subtype == "fixed_asset"
    assert not any(t.cost_account_id == land.pk for t in types_of(org))
    assert land not in unmapped_fixed_asset_accounts(org)


def test_every_default_class_exists_in_the_seeded_table() -> None:
    from numo9.assets.models import CCAClass

    for default in DEFAULT_TYPES:
        assert CCAClass.objects.filter(class_no=default.cca_class_no).exists(), default


def test_a_second_install_adds_nothing_and_keeps_renamed_types() -> None:
    org = org_with_chart()
    with org_context(org):
        furniture = AssetType.objects.get(template_key="furniture")
        furniture.name = "Office furniture"
        furniture.save()
    result = install_default_asset_types(org)
    assert (result.created, result.skipped) == ([], [])
    assert len(types_of(org)) == 6


def test_a_deleted_default_type_comes_back_on_install() -> None:
    org = org_with_chart()
    with org_context(org):
        AssetType.objects.get(template_key="vehicles").soft_delete()
    result = install_default_asset_types(org)
    assert [t.template_key for t in result.created] == ["vehicles"]


def test_a_type_whose_accounts_are_missing_is_skipped_and_reported() -> None:
    org = Organisation.objects.create(name="Hand-made chart Ltd.")
    with org_context(org):
        for code, subtype, ref in (
            ("1620", "fixed_asset", "ca_v1:1620"),
            ("1621", "accumulated_amortisation", "ca_v1:1621"),
            ("6500", "amortisation", "ca_v1:6500"),
        ):
            Account(
                organisation=org,
                code=code,
                name_i18n={"en-ca": code},
                subtype=subtype,
                template_ref=ref,
            ).save()
    result = install_default_asset_types(org)
    assert [t.template_key for t in result.created] == ["furniture"]
    assert sorted(result.skipped) == sorted(
        ["computer", "vehicles", "leasehold", "building", "machinery"]
    )


def test_a_type_the_organisation_already_named_is_not_duplicated() -> None:
    org = org_with_chart()
    with org_context(org):
        AssetType.objects.get(template_key="computer").soft_delete()
        mine = AssetType(
            organisation=org,
            name="Computer equipment",
            cost_account=account(org, "1630"),
            accum_dep_account=account(org, "1631"),
            dep_expense_account=account(org, "6500"),
            default_useful_life_months=48,
        )
        mine.save()
    result = install_default_asset_types(org)
    assert result.created == [] and result.skipped == ["computer"]


@pytest.mark.parametrize("province", ["QC", "BC"])
def test_other_provinces_get_the_same_six_types(province: str) -> None:
    org = org_with_chart(f"Province {province} Inc.", province)
    assert len(types_of(org)) == 6
    assert unmapped_fixed_asset_accounts(org) == []


def test_a_new_depreciable_account_without_a_type_is_reported() -> None:
    org = org_with_chart()
    with org_context(org):
        tools = Account(
            organisation=org, code="1670", name_i18n={"en-ca": "Tools"}, subtype="fixed_asset"
        )
        tools.save()
    assert [a.code for a in unmapped_fixed_asset_accounts(org)] == ["1670"]


def test_demo_copies_and_wipes_the_types_with_the_chart() -> None:
    from numo9.demo.seeders import seed_models
    from numo9.ledger.models import Account as LedgerAccount

    tables = seed_models()
    assert tables.index(AssetType) == tables.index(LedgerAccount) + 1  # parents first


def test_the_install_is_its_own_audit_batch_after_the_chart() -> None:
    from numo9.audit.batch import SUMMARY_ACTION
    from numo9.audit.models import AuditEvent

    org = org_with_chart()
    with org_context(org):
        summaries = AuditEvent.objects.filter(organisation=org, action=SUMMARY_ACTION)
        chart = summaries.get(meta__template="ca_v1")  # the chart's own batch stays unique
        types = summaries.get(meta__chart_template="ca_v1")
    assert types.meta["asset_types"] == [d.key for d in DEFAULT_TYPES]
    assert chart.batch_id != types.batch_id
