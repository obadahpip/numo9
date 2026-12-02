"""Period and tax-year tags from the document date (E-05-T13, gap #32).

``tag(document, day, *, force=False)`` sets the A-06 tags of a document from the date printed on it:

- ``period`` — the month, ``YYYY-MM``;
- ``tax_year`` — the organisation's fiscal year the date falls in, numbered by the calendar year
  it ends in (a 31 March year end: 14 Nov 2026 → 2027), like budgets (K-04) and the tax book.

After a reading (``force=False``) only empty tags are filled — tags a person set are kept. When a
person confirms the item (``force=True``) the confirmed date wins. Each change goes through the
document's audited save (``files.document`` history).
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from numo9.files.models import TAX_YEAR_MAX, TAX_YEAR_MIN, Document


def tax_year_of(organisation: Any, day: dt.date) -> int:
    from numo9.ledger.period_close import fiscal_year_of

    _start, end = fiscal_year_of(organisation, day)
    return end.year


def period_of(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def tag(document: Document, day: dt.date | None, *, force: bool = False) -> list[str]:
    """Set the period / tax-year tags from ``day``; returns the tags changed."""
    if day is None or not TAX_YEAR_MIN <= day.year <= TAX_YEAR_MAX - 1:
        return []
    changed = []
    period = period_of(day)
    if (force or not document.period) and document.period != period:
        document.period = period
        changed.append("period")
    year = tax_year_of(document.organisation, day)
    if (force or document.tax_year is None) and document.tax_year != year:
        document.tax_year = year
        changed.append("tax_year")
    if changed:
        document.save(update_fields=[*changed, "updated_at"])
    return changed
