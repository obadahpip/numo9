"""Recompute draft runs when an edition is activated (N-12-T10) — posted runs never change.

``numo9.payroll.activation.edition_activated`` (sent after the activation commits) →
``start_recompute`` starts the A-08 platform job ``numo9.payroll.recompute_drafts`` (queue
``reports``; idempotency key = the edition and its activation time: one job per activation),
whose body ``recompute_for(edition)``:

- finds the runs whose **pay date** is in the new edition's in-force period
  (``effective_from`` ≤ pay date < ``effective_until``), in every organisation;
- **recomputes** the editable ones already calculated (status *calculated*: the business rule's
  "draft runs") — ``runs.calculate`` again, so each line's statutory items, trace and the run's
  constants snapshot now come from the edition in force; a run whose snapshot already names that
  edition for every province is left alone (``unchanged``). Each run is its own transaction; a run
  the rules refuse is reported (``failed``) and the others go on. No re-population: only the
  tables changed, so the pay itself doesn't;
- **never touches** posted or paid runs (they keep the edition they were paid with — the "computed
  with edition X" stamp), voided ones, reversals, or runs in approval (submitted / approved:
  listed as ``in_approval`` — send them back to recalculate); drafts never calculated simply use
  the new edition when they are;
- writes the **difference report**: per recomputed run, each line and item code whose amount
  changed (before → after), in the job's result (job console) and on the run
  (``constants_snapshot["recompute"]`` — the edition, when, and the differences; the run summary's
  ``computed_with.recompute``), plus an audit event ``payroll.payrun.recomputed`` on the run.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.db import transaction

from numo9.payroll.models import (
    PayItemKind,
    PayrollEdition,
    PayRun,
    PayRunStatus,
    PayRunType,
)

JOB = "numo9.payroll.recompute_drafts"
RECOMPUTED = "recomputed"
#: The items a new edition can change (statutory deductions and employer contributions).
KINDS = (PayItemKind.STATUTORY, PayItemKind.EMPLOYER)
IN_APPROVAL = (PayRunStatus.SUBMITTED, PayRunStatus.APPROVED)
POSTED = (PayRunStatus.POSTED, PayRunStatus.PAID)


def window(edition: PayrollEdition) -> Any:
    """The runs whose pay date the edition now covers (any organisation, not deleted)."""
    rows = PayRun._base_manager.filter(
        deleted_at__isnull=True, pay_date__gte=edition.effective_from
    ).exclude(run_type=PayRunType.REVERSAL)
    if edition.effective_until is not None:
        rows = rows.filter(pay_date__lt=edition.effective_until)
    return rows.order_by("organisation_id", "pay_date", "id")


def amounts(run: PayRun) -> dict[tuple[str, str, str], Decimal]:
    """(line public id, worker name, item code) → amount of the run's statutory and employer
    items."""
    from numo9.payroll.models import PayRunItem

    found: dict[tuple[str, str, str], Decimal] = {}
    rows = PayRunItem.objects.filter(line__run=run, kind__in=KINDS).select_related("line__worker")
    for item in rows:
        key = (str(item.line.public_id), item.line.worker.display_name, item.code)
        found[key] = found.get(key, Decimal("0")) + Decimal(item.amount)
    return found


def differences(
    before: dict[tuple[str, str, str], Decimal], after: dict[tuple[str, str, str], Decimal]
) -> list[dict[str, str]]:
    rows = []
    for key in sorted(set(before) | set(after), key=lambda k: (k[1], k[0], k[2])):
        old, new = before.get(key, Decimal("0")), after.get(key, Decimal("0"))
        if old != new:
            line, worker, code = key
            rows.append(
                {
                    "line": line,
                    "worker": worker,
                    "code": code,
                    "before": f"{old:.2f}",
                    "after": f"{new:.2f}",
                    "change": f"{new - old:.2f}",
                }
            )
    return rows


def uses_edition(run: PayRun, edition: PayrollEdition) -> bool:
    editions = (run.constants_snapshot or {}).get("editions") or {}
    return bool(editions) and all(int(row["id"]) == edition.pk for row in editions.values())


def _recompute_run(run: PayRun, edition: PayrollEdition) -> dict[str, Any]:
    from django.utils import timezone

    from numo9.payroll import runs
    from numo9.payroll.audit import record
    from numo9.tenancy.context import org_context

    with org_context(run.organisation), transaction.atomic():
        before = amounts(run)
        status = run.status
        result = runs.calculate(run)
        changed = differences(before, amounts(result))
        report = {
            "edition": {"id": str(edition.public_id), "name": edition.name},
            "at": timezone.now().isoformat(),
            "differences": changed,
        }
        result.constants_snapshot = {**result.constants_snapshot, "recompute": report}
        result.save(update_fields=["constants_snapshot", "updated_at"])
        record(
            result,
            RECOMPUTED,
            status,
            None,
            edition=edition.name,
            differences=len(changed),
        )
    return {
        "run": str(result.public_id),
        "number": result.number,
        "organisation": str(result.organisation.public_id),
        "pay_date": result.pay_date.isoformat(),
        "differences": changed,
    }


def recompute_for(edition: PayrollEdition) -> dict[str, Any]:
    """The job's work (module docstring) — the difference report."""
    from numo9.payroll.runs import PayRunRefused

    report: dict[str, Any] = {
        "edition": {
            "id": str(edition.public_id),
            "name": edition.name,
            "effective_from": edition.effective_from.isoformat(),
            "effective_until": (
                edition.effective_until.isoformat() if edition.effective_until else None
            ),
        },
        "recomputed": [],
        "unchanged": [],
        "in_approval": [],
        "posted_untouched": 0,
        "not_calculated": 0,
        "failed": [],
    }
    for run in window(edition).select_related("organisation"):
        if run.status in POSTED:
            report["posted_untouched"] += 1
            continue
        if run.status in IN_APPROVAL:
            report["in_approval"].append({"run": str(run.public_id), "number": run.number})
            continue
        if run.status != PayRunStatus.CALCULATED:
            report["not_calculated"] += run.status == PayRunStatus.DRAFT
            continue
        if uses_edition(run, edition):
            report["unchanged"].append({"run": str(run.public_id), "number": run.number})
            continue
        try:
            report["recomputed"].append(_recompute_run(run, edition))
        except PayRunRefused as error:
            report["failed"].append(
                {"run": str(run.public_id), "number": run.number, "code": str(error.code)}
            )
    return report


def start_recompute(sender: Any, edition: PayrollEdition, **kwargs: Any) -> Any:
    """``edition_activated`` receiver: one recompute job per activation."""
    from numo9.jobs.runtime import start_job
    from numo9.payroll.tasks import recompute_drafts_job

    activated = edition.activated_at.isoformat() if edition.activated_at else ""
    return start_job(
        recompute_drafts_job,
        key=f"{edition.public_id}:{activated}",
        created_by=edition.activated_by,
        edition_id=str(edition.public_id),
    )
