"""H-04-T04 — the adjustment reason catalogue: the six system reasons seeded once per
organisation with their default accounts (Inventory adjustments 5040 for count, damage, expiry,
write-down and other; Conversion balances suspense for opening stock), translated names, codes
unique, a reason without an account falling back to its default when posted."""

from __future__ import annotations

import pytest
from django.db import IntegrityError, transaction
from django.utils import translation

from numo9.inventory.models import AdjustmentReason
from numo9.inventory.reasons import ensure_reasons, reason_account
from numo9.ledger.template import load_template
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

pytestmark = pytest.mark.django_db


@pytest.fixture
def org() -> Organisation:
    made = Organisation.objects.create(name="Maple & Pine Supply Co.")
    with org_context(made):
        load_template(made, "ON")
    return made


def test_seed_loads_six_reasons_with_default_accounts(org: Organisation) -> None:
    reasons = ensure_reasons(org)
    assert [r.code for r in reasons] == [
        "count",
        "damage",
        "expiry",
        "write_down",
        "opening",
        "other",
    ]
    accounts = {r.code: getattr(r.account, "code", None) for r in reasons}
    assert accounts == {
        "count": "5040",
        "damage": "5040",
        "expiry": "5040",
        "write_down": "5040",
        "opening": "2900",
        "other": "5040",
    }
    assert all(r.is_system for r in reasons)
    assert len(ensure_reasons(org)) == 6  # idempotent
    with org_context(org):
        assert AdjustmentReason.objects.count() == 6


def test_names_are_translated_and_codes_unique(org: Organisation) -> None:
    ensure_reasons(org)
    with org_context(org):
        damage = AdjustmentReason.objects.get(code="damage")
        assert damage.label == "Damage"
        with translation.override("fr-ca"):
            assert damage.label  # a translated (or source) name, never empty
        with pytest.raises(IntegrityError), transaction.atomic():
            AdjustmentReason(organisation=org, code="damage", name="Again").save()
        with pytest.raises(IntegrityError), transaction.atomic():
            AdjustmentReason(organisation=org, code="Bad Code", name="x").save()


def test_fresh_organisation_without_chart_gets_reasons_and_accounts_on_posting() -> None:
    bare = Organisation.objects.create(name="Bare Ltd.")
    reasons = {r.code: r for r in ensure_reasons(bare)}
    assert reasons["damage"].account is None
    with org_context(bare):
        account = reason_account(reasons["damage"])
    assert account.subtype == "cost_of_sales"  # provisioned 5000 Cost of goods sold (H-01-T08)


def test_inventory_activation_seeds_the_reasons() -> None:
    from numo9.entitlements.activation import handlers_for

    names = [h.__name__ for h in handlers_for("inventory")]
    assert "_seed_reasons" in names
