"""I-01-T07 — the fixed-asset validation service (registration rules).

Acceptance: each invalid combination returns a named field error — the parametrised table below
gives, for one change to a valid asset, the field and the error code expected (and nothing on
other fields). Also: a draft may be incomplete but not inconsistent; check_registration refuses an
incomplete draft without changing it; a valid asset registers; the model refuses to save an
invalid registered asset.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from numo9.assets.models import AssetsError, AssetStatus, FixedAsset, class_on
from numo9.assets.validation import asset_errors, check_registration
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.asset_helpers import default_type, fixed_asset, org_with_chart

pytestmark = pytest.mark.django_db

IN_SERVICE = dt.date(2026, 7, 1)


@pytest.fixture
def org() -> Organisation:
    return org_with_chart("Validation Co.")


def valid(org: Organisation, **changes: Any) -> FixedAsset:
    """An unsaved asset that passes every registration rule, with ``changes`` applied."""
    fields: dict[str, Any] = {
        "number": "FA-9001",
        "name": "Reception desk and shelving",
        "asset_type": default_type(org),
        "purchase_date": dt.date(2026, 6, 20),
        "in_service_date": IN_SERVICE,
        "cost": Decimal("10000.00"),
        "residual_value": Decimal("1600.00"),
        "book_method": "sl",
        "useful_life_months": 84,
        "cca_class": class_on("8", IN_SERVICE),
    }
    fields.update(changes)
    return FixedAsset(organisation=org, **fields)


def codes(errors: dict[str, Any]) -> dict[str, list[str]]:
    return {field: [str(e.code) for e in items] for field, items in errors.items()}


def test_the_valid_asset_has_no_errors(org: Organisation) -> None:
    with org_context(org):
        assert asset_errors(valid(org), registering=True) == {}


CASES: list[tuple[str, dict[str, Any], str, str]] = [
    # (id, changes, field, code)
    ("cost zero", {"cost": Decimal("0")}, "cost", "cost_required"),
    ("cost negative", {"cost": Decimal("-5")}, "cost", "cost_negative"),
    (
        "in service before purchase",
        {"in_service_date": dt.date(2026, 6, 1)},
        "in_service_date",
        "in_service_before_purchase",
    ),
    ("no in-service date", {"in_service_date": None}, "in_service_date", "in_service_required"),
    (
        "SL without life",
        {"useful_life_months": None},
        "useful_life_months",
        "useful_life_required",
    ),
    (
        "SL with a rate",
        {"book_rate": Decimal("20")},
        "book_rate",
        "rate_with_straight_line",
    ),
    (
        "DB without rate",
        {"book_method": "db", "useful_life_months": None},
        "book_rate",
        "book_rate_required",
    ),
    (
        "DB with a life",
        {"book_method": "db", "book_rate": Decimal("20")},
        "useful_life_months",
        "life_with_declining_balance",
    ),
    (
        "rate above 100",
        {"book_method": "db", "book_rate": Decimal("120"), "useful_life_months": None},
        "book_rate",
        "book_rate",
    ),
    ("life zero", {"useful_life_months": 0}, "useful_life_months", "useful_life"),
    ("life too long", {"useful_life_months": 1201}, "useful_life_months", "useful_life"),
    ("unknown method", {"book_method": "xx"}, "book_method", "book_method"),
    (
        "residual above cost",
        {"residual_value": Decimal("10000.01")},
        "residual_value",
        "residual_above_cost",
    ),
    ("residual negative", {"residual_value": Decimal("-1")}, "residual_value", "residual_negative"),
    (
        "opening above amortizable",
        {"opening_accum_dep": Decimal("8400.01")},
        "opening_accum_dep",
        "opening_above_depreciable",
    ),
    (
        "opening negative",
        {"opening_accum_dep": Decimal("-1")},
        "opening_accum_dep",
        "opening_negative",
    ),
    ("no CCA class", {"cca_class": None}, "cca_class", "cca_class_required"),
    ("AII on class 54", {"cca_class": "54", "aii_flag": True}, "aii_flag", "aii_not_eligible"),
    (
        "immediate expensing on class 1",
        {"cca_class": "1", "immediate_expensing": True},
        "immediate_expensing",
        "immediate_expensing_not_eligible",
    ),
    (
        "immediate expensing with AII",
        {"immediate_expensing": True, "aii_flag": True},
        "immediate_expensing",
        "immediate_expensing_with_aii",
    ),
    ("no name", {"name": ""}, "name", "name_required"),
]


@pytest.mark.parametrize(
    ("changes", "field", "code"), [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_each_invalid_combination_returns_a_named_field_error(
    org: Organisation, changes: dict[str, Any], field: str, code: str
) -> None:
    with org_context(org):
        if isinstance(changes.get("cca_class"), str):
            changes = {**changes, "cca_class": class_on(changes["cca_class"], IN_SERVICE)}
        errors = codes(asset_errors(valid(org, **changes), registering=True))
    assert errors == {field: [f"assets.asset.{code}"]}


def test_a_class_not_in_force_on_the_in_service_date_is_refused(org: Organisation) -> None:
    with org_context(org):
        class_53 = class_on("53", dt.date(2025, 6, 30))  # ended 31 Dec 2025
        errors = codes(asset_errors(valid(org, cca_class=class_53), registering=True))
    assert errors == {"cca_class": ["assets.asset.cca_class_not_in_force"]}


def test_errors_on_several_fields_come_together(org: Organisation) -> None:
    with org_context(org):
        errors = codes(
            asset_errors(
                valid(org, cost=Decimal("0"), useful_life_months=None, cca_class=None),
                registering=True,
            )
        )
    assert errors == {
        "cost": ["assets.asset.cost_required"],
        "useful_life_months": ["assets.asset.useful_life_required"],
        "cca_class": ["assets.asset.cca_class_required"],
    }


def test_a_draft_may_be_incomplete_but_not_inconsistent(org: Organisation) -> None:
    incomplete = {"cost": Decimal("0"), "in_service_date": None, "useful_life_months": None}
    with org_context(org):
        assert asset_errors(valid(org, cca_class=None, **incomplete)) == {}  # draft
        errors = codes(asset_errors(valid(org, in_service_date=dt.date(2026, 6, 1))))
    assert errors == {"in_service_date": ["assets.asset.in_service_before_purchase"]}


def test_check_registration_refuses_an_incomplete_draft_without_changing_it(
    org: Organisation,
) -> None:
    draft = fixed_asset(org, cost=Decimal("0"), cca_class=None)
    with org_context(org), pytest.raises(AssetsError) as refused:
        check_registration(draft)
    assert set(refused.value.error_dict) == {"cost", "cca_class"}
    draft.refresh_from_db()
    assert draft.status == AssetStatus.DRAFT


def test_a_complete_asset_registers_and_the_model_refuses_an_invalid_one(
    org: Organisation,
) -> None:
    asset = fixed_asset(org, cca_class=class_on("8", IN_SERVICE))
    with org_context(org):
        check_registration(asset)
        asset.status = AssetStatus.REGISTERED
        asset.save()
        asset.cost = Decimal("0")
        with pytest.raises(AssetsError) as refused:
            asset.save()
    assert [str(e.code) for e in refused.value.error_dict["cost"]] == ["assets.asset.cost_required"]


def test_declining_balance_asset_registers(org: Organisation) -> None:
    with org_context(org):
        van = valid(
            org,
            asset_type=default_type(org, "vehicles"),
            book_method="db",
            book_rate=Decimal("30"),
            useful_life_months=None,
            residual_value=Decimal("0"),
            cca_class=class_on("10", IN_SERVICE),
            aii_flag=True,
        )
        assert asset_errors(van, registering=True) == {}
