from __future__ import annotations

from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


def _sweep_transmitter(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import TransmitterSettings

    with org_context(organisation):
        row = TransmitterSettings(organisation=organisation, transmitter_number="MM123456")
        row.save()
        return row


def _sweep_t5_flag(organisation: Any) -> Any:
    from numo9.ledger.apps import _sweep_account
    from numo9.tenancy.context import org_context

    from .models import T5AccountFlag

    with org_context(organisation):
        account = _sweep_account(organisation)
        found = T5AccountFlag._base_manager.filter(account=account, deleted_at__isnull=True).first()
        if found is not None:
            return found
        row = T5AccountFlag(organisation=organisation, account=account, kind="interest")
        row.save()
        return row


def _sweep_t5_recipient(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import T5Recipient

    with org_context(organisation):
        row = T5Recipient(organisation=organisation, recipient_type="1", last_name="Sweep")
        row.save()
        return row


def _sweep_t5_payment(organisation: Any) -> Any:
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context

    from .models import T5Payment

    with org_context(organisation):
        row = T5Payment(
            organisation=organisation,
            tax_year=2026,
            date=dt.date(2026, 6, 30),
            kind="interest",
            amount=Decimal("10.00"),
        )
        row.save()
        return row


def _sweep_slip_year(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import SlipYear

    with org_context(organisation):
        found = SlipYear._base_manager.filter(
            organisation=organisation, tax_year=2026, deleted_at__isnull=True
        ).first()
        if found is not None:
            return found
        row = SlipYear(organisation=organisation, tax_year=2026)
        row.save()
        return row


def _sweep_slip(organisation: Any) -> Any:
    from numo9.contacts.models import Contact
    from numo9.tenancy.context import org_context

    from .models import Slip

    year = _sweep_slip_year(organisation)
    with org_context(organisation):
        contact = Contact.objects.create(
            organisation=organisation, display_name="Sweep supplier", roles=["supplier"]
        )
        row = Slip(
            organisation=organisation,
            slip_year=year,
            slip_type="t4a",
            contact=contact,
            boxes={"048": "100.00"},
        )
        row.save()
        return row


def _sweep_filing(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .models import SlipFiling

    year = _sweep_slip_year(organisation)
    with org_context(organisation):
        count = SlipFiling._base_manager.filter(organisation=organisation).count()
        row = SlipFiling(
            organisation=organisation,
            slip_year=year,
            slip_type="t4a",
            reference=f"N9{count + 1:06d}",
            xml="<Submission/>",
            sha256="0" * 64,
        )
        row.save()
        return row


def _sweep_issue(organisation: Any) -> Any:
    """An issued RL-1 of a new worker (N-08-T18 tenant sweep)."""
    from numo9.people.models import Worker
    from numo9.tenancy.context import org_context
    from numo9.tenancy.sweep import make_row

    from .models import SlipIssue

    year = _sweep_slip_year(organisation)
    worker = make_row(Worker, organisation)
    with org_context(organisation):
        return SlipIssue.objects.create(
            organisation=organisation,
            slip_year=year,
            worker=worker,
            slip_type="rl1",
            province="QC",
            boxes={"A": "100.00"},
        )


class YearendConfig(AppConfig):
    """Year-end slips (N-08, Payroll — Canada): T4 / T4A / T5 slips and Summaries as CRA e-file
    XML, RL-1 export, employee slip PDFs.

    - ``numo9.yearend.xsd`` — the CRA XML schema bundle per tax year, under ``xsd/<tax year>/``
      with its version manifest (N-08-T02);
    - ``SlipYear``, ``Slip``, ``SlipSummary`` (N-08-T03); ``TransmitterSettings`` (N-08-T04);
      ``T4ABoxMapping`` (N-08-T09); the T5 worksheet (N-08-T11).

    Kept apart from ``numo9.payroll`` and ``numo9.people`` (edited in parallel): year-end reads
    them, they never import year-end."""

    name = "numo9.yearend"
    label = "yearend"
    verbose_name = _("Year-end slips")

    def ready(self) -> None:
        from numo9.tenancy.sweep import SWEEP_FACTORIES

        SWEEP_FACTORIES["yearend.TransmitterSettings"] = _sweep_transmitter
        SWEEP_FACTORIES["yearend.T5AccountFlag"] = _sweep_t5_flag
        SWEEP_FACTORIES["yearend.T5Recipient"] = _sweep_t5_recipient
        SWEEP_FACTORIES["yearend.T5Payment"] = _sweep_t5_payment
        SWEEP_FACTORIES["yearend.SlipYear"] = _sweep_slip_year
        SWEEP_FACTORIES["yearend.Slip"] = _sweep_slip
        SWEEP_FACTORIES["yearend.SlipFiling"] = _sweep_filing
        SWEEP_FACTORIES["yearend.SlipIssue"] = _sweep_issue

        # Slips issued to employees are what self-service shows (N-08-T18 → M-06-T03 seams).
        from numo9.people.me_api import register_slip_pdf, register_slip_source

        from .issue import issued_slips, slip_link

        register_slip_source(issued_slips)
        register_slip_pdf(slip_link)

        from numo9.dashboard.deadlines import register_provider

        from . import reminders

        register_provider(reminders.DEADLINE_TYPE, reminders.yearend_deadlines)

        from . import reconciliation

        reconciliation.register()

        # Audit viewer labels and ?scope=yearend (N-08-T25).
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("yearend", SCOPE_TYPES)
