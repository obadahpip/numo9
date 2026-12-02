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
    """A saved pool; amounts as strings or Decimals."""
    from numo9.assets.models import CCAPool

    amounts = {key: Decimal(str(value)) for key, value in values.items() if key != "opening_source"}
    with org_context(org):
        row = CCAPool(organisation=org, tax_year=tax_year, class_no=class_no, **amounts)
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
