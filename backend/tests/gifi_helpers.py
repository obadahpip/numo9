"""Helpers for the GIFI & T2 export tests (G-07)."""

from __future__ import annotations

from typing import Any

from numo9.ledger.models import Account
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .asset_helpers import account


def sub_account(
    org: Organisation, parent_code: str, code: str, name: str, gifi: str | None = None
) -> Account:
    """A sub-account of template row ``parent_code`` (same type and sub-type)."""
    parent = account(org, parent_code)
    with org_context(org):
        row = Account(
            organisation=org,
            code=code,
            name_i18n={"en-ca": name},
            type=parent.type,
            subtype=parent.subtype,
            parent=parent,
            gifi_id=gifi,
        )
        row.save()
        return row


def new_account(org: Organisation, code: str, name: str, subtype: str, **values: Any) -> Account:
    """A top-level account outside the template (no GIFI unless given)."""
    from numo9.ledger.models import SUBTYPE_TYPE

    with org_context(org):
        row = Account(
            organisation=org,
            code=code,
            name_i18n={"en-ca": name},
            type=SUBTYPE_TYPE[subtype],
            subtype=subtype,
            **values,
        )
        row.save()
        return row


def post(
    org: Organisation,
    lines: list[tuple[Any, str, str]],
    *,
    book: str = "both",
    date: Any = None,
    category: str | None = None,
    **fields: Any,
) -> Any:
    """A posted journal of ``(account or template code, debit, credit)`` lines in ``book``; a
    tax-only journal gives the first line's tax-adjustment ``category``."""
    import datetime as dt
    from decimal import Decimal

    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    with org_context(org):
        spec = JournalSpec(
            date=date or dt.date(2026, 6, 30),
            lines=tuple(
                LineSpec(
                    target if isinstance(target, Account) else account(org, target),
                    debit=Decimal(dr),
                    credit=Decimal(cr),
                    book=book,
                    tax_category=category if index == 0 else None,
                )
                for index, (target, dr, cr) in enumerate(lines)
            ),
            narration=fields.pop("narration", "Trading"),
            **fields,
        )
        return post_journal(spec, organisation=org, caller=fields.pop("caller", None))


def t2_year(org: Organisation, *, meals: str = "1200.25") -> None:
    """The G-07 fixture: one fiscal year (2026) in both books, the books differing by an
    accounting-only amortization (4,000.00) and a tax-only CCA claim (3,000.00).

    Tax book on 31 Dec 2026 — total assets 128,300.25 = total liabilities 68,499.99 + equity
    59,800.26 (shares 10,000.00, retained earnings 25,000.00 + net income 29,800.26 − dividends
    5,000.00); revenue 80,000.50, cost of sales 30,000.00, operating expenses 17,700.24, income
    taxes 2,500.00.
    """
    import datetime as dt

    from numo9.ledger.models import JournalCategory

    jan = dt.date(2026, 1, 1)
    post(
        org,
        [
            ("1010", "100000.00", "0"),
            ("3000", "0", "10000.00"),
            ("3200", "0", "25000.00"),
            ("2700", "0", "65000.00"),
        ],
        date=jan,
    )
    post(org, [("1650", "20000.00", "0"), ("1010", "0", "20000.00")], date=dt.date(2026, 2, 1))
    post(org, [("1010", "80000.50", "0"), ("4000", "0", "80000.50")])
    post(org, [("5000", "30000.00", "0"), ("1010", "0", "30000.00")])
    post(org, [("6010", meals, "0"), ("1010", "0", meals)])
    post(org, [("6130", "12000.00", "0"), ("1010", "0", "12000.00")])
    post(org, [("6020", "500.00", "0"), ("1110", "0", "500.00")])
    post(org, [("6080", "999.99", "0"), ("2010", "0", "999.99")])
    post(org, [("7000", "2500.00", "0"), ("2150", "0", "2500.00")], date=dt.date(2026, 12, 31))
    post(org, [("3300", "5000.00", "0"), ("1010", "0", "5000.00")], date=dt.date(2026, 11, 30))
    post(
        org,
        [("6500", "4000.00", "0"), ("1651", "0", "4000.00")],
        book="accounting",
        date=dt.date(2026, 12, 31),
    )
    post(
        org,
        [("6520", "3000.00", "0"), ("1790", "0", "3000.00")],
        book="tax",
        category="cca",
        journal_type=JournalCategory.TAX_ADJUSTMENT,
        date=dt.date(2026, 12, 31),
    )
