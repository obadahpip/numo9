"""Register ↔ payroll journal tie-out (N-05-T07, gap-29): **register totals = the posted payroll
journal, per GL account**.

``check(run)`` → ``TieOut(ok, rows)`` compares, for every GL account the run touches:

- **register** — the register's figures (the run lines' items, N-05-T06) put on the accounts the
  way payroll posts them (``numo9.payroll.glmap``: earnings → the department's gross wages
  expense, employee statutory deductions and the employer's share → each liability control
  account, other deductions → deductions payable, employer contributions → their expense, each
  line's net pay → net pay clearing; an item with its own account goes there); signed debit −
  credit;
- **journal** — the run's posted payroll journal in the ledger (``JournalLine`` rows of
  ``run.journal``), Σ debit − credit per account.

Any account whose two amounts differ fails the check (rounding drift, an item changed after
posting, a journal line edited or missing, a mapping changed after posting).

``run_check(run, user=None)`` stores the result (``PayrollTieOut``, one per run, replaced by every
check) and, when it fails: an alert to the organisation's owners, admins and payroll people (A-07
``payroll.tieout_failed``, in the app and by email) naming the accounts and the amounts, an audit
event ``payroll.payrun.tieout_failed`` and an error log ``payroll.tieout_failed`` (S-04
monitoring). It runs **after every posting** (``on_run_saved``, when the posting commits) and on
demand (the API, N-05-T08). The register report shows the latest failed check of its runs as a red
alert.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import partial
from typing import Any

import structlog
from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text
from numo9.tenancy.context import org_context

from . import glmap
from .models import (
    POSTED_STATUSES,
    GLPurpose,
    PayrollTieOut,
    PayRun,
    PayRunStatus,
    TieOutStatus,
)

ZERO = Decimal("0.00")
EVENT = "payroll.tieout_failed"
RECIPIENT_ROLES: tuple[str, ...] = ("owner", "admin", "payroll")
log = structlog.get_logger("numo9.payroll")

register_event(EVENT, NotificationCategory.SYSTEM, title_key="notifications.payroll.tieout_failed")
register_text(
    "notifications.payroll.tieout_failed",
    _("%(run)s doesn't tie to its payroll journal"),
    _(
        "The payroll register and journal %(journal)s differ on %(count)s account(s): "
        "%(accounts)s. Review the run before paying the employees or remitting."
    ),
)


@dataclass(frozen=True)
class TieOutRow:
    account_id: int
    code: str
    name: str
    register: Decimal
    journal: Decimal

    @property
    def difference(self) -> Decimal:
        return self.register - self.journal

    def as_dict(self) -> dict[str, Any]:
        return {
            "account": self.account_id,
            "code": self.code,
            "name": self.name,
            "register": f"{self.register:.2f}",
            "journal": f"{self.journal:.2f}",
            "difference": f"{self.difference:.2f}",
        }


@dataclass(frozen=True)
class TieOut:
    rows: list[TieOutRow]

    @property
    def ok(self) -> bool:
        return all(not row.difference for row in self.rows)

    @property
    def failing(self) -> list[TieOutRow]:
        return [row for row in self.rows if row.difference]


def register_by_account(run: PayRun) -> dict[int, Decimal]:
    """The register's figures on the GL accounts (module docstring), debit − credit."""
    with org_context(run.organisation):
        return _register_by_account(run)


def _register_by_account(run: PayRun) -> dict[int, Decimal]:
    amounts: dict[int, Decimal] = defaultdict(lambda: ZERO)
    organisation = run.organisation
    for line in run.lines.select_related("department").prefetch_related("items__account"):

        def put(purpose: str | None, account: Any, signed: Decimal, department: Any = None) -> None:
            if purpose is None and account is None:
                return
            found = account or glmap.account_for(organisation, purpose or "", department)
            amounts[found.pk] += signed

        for item in line.items.all():
            target = glmap.targets(item)
            amount = Decimal(item.amount)
            if target.debit or target.debit_account:
                put(target.debit, target.debit_account, amount, line.department)
            if target.credit or target.credit_account:
                put(target.credit, target.credit_account, -amount, line.department)
        put(GLPurpose.NET_PAY_CLEARING, None, -Decimal(line.net))
    return dict(amounts)


