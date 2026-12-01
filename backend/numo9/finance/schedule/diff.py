"""Version diff (FN-02-T12): what a recalculation changed, for the before/after dialogs and the
version history.

``diff(before, after)`` pairs the lines of two schedules by payment number and reports:

- ``changes`` — one ``LineChange`` per payment that differs: *changed* (both have it; ``fields``
  names what moved among date, opening, payment, interest, principal, closing and status),
  *added* (only the new schedule has it — a longer term) or *removed* (only the old one — the
  loan now ends earlier);
- ``before`` / ``after`` — the ``Totals`` of each (payments, total interest, total paid, final
  payment, payoff date) and ``delta`` — after minus before (``payoff_days``: days the payoff moved,
  negative when it comes sooner); ``interest_saved`` is ``−delta.total_interest``;
- ``first_changed`` — the first payment that changed (``None`` when nothing did).

Cumulative interest is not compared (it follows from the interest column).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from numo9.finance.schedule.terms import ZERO, ScheduleLine

#: The columns compared line by line.
COMPARED = ("date", "opening", "payment", "interest", "principal", "closing", "status")


class ChangeKind(StrEnum):
    CHANGED = "changed"
    ADDED = "added"
    REMOVED = "removed"


@dataclass(frozen=True)
class LineChange:
    n: int
    kind: ChangeKind
    before: ScheduleLine | None
    after: ScheduleLine | None
    fields: tuple[str, ...]


@dataclass(frozen=True)
class Totals:
    count: int
    total_interest: Decimal
    total_paid: Decimal
    final_payment: Decimal
    payoff_date: dt.date | None

    @classmethod
    def of(cls, lines: Sequence[ScheduleLine]) -> Totals:
        last = lines[-1] if lines else None
        return cls(
            count=len(lines),
            total_interest=sum((ln.interest for ln in lines), ZERO),
            total_paid=sum((ln.payment for ln in lines), ZERO),
            final_payment=last.payment if last else ZERO,
            payoff_date=last.date if last is not None and last.closing == ZERO else None,
        )


@dataclass(frozen=True)
class TotalsDelta:
    count: int
    total_interest: Decimal
    total_paid: Decimal
    payoff_days: int | None


@dataclass(frozen=True)
class ScheduleDiff:
    changes: tuple[LineChange, ...]
    before: Totals
    after: Totals
    delta: TotalsDelta

    @property
    def first_changed(self) -> int | None:
        return self.changes[0].n if self.changes else None

    @property
    def changed_numbers(self) -> tuple[int, ...]:
        return tuple(c.n for c in self.changes)

    @property
    def interest_saved(self) -> Decimal:
        return -self.delta.total_interest


def _fields(a: ScheduleLine, b: ScheduleLine) -> tuple[str, ...]:
    return tuple(name for name in COMPARED if getattr(a, name) != getattr(b, name))


def diff(before: Sequence[ScheduleLine], after: Sequence[ScheduleLine]) -> ScheduleDiff:
    """What changed from ``before`` to ``after`` (see the module docstring)."""
    old = {ln.n: ln for ln in before}
    new = {ln.n: ln for ln in after}
    changes: list[LineChange] = []
    for n in sorted(old.keys() | new.keys()):
        a, b = old.get(n), new.get(n)
        if a is not None and b is not None:
            fields = _fields(a, b)
            if fields:
                changes.append(LineChange(n, ChangeKind.CHANGED, a, b, fields))
        elif a is not None:
            changes.append(LineChange(n, ChangeKind.REMOVED, a, None, ()))
        else:
            changes.append(LineChange(n, ChangeKind.ADDED, None, b, ()))
    first, second = Totals.of(before), Totals.of(after)
    payoff_days = (
        (second.payoff_date - first.payoff_date).days
        if first.payoff_date is not None and second.payoff_date is not None
        else None
    )
    return ScheduleDiff(
        changes=tuple(changes),
        before=first,
        after=second,
        delta=TotalsDelta(
            count=second.count - first.count,
            total_interest=second.total_interest - first.total_interest,
            total_paid=second.total_paid - first.total_paid,
            payoff_days=payoff_days,
        ),
    )
