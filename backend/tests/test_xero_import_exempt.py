"""T-01-T20 (gap #45) — "exempt on taxable accounts": every REFINED account on Tax Exempt (142)
is listed with a proposed default — the home province's purchase code on expenses, the sales
code on revenue, exempt on bank charges / interest / insurance, 50 % ITC on meals, none on
balance-sheet and payroll accounts."""

from __future__ import annotations

from collections import Counter

import pytest

from numo9.xero_import.mappers.coa import map_chart
from numo9.xero_import.mappers.exempt import exempt_accounts
from numo9.xero_import.mappers.retype import apply_rules
from tests.xero_import_helpers import parsed_fixture

ROWS = parsed_fixture("chart_of_accounts")
LISTED = exempt_accounts(apply_rules(map_chart(ROWS)), ROWS, "ON")
BY_CODE = {item.xero_code: item.default for item in LISTED}


@pytest.mark.gap("gap-45")
def test_142_accounts_listed_with_a_proposed_default() -> None:
    assert len(LISTED) == 142
    assert BY_CODE["5515"] == "purchase.ON.standard"  # advertising
    assert BY_CODE["5590"] == ""  # government fees carry no GST/HST (teardown §5.8)
    assert BY_CODE["5920"] == "purchase.ON.standard"  # travel
    assert BY_CODE["5900"] == "purchase.ON.standard.itc50"  # meals: 50 % ITC
    assert BY_CODE["5560"] == "purchase.exempt" and BY_CODE["5400"] == "purchase.exempt"
    assert BY_CODE["4000"] == "sales.ON.standard" and BY_CODE["4300"] == "sales.exempt"
    assert BY_CODE["1000"] == "" and BY_CODE["2900"] == "" and BY_CODE["5100"] == ""
    assert BY_CODE["820"] == "" and BY_CODE["1720"] == "purchase.ON.standard"


def test_province_and_counts() -> None:
    quebec = {
        i.xero_code: i.default for i in exempt_accounts(apply_rules(map_chart(ROWS)), ROWS, "QC")
    }
    assert quebec["5515"] == "purchase.QC.standard"
    kinds = Counter(BY_CODE.values())
    assert kinds["purchase.ON.standard"] >= 40 and kinds[""] >= 50
