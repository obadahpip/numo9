"""T-01-T15 — CoA mapper: REFINED's 142 accounts (139 active) all map — 0 unmapped types —
with codes normalised, archived accounts with a balance kept active then archived, and Xero's
system accounts on Numo9's system roles."""

from __future__ import annotations

import datetime as dt
from collections import Counter

import pytest

from numo9.ledger.models import AccountSubtype, AccountType
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from numo9.xero_import.mappers.coa import TYPE_TABLE, map_account, map_chart, propose_accounts
from numo9.xero_import.models import ImportBatch, MappingDecision
from numo9.xero_import.schemas import XERO_ACCOUNT_TYPES
from tests.xero_import_helpers import parsed_fixture

ROWS = parsed_fixture("chart_of_accounts")


def test_refined_139_active_accounts_map_with_no_unmapped_type() -> None:
    mappings = map_chart(ROWS)
    assert len(mappings) == 142
    assert sum(1 for m in mappings if m.status == "active" and not m.archive_after_import) == 139
    assert all(
        m.type in AccountType.values and m.subtype in AccountSubtype.values for m in mappings
    )
    assert set(XERO_ACCOUNT_TYPES.values()) <= set(TYPE_TABLE)  # every Xero type has a row
    kinds = Counter(m.subtype for m in mappings)
    assert kinds["accumulated_amortisation"] == 9 and kinds["fixed_asset"] == 12
    by_code = {m.code: m for m in mappings}
    assert by_code["3400"].subtype == "share_capital" and by_code["3550"].subtype == "dividends"
    assert (
        by_code["7050"].subtype == "income_tax" and by_code["5000"].subtype == "operating_expense"
    )
    assert by_code["1000"].balance == "-994.17"


def test_system_accounts_take_numo9_roles() -> None:
    by_code = {m.code: m for m in map_chart(ROWS)}
    roles = {
        code: by_code[code].system_role
        for code in ("610", "800", "801", "803", "820", "840", "860", "877", "960")
    }
    assert roles == {
        "610": "ar",
        "800": "ap",
        "801": "unpaid_expense_claims",
        "803": "wages_payable",
        "820": "gst_hst_payable",
        "840": "suspense_conversion",
        "860": "rounding",
        "877": "",
        "960": "retained_earnings",
    }
    assert (by_code["820"].subtype, by_code["803"].subtype) == (
        "sales_tax_control",
        "payroll_liability",
    )
    assert (by_code["960"].type, by_code["860"].type) == ("equity", "expense")


def test_codes_and_archived_accounts() -> None:
    mapped = map_account({"code": " 12 34a ", "name": "x", "type": "bank"})
    assert (mapped.code, mapped.subtype) == ("1234A", "bank")
    by_code = {m.code: m for m in map_chart(ROWS)}
    assert by_code["1230"].status == "active" and by_code["1230"].archive_after_import
    assert "120.00" in " ".join(by_code["1230"].reasons)
    assert by_code["4520"].status == "archived" and not by_code["4520"].archive_after_import


@pytest.mark.django_db
def test_decisions_written_with_reasons() -> None:
    org = Organisation.objects.create(name="Refined Interiors Inc.")
    with org_context(org):
        batch = ImportBatch.objects.create(organisation=org, conversion_date=dt.date(2026, 7, 1))
        decisions = propose_accounts(batch, ROWS)
        assert len(decisions) == MappingDecision.objects.filter(kind="account").count() == 142
        petty = MappingDecision.objects.get(kind="account", source_key="1000")
        assert petty.suggestion["subtype"] == "current_asset" and "Current asset" in petty.reason
