"""A small two-book ledger for the sheets' ledger-function tests (L-02).

Maple Bakery Inc., fiscal 2026: sales and expenses in both books, a book-tax difference
(amortization 1,000 in the accounting book, CCA-like 1,500 in the tax book), a reversed sale, a
draft that never counts and a sale in 2027 outside the year.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from numo9.ledger.models import Account, Book, JournalEntry, JournalLine, JournalStatus
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.tenancy.models import Organisation
from tests.ledger_helpers import account, post_for_test

D = Decimal
YEAR_END = dt.date(2026, 12, 31)


@dataclass
class Ledger:
    organisation: Organisation
    acc: dict[str, Account]


def post(*lines: LineSpec, date: dt.date) -> JournalEntry:
    entry: JournalEntry = post_for_test(JournalSpec(date=date, lines=lines))
    return entry


def build_ledger(org: Organisation) -> Ledger:
    """The fixture ledger (module docstring); call inside ``org_context(org)``."""
    acc = {
        "cash": account(org, "1000", "Chequing", subtype="bank"),
        "equipment": account(org, "1800", "Equipment", subtype="fixed_asset"),
        "accum": account(
            org, "1810", "Accumulated amortization", subtype="accumulated_amortisation"
        ),
        "hst": account(org, "2200", "HST payable", subtype="sales_tax_control"),
        "sales": account(org, "4000", "Sales", subtype="revenue"),
        "rent": account(org, "5000", "Rent", subtype="operating_expense"),
        "supplies": account(org, "5100", "Supplies", subtype="operating_expense"),
        "amort": account(org, "6400", "Amortization", subtype="amortisation"),
    }
    post(
        LineSpec(acc["cash"], debit=D("11300.00")),
        LineSpec(acc["sales"], credit=D("10000.00")),
        LineSpec(acc["hst"], credit=D("1300.00")),
        date=dt.date(2026, 3, 15),
    )
    post(
        LineSpec(acc["rent"], debit=D("2400.00")),
        LineSpec(acc["cash"], credit=D("2400.00")),
        date=dt.date(2026, 3, 31),
    )
    post(
        LineSpec(acc["supplies"], debit=D("315.40")),
        LineSpec(acc["cash"], credit=D("315.40")),
        date=dt.date(2026, 6, 30),
    )
    post(
        LineSpec(acc["equipment"], debit=D("6000.00")),
        LineSpec(acc["cash"], credit=D("6000.00")),
        date=dt.date(2026, 7, 2),
    )
    post(
        LineSpec(acc["amort"], debit=D("1000.00"), book=Book.ACCOUNTING),
        LineSpec(acc["accum"], credit=D("1000.00"), book=Book.ACCOUNTING),
        LineSpec(acc["amort"], debit=D("1500.00"), book=Book.TAX),
        LineSpec(acc["accum"], credit=D("1500.00"), book=Book.TAX),
        date=YEAR_END,
    )
    sale = post(
        LineSpec(acc["cash"], debit=D("500.00")),
        LineSpec(acc["sales"], credit=D("500.00")),
        date=dt.date(2026, 9, 1),
    )
    post_for_test(
        JournalSpec(
            date=dt.date(2026, 9, 2),
            type="reversal",
            lines=[
                LineSpec(acc["cash"], credit=D("500.00")),
                LineSpec(acc["sales"], debit=D("500.00")),
            ],
        ),
        reversal_of=sale,
    )
    draft = JournalEntry(organisation=org, date=dt.date(2026, 10, 1), status=JournalStatus.DRAFT)
    draft.save()
    JournalLine(entry=draft, line_no=1, account=acc["cash"], debit=D("999.00")).save()
    JournalLine(entry=draft, line_no=2, account=acc["sales"], credit=D("999.00")).save()
    post(
        LineSpec(acc["cash"], debit=D("50.00")),
        LineSpec(acc["sales"], credit=D("50.00")),
        date=dt.date(2027, 1, 5),
    )
    return Ledger(org, acc)


def person_with(org: Organisation, keys: list[str], email: str = "riley@maple.ca") -> Any:
    """A member of ``org`` (employee: self-service only) given a custom role with ``keys``."""
    from numo9.accounts.models import User
    from numo9.rbac.models import Role, RoleAssignment, RolePermission, RoleScope
    from numo9.tenancy.models import OrganisationMember

    user = User.objects.create_user(email, name=email.split("@")[0].title())
    OrganisationMember.objects.create(organisation=org, user=user, role="employee")
    role = Role(scope=RoleScope.ORGANISATION, organisation=org, name=f"Custom {email}")
    role.save()
    RolePermission.objects.bulk_create([RolePermission(role=role, permission=k) for k in keys])
    RoleAssignment.objects.create(role=role, user=user, organisation=org)
    return user
