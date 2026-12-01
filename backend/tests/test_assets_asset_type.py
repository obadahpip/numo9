"""I-01-T04 — ``AssetType``: an organisation's kind of asset tied to its chart of accounts.

Acceptance: saving with a non-asset cost account is refused with a field error. Also: the
accumulated-amortization and expense accounts must be of their kind, of this organisation and
active; the book defaults follow the method rules (straight-line needs a life, declining balance
a rate); the default CCA class must exist; names are unique in the organisation; row-level
security on the table.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from numo9.assets.models import AssetsError, AssetType
from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.asset_helpers import account, asset_type, org_with_chart
from tests.item_helpers import ordinary_role, raw_count, rls_flags

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    return org_with_chart()


def codes_of(error: AssetsError, field: str) -> list[str]:
    return [str(e.code) for e in error.error_dict[field]]


def test_a_type_with_template_accounts_saves(org: Organisation) -> None:
    fittings = asset_type(org, "Shop fittings", default_cca_class_no="8")
    assert fittings.pk and fittings.template_key == ""
    assert (fittings.cost_account.code, fittings.accum_dep_account.code) == ("1620", "1621")
    assert fittings.dep_expense_account.code == "6500"


# ---- acceptance: account types --------------------------------------------------------------


@pytest.mark.parametrize("code", ["6500", "1000", "2100", "1611"])
def test_a_non_asset_cost_account_is_refused_with_a_field_error(
    org: Organisation, code: str
) -> None:
    with pytest.raises(AssetsError) as refused:
        asset_type(org, cost=code)
    assert codes_of(refused.value, "cost_account") == ["assets.asset_type.cost_account_type"]
    assert account(org, code).code in str(refused.value)


def test_an_intangible_cost_account_is_accepted(org: Organisation) -> None:
    software = asset_type(org, "Software", cost="1730", accum="1731", expense="6510")
    assert software.cost_account.subtype == "intangible"


@pytest.mark.parametrize("code", ["1620", "6500"])
def test_the_accumulated_account_must_be_accumulated_amortization(
    org: Organisation, code: str
) -> None:
    with pytest.raises(AssetsError) as refused:
        asset_type(org, accum=code)
    assert codes_of(refused.value, "accum_dep_account") == [
        "assets.asset_type.accum_dep_account_type"
    ]


@pytest.mark.parametrize("code", ["1621", "4000", "1620"])
def test_the_expense_account_must_be_an_expense(org: Organisation, code: str) -> None:
    with pytest.raises(AssetsError) as refused:
        asset_type(org, expense=code)
    assert codes_of(refused.value, "dep_expense_account") == [
        "assets.asset_type.dep_expense_account_type"
    ]


def test_every_account_is_required(org: Organisation) -> None:
    with pytest.raises(AssetsError) as refused:
        asset_type(org, cost="", accum="", expense="")
    assert set(refused.value.error_dict) == {
        "cost_account",
        "accum_dep_account",
        "dep_expense_account",
    }


def test_another_organisations_account_is_refused(org: Organisation) -> None:
    other = org_with_chart("Northern Lights Ltd.")
    with org_context(org):
        row = AssetType(
            organisation=org,
            name="Borrowed",
            cost_account=account(other, "1620"),
            accum_dep_account=account(org, "1621"),
            dep_expense_account=account(org, "6500"),
            default_useful_life_months=60,
        )
        with pytest.raises(AssetsError) as refused:
            row.save()
    assert codes_of(refused.value, "cost_account") == ["assets.asset_type.cost_account"]


def test_an_archived_account_is_refused(org: Organisation) -> None:
    Account._base_manager.filter(pk=account(org, "1650").pk).update(status="archived")
    with pytest.raises(AssetsError) as refused:
        asset_type(org, cost="1650", accum="1651")
    assert codes_of(refused.value, "cost_account") == ["assets.asset_type.cost_account_archived"]


# ---- book defaults and CCA class -------------------------------------------------------------


@pytest.mark.parametrize(
    ("values", "field", "code"),
    [
        (
            {"default_book_method": "sl", "default_useful_life_months": None},
            "default_useful_life_months",
            "assets.asset_type.useful_life_required",
        ),
        (
            {"default_book_method": "db", "default_book_rate": None},
            "default_book_rate",
            "assets.asset_type.book_rate_required",
        ),
        (
            {"default_book_method": "db", "default_book_rate": Decimal("150")},
            "default_book_rate",
            "assets.asset_type.book_rate",
        ),
        (
            {"default_useful_life_months": 0},
            "default_useful_life_months",
            "assets.asset_type.useful_life",
        ),
        ({"default_book_method": "xx"}, "default_book_method", "assets.asset_type.book_method"),
        ({"default_cca_class_no": "99.9"}, "default_cca_class_no", "assets.asset_type.cca_class"),
    ],
)
def test_book_defaults_and_cca_class_rules(
    org: Organisation, values: dict[str, Any], field: str, code: str
) -> None:
    with pytest.raises(AssetsError) as refused:
        asset_type(org, **values)
    assert codes_of(refused.value, field) == [code]


def test_declining_balance_defaults(org: Organisation) -> None:
    van = asset_type(
        org,
        "Delivery vans",
        cost="1640",
        accum="1641",
        default_book_method="db",
        default_book_rate=Decimal("30"),
        default_useful_life_months=None,
        default_cca_class_no="10",
    )
    assert (van.default_book_method, van.default_book_rate) == ("db", Decimal("30"))


# ---- names and tenancy ----------------------------------------------------------------------


def test_names_are_unique_in_the_organisation_case_ignored(org: Organisation) -> None:
    asset_type(org, "Shop  fittings")
    with pytest.raises(AssetsError) as refused:
        asset_type(org, "shop fittings")
    assert codes_of(refused.value, "name") == ["assets.asset_type.name_taken"]
    other = org_with_chart("Northern Lights Ltd.")
    assert asset_type(other, "Shop fittings").pk


def test_the_database_refuses_a_duplicate_name(org: Organisation) -> None:
    first = asset_type(org, "Shop fittings")
    with org_context(org), transaction.atomic(), pytest.raises(IntegrityError):
        AssetType.objects.bulk_create(
            [
                AssetType(
                    organisation=org,
                    name="SHOP FITTINGS",
                    cost_account=first.cost_account,
                    accum_dep_account=first.accum_dep_account,
                    dep_expense_account=first.dep_expense_account,
                )
            ]
        )


def test_row_level_security_and_scoped_manager(org: Organisation) -> None:
    assert rls_flags("assets_assettype") == (True, True)
    other = org_with_chart("Northern Lights Ltd.")
    asset_type(other, "Theirs")
    asset_type(org, "Ours")
    with org_context(org):
        names = set(AssetType.objects.values_list("name", flat=True))
        assert "Ours" in names and "Theirs" not in names
        expected = AssetType.objects.count()
        with ordinary_role():
            assert raw_count("assets_assettype") == expected


def test_tenant_sweep_factory_makes_a_type_in_each_organisation() -> None:
    from numo9.tenancy.sweep import make_row

    first = Organisation.objects.create(name="Sweep one")
    second = Organisation.objects.create(name="Sweep two")
    one, two = make_row(AssetType, first), make_row(AssetType, second)
    assert (one.organisation_id, two.organisation_id) == (first.pk, second.pk)
    with org_context(first):
        assert list(AssetType.objects.values_list("pk", flat=True)) == [one.pk]
