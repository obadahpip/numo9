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

``tax_line(organisation, tax_year) -> TaxLine`` (K-08-T04)
    The income-tax line as the tax-purpose statements show it: the latest **confirmed**
    computation of the year (``status`` ``confirmed``); without one, the latest version labelled
    a draft estimate (``draft``); without any, 0.00 (``none``). Carries the computation summary
    of the statement's info popover (net income for tax, loss applied, taxable income, federal
    small business / general, each province, total, paid, balance owing and its due date), who
    confirmed it and ``stale`` / ``stale_reasons`` (``ledger``, ``cca``, ``marked``,
    ``newer_draft``; a draft is stale when the ledger, the CCA claim or the inputs moved on).

``loss_carry_forward(organisation, tax_year) -> LossDisclosure`` (K-08-T07)
    The non-capital losses carried forward as at the end of ``tax_year`` (the tax balance sheet's
    disclosure block): one row per loss year up to ``tax_year`` from the carry-forward table
    (I-03-T15 / G-08-T13) — created, applied **as at the year end** (what later years' confirmed
    computations applied is given back), remaining, the year it expires (the 20-year rule of the
    data) — and ``available`` (Σ remaining of the losses still usable next year). A loss of
    ``tax_year`` not on the table yet (draft computation, claim not posted) is shown from the tax
    line as ``pending``.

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


@dataclass(frozen=True)
class TaxLine:
    """The income-tax line of the tax-purpose statements (module docstring)."""

    tax_year: int
    status: str  # confirmed | draft | none
    amount: Decimal
    version: int | None
    federal_tax: Decimal
    provincial_tax: Decimal
    net_income_for_tax: Decimal | None
    loss_applied: Decimal
    loss_created: Decimal
    taxable_income: Decimal
    paid: Decimal
    current_tax_payable: Decimal
    due_date: str | None
    federal: dict[str, Any]
    provinces: tuple[dict[str, Any], ...]
    confirmed_at: dt.datetime | None
    confirmed_by: str | None
    computed_at: dt.datetime | None
    ledger_version: str
    stale: bool
    stale_reasons: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        def money(value: Decimal | None) -> str | None:
            return None if value is None else f"{value:.2f}"

        return {
            "tax_year": self.tax_year,
            "status": self.status,
            "amount": money(self.amount),
            "version": self.version,
            "federal_tax": money(self.federal_tax),
            "provincial_tax": money(self.provincial_tax),
            "net_income_for_tax": money(self.net_income_for_tax),
            "loss_applied": money(self.loss_applied),
            "loss_created": money(self.loss_created),
            "taxable_income": money(self.taxable_income),
            "paid": money(self.paid),
            "current_tax_payable": money(self.current_tax_payable),
            "due_date": self.due_date,
            "federal": dict(self.federal),
            "provinces": [dict(p) for p in self.provinces],
            "confirmed_at": self.confirmed_at.isoformat() if self.confirmed_at else None,
            "confirmed_by": self.confirmed_by,
            "computed_at": self.computed_at.isoformat() if self.computed_at else None,
            "ledger_version": self.ledger_version,
            "stale": self.stale,
            "stale_reasons": list(self.stale_reasons),
        }


def _summary(version: TaxComputationVersion) -> dict[str, Any]:
    steps = version.steps or {}
    federal = steps.get("federal", {})
    provinces = steps.get("provincial", {}).get("provinces", [])
    return {
        "loss_applied": Decimal(str(steps.get("loss", {}).get("applied", "0"))),
        "due_date": steps.get("balance", {}).get("due_date"),
        "federal": {
            "small_business": {
                key: federal.get("small_business", {}).get(key) for key in ("income", "rate", "tax")
            },
            "general": {
                key: federal.get("general", {}).get(key) for key in ("income", "rate", "tax")
            },
            "total": federal.get("total"),
        },
        "provinces": tuple(
            {
                "province": p.get("province"),
                "percent": p.get("percent"),
                "allocated_income": p.get("allocated_income"),
                "small_business": {
                    key: p.get("small_business", {}).get(key) for key in ("income", "rate", "tax")
                },
                "general": {
                    key: p.get("general", {}).get(key) for key in ("income", "rate", "tax")
                },
                "total": p.get("total"),
            }
            for p in provinces
        ),
    }


