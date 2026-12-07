"""Posting a pay run (N-02-T10): one balanced ``payroll`` journal through the posting engine.

``post(run, user, idempotency_key=None)`` → ``PostingResult(run, journal, created)``:

1. **once** — everything runs in one transaction under a row lock on the run
   (``SELECT … FOR UPDATE``): two requests (a double click, a retried worker) wait for each
   other. The second finds the run posted: with the same idempotency key (by default the run's
   own ``payroll.run:<public id>``) it gets the first result back (``created`` False) and nothing
   is posted; with another key it is refused (``payroll.run.already_posted``). The database
   backs this up: ``PayRun.journal`` is one-to-one and the posting key is unique per
   organisation;
2. **state** — only an approved run posts (state machine, N-02-T05);
3. **Payroll lock date** — the journal is dated the **pay date**; a pay date on or before the
   Payroll (or GL) lock date is refused before anything is built (``PayrollLocked``, 409
   ``lock.violation``): "This pay run can't be posted because the Payroll lock date is
   2026-10-31. Ask an adviser to move the lock date or change the pay date.";
4. **GL mapping** — every account the run needs is mapped (N-02-T09, ``payroll.glmap.missing``);
5. **journal** — ``post_journal`` (C-02: validation, lock dates and closed periods again, journal
   rules, numbering, audit) with type ``payroll``, journal category Payroll (only the
   ``payroll`` process may post it, C-03), lock module ``payroll``, source ``payroll.payrun`` +
   the run's public id, narration "Pay run 2026-25 · 2026-11-22 – 2026-12-05". Lines are built
   **per employee** — each line carries the employee's **contact** (gap-33; created with the
   employee role and linked to the worker when the worker has none) and the employee's
   department **tracking** (M-02-T07) — one line per account and side:

   - Dr gross wages expense (the department's) — earnings;
   - Dr employer contributions expense — employer CPP / EI / QPIP / EHT / WCB…;
   - Cr each liability control account — the employee's statutory deductions plus the employer's
     share owed to the same agency; Cr other deductions payable;
   - Cr net pay clearing (or bank) — the net pay.

   A negative amount (a correction run) goes to the other side. The entry balances because net
   = gross − deductions. Taxable benefits aren't posted (non-cash);
6. **run** — posted, with the journal, who and when, and the key.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import APIException

from numo9.ledger.models import Account, JournalCategory, JournalEntry, JournalType
from numo9.ledger.validation import JournalSpec, LineSpec
from numo9.orgsettings.locks import LockedPeriod, LockViolation, check_lock
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import org_context

from . import glmap
from . import runs as machine
from .models import POSTED_STATUSES, GLPurpose, PayRun, PayRunLine, PayRunStatus

SOURCE_TYPE = "payroll.payrun"
CALLER = "payroll"
ZERO = Decimal("0.00")


class PayrollLocked(LockedPeriod):
    """The pay date is on or before a lock date (409 ``lock.violation``, payroll wording)."""

    def __init__(self, violation: LockViolation) -> None:
        self.violation = violation
        message = _(
            "This pay run can't be posted because the %(module)s lock date is %(date)s. Ask an "
            "adviser to move the lock date or change the pay date."
        ) % {"module": LockModule(violation.module).label, "date": violation.date.isoformat()}
        APIException.__init__(
            self,
            detail={"detail": message, "code": "lock.violation", "lock": violation.as_dict()},
        )


@dataclass(frozen=True)
class PostingResult:
    run: PayRun
    journal: JournalEntry
    created: bool


def default_key(run: PayRun) -> str:
    return f"payroll.run:{run.public_id}"


def worker_contact(worker: Any) -> Any:
    """The worker's contact (gap-33): the linked one, else a new contact with the employee role,
    linked to the worker."""
    from numo9.contacts.models import Contact, ContactPerson, ContactRole
    from numo9.people.models import Worker

    if worker.contact_id is not None and worker.contact.deleted_at is None:
        return worker.contact
    contact = Contact(
        organisation_id=worker.organisation_id,
        display_name=worker.legal_name[:200],
        roles=[ContactRole.EMPLOYEE],
    )
    contact.save()
    ContactPerson(
        organisation_id=worker.organisation_id,
        contact=contact,
        first_name=worker.legal_first_name[:100],
        last_name=worker.legal_last_name[:100],
        email=(worker.email or "").lower(),
    ).save()
    linked = Worker.objects.get(pk=worker.pk)
    linked.contact = contact
    linked.save(update_fields=["contact", "updated_at"])
    worker.contact = contact
    return contact


def _label(purpose: str | None, account: Account) -> str:
    return str(GLPurpose(purpose).label) if purpose else str(account)


def line_specs(line: PayRunLine) -> list[LineSpec]:
    """The journal lines of one employee (module docstring, step 5)."""
    organisation = line.organisation
    amounts: dict[int, Decimal] = defaultdict(lambda: ZERO)  # account pk → debit − credit
    accounts: dict[int, tuple[Account, str | None]] = {}

    def add(purpose: str | None, account: Account | None, signed: Decimal) -> None:
        if purpose is None and account is None:
            return
        found = account or glmap.account_for(organisation, purpose or "", line.department)
        accounts.setdefault(found.pk, (found, purpose))
        amounts[found.pk] += signed

    for item in line.items.select_related("account").order_by("sort", "id"):
        target = glmap.targets(item)
        amount = Decimal(item.amount)
        if target.debit or target.debit_account:
            add(target.debit, target.debit_account, amount)
        if target.credit or target.credit_account:
            add(target.credit, target.credit_account, -amount)
    add(GLPurpose.NET_PAY_CLEARING, None, -Decimal(line.net))
    contact = worker_contact(line.worker)
    name = str(line.worker)
    specs: list[LineSpec] = []
    for pk, signed in amounts.items():
        if not signed:
            continue
        account, purpose = accounts[pk]
        specs.append(
            LineSpec(
                account=account,
                debit=signed if signed > 0 else ZERO,
                credit=-signed if signed < 0 else ZERO,
                contact=contact,
                tracking=dict(line.tracking or {}),
                description=f"{name} · {_label(purpose, account)}",
            )
        )
    # Debits first, then credits: easier to read.
    specs.sort(key=lambda spec: 0 if spec.debit else 1)
    return specs


def build_spec(run: PayRun) -> JournalSpec:
    lines: list[LineSpec] = []
    for line in run.lines.select_related("worker", "worker__contact", "department").order_by(
        "worker__legal_last_name", "worker__legal_first_name", "id"
    ):
        lines.extend(line_specs(line))
    narration = _("%(run)s · %(start)s – %(end)s") % {
        "run": str(run),
        "start": run.period_start.isoformat(),
        "end": run.period_end.isoformat(),
    }
    return JournalSpec(
        date=run.pay_date,
        lines=tuple(lines),
        type=JournalType.PAYROLL,
        journal_type=JournalCategory.PAYROLL,
        narration=narration,
        source_type=SOURCE_TYPE,
        source_id=str(run.public_id),
    )


def assert_open(run: PayRun, user: Any) -> None:
    violation = check_lock(run.organisation, LockModule.PAYROLL, run.pay_date, user)
    if violation is not None:
        raise PayrollLocked(violation)


def _already_posted(current: PayRun, key: str) -> PostingResult:
    if current.journal_id is not None and current.posting_key == key:
        return PostingResult(current, current.journal, False)  # type: ignore[arg-type]
    raise machine.PayRunRefused(
        _("%(run)s is already posted (journal %(journal)s): a pay run posts once."),
        code="payroll.run.already_posted",
        params={
            "run": str(current),
            "journal": current.journal.number if current.journal is not None else "—",
        },
    )


def post(run: PayRun, user: Any = None, *, idempotency_key: str = "") -> PostingResult:
    """Post an approved run (module docstring)."""
    from numo9.ledger.services import post_journal

    person = machine.person(user)
    with org_context(run.organisation), transaction.atomic():
        current = machine.locked(run)
        key = (idempotency_key or "").strip()[:120] or default_key(current)
        if current.status in POSTED_STATUSES or current.status == PayRunStatus.VOIDED:
            return _already_posted(current, key)
        machine.assert_transition(current, PayRunStatus.POSTED)
        if current.stale:
            raise machine.PayRunRefused(
                _("%(run)s changed after it was calculated. Recalculate it, then submit."),
                code="payroll.run.stale",
                params={"run": str(current)},
            )
        assert_open(current, person)
        glmap.assert_mapped(current)
        entry = post_journal(
            build_spec(current),
            organisation=current.organisation,
            user=person,
            module=LockModule.PAYROLL,
            caller=CALLER,
        )
        posted = machine._move(
            current,
            PayRunStatus.POSTED,
            actor=person,
            meta={"journal": entry.number, "posting_key": key},
            journal=entry,
            posted_at=timezone.now(),
            posted_by=person,
            posting_key=key,
        )
        from numo9.public_api.events import payrun_posted

        payrun_posted(posted, entry)  # W-01-T21: webhook event (totals only), same transaction
        return PostingResult(posted, entry, True)
