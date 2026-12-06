from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class RoeConfig(AppConfig):
    """Record of Employment data (N-09, Payroll — Canada). N-09-T01 documents the ROE blocks,
    reason codes and pay-period lookback as data (``data/roe_reference.json``,
    docs/payroll/roe.md); N-09-T02 adds the reference tables seeded from it and the ``ROE``
    record with its insurable earnings by pay period (block 15C) and payments (blocks 17, 19).
    N-09-T05 validates it block by block, T06 exports the ROE Web XML and the printable summary,
    T07 adds the workflow (ready, submit, amended ROE) and the hourly due / overdue reminders,
    T08 the API (permissions payroll.roe.view / .manage / .generate) and the prefill, T11 the
    audit viewer labels; T03 the auto-fill from payroll history (``autofill``), T04 block 17
    from the final pay (``final_pay``)."""

    name = "numo9.roe"
    label = "roe"
    verbose_name = _("Records of Employment")

    def ready(self) -> None:
        # Notification events and texts of the reminders (N-09-T07).
        # Permissions (N-09-T08) and the tenant sweep's ROE (API routes).
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import (
            permissions,  # noqa: F401
            reminders,  # noqa: F401
        )

        SWEEP_FACTORIES["roe.ROE"] = _sweep_roe

        # Audit viewer labels and ?scope=roe (N-09-T11).
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("roe", SCOPE_TYPES)

        # Auto-fill from payroll history (N-09-T03): blocks 6, 11, 12, 15A, 15B, 15C; then
        # block 17 from the final pay (N-09-T04), whose separation monies leave 15B / 15C.
        from .autofill import SEPARATION_PROVIDERS, payroll_history
        from .final_pay import final_pay_blocks, separation_amount
        from .prefill import PREFILL_PROVIDERS

        for provider in (payroll_history, final_pay_blocks):
            if provider not in PREFILL_PROVIDERS:
                PREFILL_PROVIDERS.append(provider)
        if separation_amount not in SEPARATION_PROVIDERS:
            SEPARATION_PROVIDERS.append(separation_amount)


def _sweep_roe(organisation: Any) -> Any:
    """A draft bi-weekly ROE of a new worker (tenant sweep, N-09-T08)."""
    import datetime as dt

    from numo9.people.models import Worker
    from numo9.tenancy.context import org_context

    from .models import ROE, ROEReasonCode
    from .seed import seed_reference

    if not ROEReasonCode.objects.filter(code="A00").exists():
        seed_reference()
    with org_context(organisation):
        worker = Worker.objects.create(
            organisation=organisation,
            legal_first_name="Sweep",
            legal_last_name="Worker",
            province_of_employment="ON",
            hire_date=dt.date(2026, 1, 5),
        )
        roe = ROE(
            organisation=organisation,
            worker=worker,
            pay_period_type="B",
            first_day_worked=dt.date(2026, 1, 5),
            last_day_paid=dt.date(2026, 11, 13),
            final_pay_period_end=dt.date(2026, 11, 20),
            reason=ROEReasonCode.objects.get(code="A00"),
        )
        roe.save()
        return roe
