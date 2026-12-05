"""Helpers for the corporate tax tests (G-08)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def profile(
    org: Organisation, allocations: list[tuple[str, str]] | None = None, **values: Any
) -> Any:
    """Save the organisation's tax profile (percent values as strings)."""
    from numo9.corptax.profile import save_profile

    cleaned = {
        key: Decimal(str(value)) if key.startswith("business_limit") else value
        for key, value in values.items()
    }
    pairs = None if allocations is None else [(p, Decimal(v)) for p, v in allocations]
    return save_profile(org, cleaned, pairs)


def journal(
    org: Organisation,
    lines: list[tuple[str, str, str, str] | tuple[str, str, str, str, str]],
    *,
    date: Any = None,
    **fields: Any,
) -> Any:
    """A posted journal of template accounts ``(code, debit, credit, book[, category])``."""
    import datetime as dt

    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    from .asset_helpers import account

    caller = fields.pop("caller", None)
    with org_context(org):
        spec = JournalSpec(
            date=date or dt.date(2026, 6, 30),
            lines=tuple(
                LineSpec(
                    account(org, row[0]),
                    debit=Decimal(row[1]),
                    credit=Decimal(row[2]),
                    book=row[3],
                    tax_category=row[4] if len(row) > 4 else None,
                )
                for row in lines
            ),
            narration=fields.pop("narration", "Trading"),
            **fields,
        )
        return post_journal(spec, organisation=org, caller=caller)


def t2_books(org: Organisation, year: int = 2026) -> None:
    """The T2 fixture's ledger (G-08-T05, T18): accounting NI 180,000.00 — sales 200,000.00,
    office supplies 5,000.00, meals 3,000.00, book amortization 12,000.00 (accounting book only,
    category Amortization add-back) — a tax adjustment adding back half the meals (1,500.00,
    line 121) and one claiming CCA 15,000.00 (line 403): net income for tax 178,500.00."""
    import datetime as dt

    day = dt.date(year, 6, 30)
    end = dt.date(year, 12, 31)
    journal(org, [("1010", "200000.00", "0", "both"), ("4000", "0", "200000.00", "both")], date=day)
    journal(org, [("6080", "5000.00", "0", "both"), ("1010", "0", "5000.00", "both")], date=day)
    journal(org, [("6010", "3000.00", "0", "both"), ("1010", "0", "3000.00", "both")], date=day)
    journal(
        org,
        [
            ("6500", "12000.00", "0", "accounting", "amortization"),
            ("1621", "0", "12000.00", "accounting"),
        ],
        date=end,
        narration="Book amortization",
    )
    journal(
        org,
        [
            ("3200", "1500.00", "0", "tax"),
            ("6010", "0", "1500.00", "tax", "meals_entertainment"),
        ],
        date=end,
        journal_type="tax_adjustment",
        narration="50 % of meals",
    )
    journal(
        org,
        [("6520", "15000.00", "0", "tax", "cca"), ("1790", "0", "15000.00", "tax")],
        date=end,
        journal_type="tax_adjustment",
        narration="CCA",
    )
