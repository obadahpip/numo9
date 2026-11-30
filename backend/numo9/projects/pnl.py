"""Project P&L (J-01-T05): revenue, direct cost, time cost and margin of projects by date range.

Read from the **accounting book**'s posted (and reversed) journal lines that carry the project
(``numo9.ledger.balances.posted_lines`` — the same lines as every report, K-01-T04):

- **revenue** — Σ credit − debit of lines on Revenue accounts (invoices, credit notes, journals);
- **direct cost** — Σ debit − credit of lines on Expense accounts (bills, expense claims, journals);
- **time cost** — approved time at its cost rate, from the sources in ``TIME_COST_SOURCES``. Time
  entries arrive with J-02 (timesheets), which registers its source; until then there is none and
  the time cost is 0.00. A source is ``source(project_ids, date_from, date_to) → {project_id:
  amount}``;
- **margin** = revenue − direct cost − time cost; **margin %** = margin ÷ revenue × 100 (1 dp),
  none without revenue.

Lines on balance-sheet accounts (a customer deposit, materials bought into inventory) don't enter
the P&L. ``health`` compares the margin % with the project's target: ``good`` at or above it,
``warning`` below it, ``danger`` below zero (no target: zero is the target).

``project_lines(project, kind, …)`` lists the lines behind a figure — the drill-down — with
``total`` equal to the figure.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Case, F, Q, Sum, Value, When
from django.db.models.functions import Coalesce

ZERO = Decimal("0.00")
BOOK = "accounting"
#: Figures with lines behind them (the drill-down kinds).
KINDS = ("revenue", "cost")

TimeCostSource = Callable[[list[int], dt.date | None, dt.date | None], dict[int, Decimal]]
#: Approved time at cost rate per project (J-02 appends its source; module docstring).
TIME_COST_SOURCES: list[TimeCostSource] = []


@dataclass(frozen=True)
class ProjectPnl:
    project_id: int
    revenue: Decimal = ZERO
    direct_cost: Decimal = ZERO
    time_cost: Decimal = ZERO

    @property
    def cost(self) -> Decimal:
        return self.direct_cost + self.time_cost

    @property
    def margin(self) -> Decimal:
        return self.revenue - self.cost

    @property
    def margin_pct(self) -> Decimal | None:
        if not self.revenue:
            return None
        return (self.margin / self.revenue * 100).quantize(Decimal("0.1"), ROUND_HALF_UP)

    def as_dict(self) -> dict[str, Any]:
        pct = self.margin_pct
        return {
            "revenue": f"{self.revenue:.2f}",
            "direct_cost": f"{self.direct_cost:.2f}",
            "time_cost": f"{self.time_cost:.2f}",
            "cost": f"{self.cost:.2f}",
            "margin": f"{self.margin:.2f}",
            "margin_pct": None if pct is None else f"{pct}",
        }


def health(margin_pct: Decimal | None, target: Decimal | None) -> str:
    """``good`` (at or above the target), ``warning`` (below it) or ``danger`` (below zero);
    ``none`` without revenue."""
    if margin_pct is None:
        return "none"
    if margin_pct < 0:
        return "danger"
    return "good" if margin_pct >= (target if target is not None else ZERO) else "warning"


def _lines(
    project_ids: Iterable[int] | None,
    date_from: dt.date | None,
    date_to: dt.date | None,
    tracking: Q | None = None,
    book: str = BOOK,
) -> Any:
    from numo9.ledger.balances import posted_lines

    rows = posted_lines(book, date_from=date_from, date_to=date_to).filter(project__isnull=False)
    if project_ids is not None:
        rows = rows.filter(project_id__in=list(project_ids))
    if tracking is not None:
        rows = rows.filter(tracking)
    return rows


def _kind_filter(kind: str) -> Q:
    from numo9.ledger.models import AccountType

    if kind == "revenue":
        return Q(account__type=AccountType.REVENUE)
    if kind == "cost":
        return Q(account__type=AccountType.EXPENSE)
    raise ValueError(f"Unknown kind {kind!r}.")


def time_costs(
    project_ids: list[int], date_from: dt.date | None, date_to: dt.date | None
) -> dict[int, Decimal]:
    out: dict[int, Decimal] = {}
    for source in TIME_COST_SOURCES:
        for pk, amount in source(project_ids, date_from, date_to).items():
            out[pk] = out.get(pk, ZERO) + Decimal(amount)
    return out


def project_pnls(
    project_ids: Iterable[int] | None = None,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    tracking: Q | None = None,
    book: str = BOOK,
) -> dict[int, ProjectPnl]:
    """``{project_id: ProjectPnl}`` of the active organisation's projects with lines (or of
    ``project_ids``, each present even without lines) over the range (module docstring);
    ``book`` — ``accounting`` (default) or ``tax`` (the Project P&L report's book switch)."""
    from numo9.ledger.models import AccountType

    wanted = None if project_ids is None else list(project_ids)
    rows = (
        _lines(wanted, date_from, date_to, tracking, book)
        .filter(account__type__in=(AccountType.REVENUE, AccountType.EXPENSE))
        .values("project_id")
        .annotate(
            revenue=Coalesce(
                Sum(
                    Case(
                        When(_kind_filter("revenue"), then=F("credit") - F("debit")),
                        default=Value(ZERO),
                    )
                ),
                Value(ZERO),
            ),
            cost=Coalesce(
                Sum(
                    Case(
                        When(_kind_filter("cost"), then=F("debit") - F("credit")),
                        default=Value(ZERO),
                    )
                ),
                Value(ZERO),
            ),
        )
    )
    found = {
        int(row["project_id"]): (Decimal(row["revenue"]), Decimal(row["cost"])) for row in rows
    }
    ids = wanted if wanted is not None else sorted(found)
    times = time_costs(ids, date_from, date_to) if ids else {}
    if wanted is None:
        ids = sorted(set(ids) | set(times))
    return {
        pk: ProjectPnl(
            pk,
            revenue=found.get(pk, (ZERO, ZERO))[0],
            direct_cost=found.get(pk, (ZERO, ZERO))[1],
            time_cost=times.get(pk, ZERO),
        )
        for pk in ids
    }


def project_pnl(
    project: Any, *, date_from: dt.date | None = None, date_to: dt.date | None = None
) -> ProjectPnl:
    """One project's P&L over the range (whole life without dates)."""
    return project_pnls([project.pk], date_from=date_from, date_to=date_to)[project.pk]


def project_lines(
    project: Any,
    kind: str,
    *,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
) -> tuple[Decimal, Any]:
    """The lines behind a figure (``revenue`` / ``cost``): ``(total, queryset)`` — the total signed
    as the figure (revenue credit − debit, cost debit − credit), the lines oldest first."""
    sign = (F("credit") - F("debit")) if kind == "revenue" else (F("debit") - F("credit"))
    rows = _lines([project.pk], date_from, date_to).filter(_kind_filter(kind))
    total = rows.aggregate(total=Coalesce(Sum(sign), Value(ZERO)))["total"]
    return Decimal(total), rows.order_by("date", "entry_id", "line_no")
