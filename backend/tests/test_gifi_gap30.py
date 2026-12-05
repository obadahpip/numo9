"""G-07-T11 — gap-30 (xero_teardown: 0/139 accounts GIFI-mapped in Xero): the Canadian template
loads with 0 unmapped accounts and the T2 export balances.

- every province's template: the mapper's unmapped list is empty, every account resolves to a code
  that fits it (G-07-T04 rules), so nothing blocks an export;
- the deliverable fixture (two books differing by amortization vs CCA): the export generated from
  the tax book balances (2599 = 3640), ties out to the tax-book trial balance, and its whole-dollar
  GIFI flat file passes the format validator;
- 40 seeded random journals over the template: the export still balances, exact and in dollars.
"""

from __future__ import annotations

import datetime as dt
import random
from decimal import Decimal

import pytest

from numo9.ledger.models import Account
from numo9.ledger.template import PROVINCES, load_template
from numo9.tax.gifi_export import build
from numo9.tax.gifi_mapping import blockers, fit_error, resolve, unmapped
from numo9.tax.gifi_writers import render_gfi, validate_gfi
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .gifi_helpers import post, t2_year
from .period_close_helpers import close_books

pytestmark = [pytest.mark.django_db, pytest.mark.gap("gap-30")]

YEAR_END = dt.date(2026, 12, 31)
D = Decimal

#: Template accounts a plain journal may use (no contact, tracking or attachment required).
CODES = (
    "1010", "1300", "1310", "1500", "1620", "1650", "1700", "1800", "2010", "2150",
    "2310", "2700", "2710", "3000", "3100", "3300", "4000", "4010", "4500", "4530", "5000",
    "5010", "6000", "6010", "6030", "6080", "6130", "6200", "6300", "6500", "7000",
)  # fmt: skip


@pytest.mark.parametrize("province", sorted(PROVINCES))
def test_template_loads_with_0_unmapped(province: str) -> None:
    org = Organisation.objects.create(name=f"Gap 30 {province}")
    with org_context(org):
        load_template(org, province)
    assert unmapped(org, YEAR_END) == []
    resolved = resolve(org, YEAR_END)
    accounts = list(Account._base_manager.filter(organisation=org))
    assert accounts and len(resolved) == len(accounts)
    for account in accounts:
        found = resolved[account.pk]
        assert found.code is not None and found.source == "account", account.code
        assert account.gifi is not None and fit_error(account, account.gifi) is None, account.code
    assert blockers(org, YEAR_END) == []


def test_export_balances_to_the_tax_book() -> None:
    books = close_books()
    org = books["org"]
    t2_year(org)
    export = build(org, YEAR_END)
    assert export.ready
    assert export.amount("2599") == export.amount("3640") == D("128300.25")
    assert all(row.difference == D("0.00") for row in export.tie_out)
    assert export.amount("8670") == D(
        "3000.00"
    )  # the tax book's CCA, not the 4,000.00 amortization
    dollars = build(org, YEAR_END, whole_dollars=True)
    assert dollars.ready and validate_gfi(render_gfi(dollars)) == []


def test_random_ledgers_export_balanced() -> None:
    books = close_books()
    org = books["org"]
    rng = random.Random(30)  # noqa: S311 — reproducible test data, not cryptography
    plain = set(
        Account._base_manager.filter(
            organisation=org,
            require_contact=False,
            require_tracking=False,
            require_attachment=False,
            require_project=False,
        ).values_list("code", flat=True)
    )
    codes = [code for code in CODES if code in plain]
    assert len(codes) > 20
    for _ in range(40):
        debit, credit = rng.sample(codes, 2)
        amount = f"{rng.randint(1, 5_000_000) / 100:.2f}"
        day = dt.date(2026, rng.randint(1, 12), rng.randint(1, 28))
        post(org, [(debit, amount, "0"), (credit, "0", amount)], date=day)
    exact = build(org, YEAR_END)
    assert exact.ready, (exact.checks, exact.tie_out)
    dollars = build(org, YEAR_END, whole_dollars=True)
    assert dollars.balanced and abs(dollars.rounding) <= D("20")
    assert validate_gfi(render_gfi(dollars)) == []
