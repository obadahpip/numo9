"""Multi-jurisdiction handling (N-04-T20).

- **Province on the pay date** — a line's province of employment is a snapshot taken when the
  worker was added to the run (``population._snapshot``: the province history on the pay date).
  ``refresh_provinces(run)`` — called by ``orchestrator.calculate_run`` before every calculation
  (a regular run is also re-populated, which takes the snapshot again) — takes it again from the
  worker's province history on the **pay date** (M-01-T04 ``people.provinces.province_on``, else
  the current province), so a move recorded after the line was added uses the province in force
  on the pay date: its tax tables, QPP / QPIP for Quebec, its employer health tax. Reversal runs
  keep the original's province (they negate its figures).
- **YTD per employer** — the YTD accumulator sums the worker's lines with the organisation
  whatever their province (``ytd.ytd_for``): CPP / EI maxima are per employer and tax year, not
  per province; the RP account in force is recorded.
- **Quebec ↔ another province** — a move into or out of Quebec changes the pension plan (QPP ↔
  CPP) mid-year: the other plan's contributions year to date count toward the new plan's maximum,
  converted by the rates (``pension.other_plan_ytd``); the second additional contributions
  (CPP2 / QPP2, same 4 % rate) add up.
"""

from __future__ import annotations

from typing import Any


def province_on_pay_date(worker: Any, run: Any) -> str:
    from numo9.people.provinces import province_on

    found = province_on(worker, run.pay_date)
    return str(found or worker.province_of_employment or "")


def refresh_provinces(run: Any) -> list[tuple[Any, str, str]]:
    """Each line's province = the province on the pay date (module docstring); returns the lines
    changed as ``(line, before, after)``."""
    from django.db import transaction

    from numo9.payroll.models import PayRunType
    from numo9.payroll.runs import EDITABLE
    from numo9.tenancy.context import org_context

    if run.run_type == PayRunType.REVERSAL or run.status not in EDITABLE:
        return []
    changed: list[tuple[Any, str, str]] = []
    with org_context(run.organisation), transaction.atomic():
        for line in run.lines.select_related("worker").order_by("id"):
            province = province_on_pay_date(line.worker, run)
            if province and province != line.province:
                changed.append((line, line.province, province))
                line.province = province
                line.save(update_fields=["province", "updated_at"])
    return changed
