"""Helpers for the CCA claim tests (I-03): UCC pools.

``pool()`` stores a pool with its figures **entered** (as a conversion brings in a filed Schedule
8; the computation leaves it alone). ``full_claim_pools()`` builds the deliverable's fixture from
the register and lets the computation (I-03-T05 … T10, T16) work its figures out."""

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
    """The deliverable's fixture, **computed from the register** (I-03-T05 …, T16): Class 8 — a
    10,000.00 desk in service on 1 July (half-year rule) → max 1,000.00 — and Class 10 — opening UCC
    2,666.67 entered at conversion → max 800.00: maximum CCA 1,800.00, both claimed in full
    (closing 9,000.00 and 1,866.67). Returns the year's pools in class order."""
    import datetime as dt

    from numo9.assets.cca_claims import enter_opening
    from numo9.assets.cca_compute import compute_pools
    from numo9.assets.models import CCAPool

    from .depreciation_helpers import registered_asset

    registered_asset(org, in_service_date=dt.date(tax_year, 7, 1))
    enter_opening(org, tax_year, "10", Decimal("2666.67"))
    pools = compute_pools(org, tax_year)
    with org_context(org):
        for row in pools:
            row.claim = row.max_cca
            row.closing_ucc = row.ucc_before_cca - row.claim
            row.save()
        return list(CCAPool.objects.filter(tax_year=tax_year).order_by("sort_key", "class_no"))
