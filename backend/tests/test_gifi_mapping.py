"""G-07-T02 — Account → GIFI mapping with an effective date; sub-accounts inherit the parent's.

Acceptance: a sub-account inherits its parent's mapping. Also: the base mapping is the account's
own GIFI code; a dated mapping applies from its date on (a mid-year change: the mapping in force
on the export date); a sub-account's own code overrides; a renumbered account keeps its mapping;
one mapping per account and date; totals and unknown codes are refused.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import IntegrityError, transaction

from numo9.tax.gifi_mapping import GifiError, resolve, resolve_account, set_mapping
from numo9.tax.gifi_models import GifiMapping
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import account, org_with_chart
from .gifi_helpers import sub_account

pytestmark = pytest.mark.django_db

YEAR_END = dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Organisation:
    return org_with_chart()


def test_template_accounts_resolve_to_their_base_code(org: Organisation) -> None:
    resolved = resolve(org, YEAR_END)
    meals = account(org, "6010")
    assert resolved[meals.pk].code == "8523" and resolved[meals.pk].source == "account"
    assert all(item.code for item in resolved.values())  # gap-30: the template maps everything


def test_sub_account_inherits_parent_mapping(org: Organisation) -> None:
    child = sub_account(org, "6010", "6011", "Client meals")
    grandchild = sub_account(org, "6010", "6012", "Staff meals")
    with org_context(org):
        grandchild.parent = child
        grandchild.save()
    found = resolve(org, YEAR_END)
    parent = account(org, "6010")
    assert found[child.pk].code == "8523" and found[child.pk].source == "inherited"
    assert found[child.pk].from_account_id == parent.pk
    assert found[grandchild.pk].code == "8523"
    assert found[grandchild.pk].from_account_id == parent.pk


def test_sub_account_own_code_overrides(org: Organisation) -> None:
    child = sub_account(org, "6200", "6201", "Travel – conferences", gifi="8523")
    found = resolve_account(child, YEAR_END)
    assert (found.code, found.source) == ("8523", "account")


def test_dated_mapping_applies_from_its_date(org: Organisation) -> None:
    consulting = account(org, "6180")  # base 8863
    set_mapping(consulting, "8860", dt.date(2026, 7, 1))  # professional fees from July
    assert resolve_account(consulting, dt.date(2026, 6, 30)).code == "8863"
    on_year_end = resolve_account(consulting, YEAR_END)
    assert (on_year_end.code, on_year_end.source) == ("8860", "mapping")
    assert on_year_end.effective_from == dt.date(2026, 7, 1)
    set_mapping(consulting, "8862", dt.date(2026, 10, 1))
    assert resolve_account(consulting, YEAR_END).code == "8862"
    assert resolve_account(consulting, dt.date(2026, 8, 1)).code == "8860"


def test_sub_account_inherits_parent_dated_mapping(org: Organisation) -> None:
    child = sub_account(org, "6180", "6181", "IT consulting")
    set_mapping(account(org, "6180"), "8860", dt.date(2026, 7, 1))
    found = resolve_account(child, YEAR_END)
    assert (found.code, found.source) == ("8860", "inherited")
    assert resolve_account(child, dt.date(2026, 1, 31)).code == "8863"


def test_same_date_replaces_and_base_mapping_without_date(org: Organisation) -> None:
    rent = account(org, "6130")
    set_mapping(rent, "8910", dt.date(2026, 1, 1))
    set_mapping(rent, "8911", dt.date(2026, 1, 1))
    with org_context(org):
        assert GifiMapping.objects.filter(account=rent).count() == 1
    set_mapping(rent, "8912")  # the base mapping: the account's own code
    rent.refresh_from_db()
    assert rent.gifi_id == "8912"
    assert resolve_account(rent, dt.date(2025, 12, 31)).code == "8912"
    with org_context(org), pytest.raises(IntegrityError), transaction.atomic():
        GifiMapping.objects.bulk_create(
            [
                GifiMapping(
                    organisation=org,
                    account=rent,
                    gifi_id="8910",
                    effective_from=dt.date(2026, 1, 1),
                )
            ]
        )


def test_renumbered_account_keeps_mapping(org: Organisation) -> None:
    rent = account(org, "6130")
    set_mapping(rent, "8910", dt.date(2026, 1, 1))
    with org_context(org):
        rent.code = "6135"
        rent.save()
    assert resolve_account(rent, YEAR_END).code == "8910"


@pytest.mark.parametrize(
    ("code", "error"), [("2599", "tax.gifi.total"), ("1234", "tax.gifi.unknown")]
)
def test_totals_and_unknown_codes_refused(org: Organisation, code: str, error: str) -> None:
    with pytest.raises(GifiError) as raised:
        set_mapping(account(org, "6130"), code, dt.date(2026, 1, 1))
    assert raised.value.code == error