def journal_by_account(run: PayRun) -> dict[int, Decimal]:
    """The run's payroll journal per account, debit − credit."""
    from numo9.ledger.models import JournalLine

    if run.journal_id is None:
        return {}
    with org_context(run.organisation):
        rows = list(
            JournalLine.objects.filter(entry_id=run.journal_id)
            .values("account_id")
            .annotate(debit=models.Sum("debit"), credit=models.Sum("credit"))
        )
    return {
        row["account_id"]: Decimal(row["debit"] or 0) - Decimal(row["credit"] or 0) for row in rows
    }


def check(run: PayRun) -> TieOut:
    """Compare the register and the journal per account (module docstring)."""
    from numo9.ledger.models import Account

    with org_context(run.organisation):
        register = register_by_account(run)
        journal = journal_by_account(run)
        ids = set(register) | set(journal)
        accounts = {a.pk: a for a in Account.objects.filter(pk__in=ids)}
        rows = [
            TieOutRow(
                account_id=pk,
                code=accounts[pk].code if pk in accounts else "",
                name=str(accounts[pk]) if pk in accounts else "",
                register=register.get(pk, ZERO),
                journal=journal.get(pk, ZERO),
            )
            for pk in ids
        ]
    rows.sort(key=lambda row: (row.code, row.account_id))
    return TieOut(rows)


def recipients(organisation: Any) -> list[Any]:
    from numo9.tenancy.models import OrganisationMember

    return [
        member.user
        for member in OrganisationMember.objects.filter(
            organisation=organisation, role__in=RECIPIENT_ROLES
        )
        .select_related("user")
        .order_by("id")
    ]


def _alert(run: PayRun, result: TieOut) -> None:
    from numo9.documents.formatting import format_money
    from numo9.notifications.services import notify

    from .notifications import link

    failing = result.failing
    accounts = "; ".join(
        f"{row.code} {row.name}: register {format_money(row.register)}, journal "
        f"{format_money(row.journal)}"
        for row in failing
    )
    notify(
        EVENT,
        recipients(run.organisation),
        organisation=run.organisation,
        params={
            "run": str(run),
            "journal": run.journal.number if run.journal is not None else "—",
            "count": len(failing),
            "accounts": accounts,
        },
        link=link(run),
    )


def run_check(run: PayRun, user: Any = None) -> PayrollTieOut:
    """Check, store and alert on a difference (module docstring)."""
    from .audit import record
    from .runs import person

    with org_context(run.organisation), transaction.atomic():
        result = check(run)
        largest = max((abs(row.difference) for row in result.rows), default=ZERO)
        stored: tuple[PayrollTieOut, bool] = PayrollTieOut.objects.update_or_create(
            run=run,
            defaults={
                "organisation": run.organisation,
                "journal_id": run.journal_id,
                "status": TieOutStatus.OK if result.ok else TieOutStatus.FAILED,
                "rows": [r.as_dict() for r in result.rows],
                "difference": largest,
                "checked_at": timezone.now(),
                "checked_by": person(user),
            },
        )
        if not result.ok:
            failing = [r.as_dict() for r in result.failing]
            record(run, "tieout_failed", run.status, user, accounts=failing)
            log.error(
                "payroll.tieout_failed",
                run=str(run.public_id),
                organisation=str(run.organisation.public_id),
                accounts=[(r["code"], r["difference"]) for r in failing],
            )
            transaction.on_commit(partial(_alert, run, result))
    return stored[0]


def on_run_saved(sender: Any, instance: PayRun, **kwargs: Any) -> None:
    """``post_save`` of ``PayRun``: a run that becomes posted is checked once the posting
    commits (also its reversal run, created posted)."""
    if kwargs.get("raw") or instance.status != PayRunStatus.POSTED or instance.journal_id is None:
        return
    run_id, organisation = instance.pk, instance.organisation

    def later() -> None:
        with org_context(organisation):
            run = PayRun.objects.select_related("journal").filter(pk=run_id).first()
            if run is None or run.status not in POSTED_STATUSES:
                return
            if PayrollTieOut.objects.filter(run=run, journal_id=run.journal_id).exists():
                return
        run_check(run)

    transaction.on_commit(later)


def failed_checks(run_ids: list[int]) -> list[PayrollTieOut]:
    """The latest failed checks of these runs (the register's alert)."""
    return list(
        PayrollTieOut.objects.filter(run_id__in=run_ids, status=TieOutStatus.FAILED)
        .select_related("run")
        .order_by("run__pay_date", "run_id")
    )


__all__ = [
    "EVENT",
    "TieOut",
    "TieOutRow",
    "check",
    "failed_checks",
    "journal_by_account",
    "on_run_saved",
    "register_by_account",
    "run_check",
]
