"""The confirmed corporate tax computation as other modules read it (G-08 → K-08).

K-08 (tax-purpose statements) shows an income-tax line from the **confirmed** G-08 computation
(labelled draft while there is none or it is out of date) and detects staleness. It calls these
two functions — never the models:

``confirmed_tax(organisation, tax_year) -> ConfirmedTax | None``
    ``None`` when the year has no confirmed version. Otherwise a frozen value with:
    ``tax_year``, ``year_start`` / ``year_end``, ``version`` (number), ``confirmed_at`` /
    ``confirmed_by`` (name), ``income_tax`` (the year's total current income tax = federal +
    provincial — the income-tax line), ``federal_tax``, ``provincial_tax``,
    ``taxable_income``, ``net_income_for_tax``, ``current_tax_payable`` (total tax − instalments
    and credits paid: the balance owing, negative = refund receivable), ``paid``,
    ``provision_posted_total`` (Σ of the provision journals posted for the year — equals
    ``income_tax`` after every confirmation), ``ledger_version`` (the ledger version the confirmed
    figures belong to, taken after the provision journal was posted) and ``stale`` /
    ``stale_reasons`` (see below).

``is_stale(organisation, tax_year) -> bool``
    True when there is no confirmed version, or the ledger / CCA claim / inputs moved on since
    the computation was last computed (``versions.staleness``: the current
    ``numo9.reports.cache.ledger_version`` differs from the one checked — K-08's "ledger version >
    G-08 computed version"), or a newer draft exists than the confirmed version.

Both run inside or outside the organisation's context and never write.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context

from .figures import PROVISION_SOURCE
from .models import TaxComputationVersion
from .versions import computation_of, latest, staleness


@dataclass(frozen=True)
class ConfirmedTax:
    tax_year: int
    year_start: dt.date
    year_end: dt.date
    version: int
    confirmed_at: dt.datetime | None
    confirmed_by: str | None
    income_tax: Decimal
    federal_tax: Decimal
    provincial_tax: Decimal
    taxable_income: Decimal
    net_income_for_tax: Decimal
    paid: Decimal
    current_tax_payable: Decimal
    provision_posted_total: Decimal
    ledger_version: str
    stale: bool
    stale_reasons: tuple[str, ...]


def _reasons(organisation: Any, tax_year: int) -> tuple[str, ...]:
    computation = computation_of(organisation, tax_year)
    if computation is None or computation.confirmed_version_id is None:
        return ("not_confirmed",)
    reasons = list(staleness(computation))
    newest = latest(computation)
    if newest is not None and newest.pk != computation.confirmed_version_id:
        reasons.append("newer_draft")
    return tuple(reasons)


def is_stale(organisation: Any, tax_year: int) -> bool:
    """Whether K-08 must label the income-tax line out of date (module docstring)."""
    return bool(_reasons(organisation, tax_year))


def provision_posted_total(organisation: Any, start: dt.date, end: dt.date) -> Decimal:
    from django.db.models import F, Sum, Value
    from django.db.models.functions import Coalesce

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import AccountType, Book

    with org_context(organisation):
        found = (
            posted_lines(Book.ACCOUNTING, date_from=start, date_to=end)
            .filter(entry__source_type=PROVISION_SOURCE, account__type=AccountType.EXPENSE)
            .aggregate(net=Coalesce(Sum(F("debit") - F("credit")), Value(Decimal("0.00"))))
        )
    return Decimal(found["net"])


def confirmed_tax(organisation: Any, tax_year: int) -> ConfirmedTax | None:
    """The year's confirmed computation for K-08 (module docstring)."""
    computation = computation_of(organisation, tax_year)
    if computation is None or computation.confirmed_version_id is None:
        return None
    with org_context(organisation):
        version = TaxComputationVersion.objects.select_related("confirmed_by").get(
            pk=computation.confirmed_version_id
        )
    reasons = _reasons(organisation, tax_year)
    who = version.confirmed_by
    return ConfirmedTax(
        tax_year=tax_year,
        year_start=computation.year_start,
        year_end=computation.year_end,
        version=version.number,
        confirmed_at=version.confirmed_at,
        confirmed_by=(who.name or who.email) if who is not None else None,
        income_tax=Decimal(version.total_tax),
        federal_tax=Decimal(version.federal_tax),
        provincial_tax=Decimal(version.provincial_tax),
        taxable_income=Decimal(version.taxable_income),
        net_income_for_tax=Decimal(version.net_income_for_tax),
        paid=Decimal(version.paid),
        current_tax_payable=Decimal(version.balance),
        provision_posted_total=provision_posted_total(
            organisation, computation.year_start, computation.year_end
        ),
        ledger_version=version.ledger_version,
        stale=bool(reasons),
        stale_reasons=reasons,
    )


__all__ = ["ConfirmedTax", "confirmed_tax", "is_stale"]
