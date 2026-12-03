"""Helpers for the CCA claim tests (I-03): UCC pools with stored figures.

The pool figures (additions, dispositions, half-year / AII adjustment, maximum CCA, closing UCC,
recapture, terminal loss) are computed by I-03-T05 and T07 … T10, T16, built after the I-05
disposals; until then the tests set them, as these helpers do."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation


def pool(org: Organisation, tax_year: int = 2026, class_no: str = "8", **values: Any) -> Any:
    """A saved pool; amounts as strings or Decimals. Its figures are ``entered`` (not computed
    from the register, I-03-T05) unless ``entered=False``."""
    from numo9.assets.models import CCAPool

    entered = bool(values.pop("entered", True))
    amounts = {key: Decimal(str(value)) for key, value in values.items() if key != "opening_source"}
    with org_context(org):
        row = CCAPool(
            organisation=org, tax_year=tax_year, class_no=class_no, entered=entered, **amounts
        )
        if "opening_source" in values:
            row.opening_source = values["opening_source"]
        row.save()
        return row


def claim_set(org: Organisation, tax_year: int = 2026, **values: Any) -> Any:
    """A saved draft claim set for the tax year (dates from the organisation's year end)."""
    from numo9.assets.models import CCAClaimSet
    from numo9.assets.tax_year import TaxYear

    year = TaxYear.of(org, tax_year, values.pop("first_day", None))
    with org_context(org):
        row = CCAClaimSet(
            organisation=org,
            tax_year=tax_year,
            year_start=year.start,
            year_end=year.end,
            **values,
        )
        row.save()
        return row


def journal(
    org: Organisation,
    lines: list[tuple[str, str, str]],
    *,
    book: str = "both",
    date: Any = None,
    **fields: Any,
) -> Any:
    """A posted journal of template accounts ``(code, debit, credit)`` in ``book``."""
    import datetime as dt

    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec

    from .asset_helpers import account

    with org_context(org):
        spec = JournalSpec(
            date=date or dt.date(2026, 6, 30),
            lines=tuple(
                LineSpec(account(org, code), debit=Decimal(dr), credit=Decimal(cr), book=book)
                for code, dr, cr in lines
            ),
            narration=fields.pop("narration", "Trading"),
            **fields,
        )
        return post_journal(spec, organisation=org, caller=fields.pop("caller", None))


def ni_500(org: Organisation) -> None:
    """Net income 500.00 in both books for 2026: sales 1,500.00, office supplies 1,000.00."""
    journal(org, [("1010", "1500.00", "0"), ("4000", "0", "1500.00")])
    journal(org, [("6080", "1000.00", "0"), ("1010", "0", "1000.00")])


def full_claim_pools(org: Organisation, tax_year: int = 2026) -> list[Any]:
    """The deliverable's fixture: Class 8 (10,000.00 added, half-year, max 1,000.00) and Class 10
    (opening 2,666.67, max 800.00) — maximum CCA 1,800.00, both claimed in full."""
    return [
        pool(
            org,
            tax_year,
            "8",
            additions="10000.00",
            adjustments="-5000.00",
            max_cca="1000.00",
            claim="1000.00",
            closing_ucc="9000.00",
        ),
        pool(
            org,
            tax_year,
            "10",
            opening_ucc="2666.67",
            opening_source="entered",
            max_cca="800.00",
            claim="800.00",
            closing_ucc="1866.67",
        ),
    ]
