"""Audit hooks of the pay-run lifecycle (N-02-T20, A-04).

Every transition writes one event in the same transaction as the change, named after it —
``payroll.payrun.calculated`` / ``submitted`` / ``approved`` / ``sent_back`` / ``posted`` /
``paid`` / ``voided`` — with ``changes = {"status": [before, after]}``, the person, and ``meta``:
the run number, type, pay date, approval amount and what the step adds (the approver's limit,
the journal number, the reason, the reversal run). Routing over a limit
(``payroll.payrun.routed``, status unchanged) and a reversal run, created already posted
(``payroll.payrun.reversal_posted``), have their own events.

The run's workflow columns (status, who / when per step, journal, key) are left out of the
generic field diff (``PayRun.audit_exclude``), so each step is recorded once, by its event.
``ACTIONS`` are the audit viewer's labels (registered in ``PayrollConfig.ready``).
"""

from __future__ import annotations

from typing import Any

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _

#: Audit viewer labels of the pay-run events.
ACTIONS: dict[str, Promise] = {
    "payroll.payrun.calculated": _("Pay run calculated"),
    "payroll.payrun.recomputed": _("Pay run recalculated with a new payroll edition"),
    "payroll.payrun.submitted": _("Pay run submitted for approval"),
    "payroll.payrun.routed": _("Pay run sent to the next approver (over the limit)"),
    "payroll.payrun.approved": _("Pay run approved"),
    "payroll.payrun.sent_back": _("Pay run sent back"),
    "payroll.payrun.posted": _("Pay run posted"),
    "payroll.payrun.paid": _("Pay run marked as paid"),
    "payroll.payrun.voided": _("Pay run voided by a reversal"),
    "payroll.payrun.reversal_posted": _("Reversal run posted"),
    # N-05: pay stubs (generation after posting, re-issue).
    "payroll.payrun.stubs_generated": _("Pay stubs generated"),
    "payroll.payrun.stubs_reissued": _("Pay stubs re-issued"),
    "payroll.payrun.tieout_failed": _("Payroll register doesn't tie to the journal"),
}

#: The audit viewer's ``?scope=payroll``: the payroll records' history.
SCOPE_TYPES: tuple[str, ...] = (
    "payroll.PayRun",
    "payroll.PaySchedule",
    "payroll.WorkerPay",
    "payroll.PayrollGLMap",
    "payroll.PayStub",
)


def record(run: Any, action: str, before: str | None, actor: Any = None, **meta: Any) -> None:
    """Write ``payroll.payrun.<action>`` for ``run`` (module docstring)."""
    from numo9.audit import service as audit

    audit.record(
        f"payroll.payrun.{action}",
        obj=run,
        changes={"status": [before, run.status]} if before != run.status else {},
        meta={
            "number": run.number,
            "run_type": run.run_type,
            "pay_date": run.pay_date.isoformat(),
            "approval_amount": f"{run.approval_amount:.2f}",
            **{key: value for key, value in meta.items() if value not in (None, "")},
        },
        actor=actor if getattr(actor, "is_authenticated", False) else None,
    )
