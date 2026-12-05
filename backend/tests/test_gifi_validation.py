"""G-07-T04 — GIFI range validation (balance sheet vs income statement) and the unmapped blocker
list.

Acceptance: revenue mapped to 1000 is refused. Also: an expense can't map into the balance sheet
nor an asset into the income statement; inside the range the section must fit the type; the
"Unmapped" list holds every active account without a mapping; the export blockers are the accounts
with a tax-book figure for the year that are unmapped or whose mapping no longer fits.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from numo9.ledger.models import GifiCode
from numo9.tax.gifi_mapping import GifiError, blockers, set_mapping, unmapped
from numo9.tax.gifi_models import GifiMapping
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import account, org_with_chart
from .gifi_helpers import new_account, post, sub_account

pytestmark = pytest.mark.django_db

YEAR_END = dt.date(2026, 12, 31)


@pytest.fixture
def org() -> Organisation:
    return org_with_chart()


@pytest.mark.parametrize("effective_from", [None, dt.date(2026, 1, 1)])
def test_revenue_mapped_to_1000_refused(org: Organisation, effective_from: dt.date | None) -> None:
    with pytest.raises(GifiError) as raised:
        set_mapping(account(org, "4000"), "1000", effective_from)
    assert raised.value.code == "tax.gifi.range"
    assert "8000 to 9999" in raised.value.messages[0]
    with org_context(org):
        assert not GifiMapping.objects.exists()
    assert account(org, "4000").gifi_id == "8000"


@pytest.mark.parametrize(
    ("template_code", "gifi", "error"),
    [
        ("6010", "3600", "tax.gifi.range"),  # expense → retained earnings
        ("1100", "8000", "tax.gifi.range"),  # receivable → sales
        ("2000", "3500", "tax.gifi.section"),  # payable → common shares
        ("1010", "2621", "tax.gifi.section"),  # bank → trade payables
        ("4000", "8320", "tax.gifi.section"),  # revenue → cost of sales
    ],
)
def test_range_and_section(org: Organisation, template_code: str, gifi: str, error: str) -> None:
    with pytest.raises(GifiError) as raised:
        set_mapping(account(org, template_code), gifi, dt.date(2026, 1, 1))
    assert raised.value.code == error


def test_codes_that_fit_are_accepted(org: Organisation) -> None:
    set_mapping(account(org, "4530"), "7000", dt.date(2026, 1, 1))  # OCI on a revenue account
    set_mapping(account(org, "1010"), "1003", dt.date(2026, 1, 1))
    set_mapping(account(org, "3300"), "3701", dt.date(2026, 1, 1))  # cash dividends


def test_unmapped_list(org: Organisation) -> None:
    assert unmapped(org, YEAR_END) == []
    loose = new_account(org, "6995", "Sundry", "operating_expense")
    child = sub_account(org, "6010", "6011", "Client meals")  # inherits: mapped
    archived = new_account(org, "6996", "Old sundry", "operating_expense", status="archived")
    assert [a.code for a in unmapped(org, YEAR_END)] == ["6995"]
    set_mapping(loose, "9270")
    assert unmapped(org, YEAR_END) == []
    assert child.pk and archived.pk


def test_blockers_are_accounts_with_a_figure(org: Organisation) -> None:
    sundry = new_account(org, "6995", "Sundry", "operating_expense")
    new_account(org, "6997", "Unused", "operating_expense")  # unmapped, no figure: not a blocker
    post(org, [(sundry, "120.00", "0"), ("1010", "0", "120.00")])
    found = blockers(org, YEAR_END)
    assert [(b.account.code, b.reason, b.amount) for b in found] == [
        ("6995", "unmapped", Decimal("120.00"))
    ]
    # A figure in the accounting book only is not in the tax book: no blocker.
    lonely = new_account(org, "6998", "Book only", "operating_expense")
    post(org, [(lonely, "10.00", "0"), ("1010", "0", "10.00")], book="accounting")
    assert [b.account.code for b in blockers(org, YEAR_END)] == ["6995"]
    set_mapping(sundry, "9270")
    assert blockers(org, YEAR_END) == []


def test_retired_code_is_an_invalid_blocker(org: Organisation) -> None:
    post(org, [("6000", "50.00", "0"), ("1010", "0", "50.00")])
    GifiCode.objects.filter(code="8521").update(retired_in="RC4088(E) Rev. 24")
    found = blockers(org, YEAR_END)
    assert [(b.account.code, b.reason, b.gifi) for b in found] == [("6000", "invalid", "8521")]
    assert found[0].detail