def tax_line(organisation: Any, tax_year: int) -> TaxLine:
    """The income-tax line of the tax-purpose statements (module docstring)."""
    computation = computation_of(organisation, tax_year)
    version: TaxComputationVersion | None = None
    status = "none"
    reasons: tuple[str, ...] = ()
    if computation is not None and computation.confirmed_version_id is not None:
        with org_context(organisation):
            version = TaxComputationVersion.objects.select_related("confirmed_by").get(
                pk=computation.confirmed_version_id
            )
        status = "confirmed"
        reasons = _reasons(organisation, tax_year)
    elif computation is not None:
        version = latest(computation)
        if version is not None:
            status = "draft"
            reasons = tuple(staleness(computation))
    if version is None:
        zero = Decimal("0.00")
        return TaxLine(
            tax_year=tax_year,
            status="none",
            amount=zero,
            version=None,
            federal_tax=zero,
            provincial_tax=zero,
            net_income_for_tax=None,
            loss_applied=zero,
            loss_created=zero,
            taxable_income=zero,
            paid=zero,
            current_tax_payable=zero,
            due_date=None,
            federal={},
            provinces=(),
            confirmed_at=None,
            confirmed_by=None,
            computed_at=None,
            ledger_version="",
            stale=False,
            stale_reasons=(),
        )
    summary = _summary(version)
    who = version.confirmed_by if status == "confirmed" else None
    return TaxLine(
        tax_year=tax_year,
        status=status,
        amount=Decimal(version.total_tax),
        version=version.number,
        federal_tax=Decimal(version.federal_tax),
        provincial_tax=Decimal(version.provincial_tax),
        net_income_for_tax=Decimal(version.net_income_for_tax),
        loss_applied=summary["loss_applied"],
        loss_created=Decimal(version.loss_created),
        taxable_income=Decimal(version.taxable_income),
        paid=Decimal(version.paid),
        current_tax_payable=Decimal(version.balance),
        due_date=summary["due_date"],
        federal=summary["federal"],
        provinces=summary["provinces"],
        confirmed_at=version.confirmed_at if status == "confirmed" else None,
        confirmed_by=(who.name or who.email) if who is not None else None,
        computed_at=version.created_at,
        ledger_version=version.ledger_version,
        stale=bool(reasons),
        stale_reasons=reasons,
    )


@dataclass(frozen=True)
class LossRow:
    loss_year: int
    created: Decimal
    applied: Decimal
    remaining: Decimal
    expires: int
    usable: bool
    pending: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "loss_year": self.loss_year,
            "created": f"{self.created:.2f}",
            "applied": f"{self.applied:.2f}",
            "remaining": f"{self.remaining:.2f}",
            "expires": self.expires,
            "usable": self.usable,
            "pending": self.pending,
        }


@dataclass(frozen=True)
class LossDisclosure:
    tax_year: int
    rows: tuple[LossRow, ...]

    @property
    def available(self) -> Decimal:
        return sum((r.remaining for r in self.rows if r.usable), Decimal("0.00"))

    def as_dict(self) -> dict[str, Any]:
        return {
            "tax_year": self.tax_year,
            "rows": [row.as_dict() for row in self.rows],
            "available": f"{self.available:.2f}",
        }


def applied_later(organisation: Any, tax_year: int) -> dict[int, Decimal]:
    """Loss year → what the confirmed computations of years after ``tax_year`` applied."""
    from .models import TaxComputation

    out: dict[int, Decimal] = {}
    with org_context(organisation):
        later = TaxComputation.objects.filter(
            tax_year__gt=tax_year, deleted_at__isnull=True, confirmed_version__isnull=False
        ).select_related("confirmed_version")
        for computation in later:
            version = computation.confirmed_version
            assert version is not None  # noqa: S101 — filtered above
            for item in version.steps.get("loss", {}).get("allocation", []):
                year = int(item["loss_year"])
                out[year] = out.get(year, Decimal("0.00")) + Decimal(str(item["amount"]))
    return out


def loss_carry_forward(organisation: Any, tax_year: int) -> LossDisclosure:
    """The losses carried forward at the end of ``tax_year`` (module docstring)."""
    from numo9.assets.cca_models import LossCarryForward

    from .losses import carry_forward_years

    years = carry_forward_years()
    later = applied_later(organisation, tax_year)
    with org_context(organisation):
        table = list(
            LossCarryForward.objects.filter(tax_year__lte=tax_year, deleted_at__isnull=True)
            .order_by("tax_year")
            .values_list("tax_year", "amount_created", "applied")
        )
    rows: list[LossRow] = []
    for year, created, applied in table:
        at_end = max(Decimal(applied) - later.get(int(year), Decimal("0.00")), Decimal("0.00"))
        rows.append(
            LossRow(
                loss_year=int(year),
                created=Decimal(created),
                applied=at_end,
                remaining=Decimal(created) - at_end,
                expires=int(year) + years,
                usable=int(year) + years > tax_year,
            )
        )
    if tax_year not in {r.loss_year for r in rows}:
        line = tax_line(organisation, tax_year)
        if line.loss_created > 0:
            rows.append(
                LossRow(
                    loss_year=tax_year,
                    created=line.loss_created,
                    applied=Decimal("0.00"),
                    remaining=line.loss_created,
                    expires=tax_year + years,
                    usable=True,
                    pending=True,
                )
            )
    return LossDisclosure(tax_year, tuple(rows))


__all__ = [
    "ConfirmedTax",
    "LossDisclosure",
    "TaxLine",
    "confirmed_tax",
    "is_stale",
    "loss_carry_forward",
    "tax_line",
]
