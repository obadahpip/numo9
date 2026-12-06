"""Slip Summaries (N-08-T10 T4A, N-08-T13 T5; T4 joins in N-08-T08).

A Summary is computed, never typed: ``compute_summary(slip_year, slip_type)`` adds up the boxes of
the slip year's **current** slips of that type that are not cancelled, and counts them. The
Summary lines follow the CRA forms:

- **T4A Summary** (RC4157): lines 016 … 048 = the total of each slip box, line **088** = the number
  of slips, line **101** = the "other information" amounts not reported elsewhere (codes outside
  the main boxes), line **022** = income tax deducted, line **082** = remittances made, and the
  difference — line **086** balance due (022 > 082) or line **084** overpayment;
- **T5 Summary** (N-08-T13): the total of each slip box (10 / 11 / 12 dividends other than eligible,
  13 interest, 24 / 25 / 26 eligible dividends, and the other boxes) and line **21** = the number
  of slips. No tax is withheld on T5 income, so there are no remittances and no difference.

Remittances come from the remittance schedule (N-07) through ``REMITTANCE_PROVIDERS`` — a seam
N-07 registers (``slip type → callable(organisation, tax_year) → Decimal | None``). Without a
provider the remittances and the difference stay empty (shown as "not available yet", never 0).

``save_summary`` stores it as the current ``SlipSummary``: while the year is open or reviewed the
current original is updated; once generated, a changed Summary becomes an **amended** Summary
replacing the current one (the earlier one is kept, not current).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import ReportType, Slip, SlipSummary, SlipType, SlipYear, SlipYearStatus

ZERO = Decimal("0.00")

#: Seam for N-07: slip type → callable(organisation, tax_year) → remittances made (or None).
REMITTANCE_PROVIDERS: dict[str, Callable[[Any, int], Decimal | None]] = {}

#: Slip types whose Summary compares tax deducted with remittances, and the box of the tax.
TAX_BOX: dict[str, str] = {SlipType.T4A: "022"}


@dataclass(frozen=True)
class SummaryResult:
    slip_type: str
    slip_count: int
    totals: dict[str, Decimal]
    remittances: Decimal | None = None
    lines: dict[str, Decimal | int] = field(default_factory=dict)

    @property
    def tax_deducted(self) -> Decimal:
        box = TAX_BOX.get(self.slip_type)
        return self.totals.get(box, ZERO) if box else ZERO

    @property
    def difference(self) -> Decimal | None:
        """Tax deducted − remittances: > 0 balance due, < 0 overpayment (None: no remittances)."""
        if self.slip_type not in TAX_BOX or self.remittances is None:
            return None
        return box_catalogue.money(self.tax_deducted - self.remittances)


def slips_of(slip_year: SlipYear, slip_type: str) -> list[Slip]:
    with org_context(slip_year.organisation):
        return list(
            Slip.objects.filter(
                slip_year=slip_year,
                slip_type=slip_type,
                is_current=True,
                deleted_at__isnull=True,
            ).exclude(report_type=ReportType.CANCELLED)
        )


def summary_lines(
    slip_type: str, totals: dict[str, Decimal], count: int, remittances: Any
) -> dict[str, Decimal | int]:
    main = box_catalogue.MAIN_BOXES[slip_type]
    lines: dict[str, Decimal | int] = {code: totals[code] for code in main if code in totals}
    if slip_type == SlipType.T4A:
        lines["088"] = count
        lines["101"] = sum((v for c, v in totals.items() if c not in main), ZERO)
        if remittances is not None:
            lines["082"] = box_catalogue.money(remittances)
            difference = box_catalogue.money(totals.get("022", ZERO) - remittances)
            lines["086" if difference >= 0 else "084"] = abs(difference)
    elif slip_type == SlipType.T5:
        lines["21"] = count
    return lines


def compute_summary(slip_year: SlipYear, slip_type: str) -> SummaryResult:
    slips = slips_of(slip_year, slip_type)
    totals: dict[str, Decimal] = {}
    for slip in slips:
        box_catalogue.add_boxes(totals, slip.boxes)
    ordered = dict(
        sorted(totals.items(), key=lambda kv: box_catalogue.box_sort_key(slip_type, kv[0]))
    )
    provider = REMITTANCE_PROVIDERS.get(slip_type)
    remittances = provider(slip_year.organisation, slip_year.tax_year) if provider else None
    return SummaryResult(
        slip_type=slip_type,
        slip_count=len(slips),
        totals=ordered,
        remittances=remittances,
        lines=summary_lines(slip_type, ordered, len(slips), remittances),
    )


@transaction.atomic
def save_summary(slip_year: SlipYear, slip_type: str) -> SlipSummary:
    result = compute_summary(slip_year, slip_type)
    organisation = slip_year.organisation
    values = {
        "slip_count": result.slip_count,
        "totals": {code: box_catalogue.as_text(v) for code, v in result.totals.items()},
        "remittances": result.remittances,
        "difference": result.difference,
        "computed_at": timezone.now(),
    }
    with org_context(organisation):
        current: SlipSummary | None = (
            SlipSummary.objects.select_for_update()
            .filter(
                slip_year=slip_year, slip_type=slip_type, is_current=True, deleted_at__isnull=True
            )
            .first()
        )
        locked = slip_year.status in (SlipYearStatus.GENERATED, SlipYearStatus.AMENDED)
        if current is not None and not locked:
            for name, value in values.items():
                setattr(current, name, value)
            current.save()
            return current
        if current is not None:
            same = (
                current.slip_count == values["slip_count"]
                and current.totals == values["totals"]
                and current.remittances == values["remittances"]
            )
            if same:
                return current
            current.is_current = False
            current.save(update_fields=["is_current", "updated_at"])
        summary = SlipSummary(
            organisation=organisation,
            slip_year=slip_year,
            slip_type=slip_type,
            report_type=ReportType.AMENDED if current is not None else ReportType.ORIGINAL,
            **values,
        )
        summary.save()
        return summary
