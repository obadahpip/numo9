"""The posting service (C-02-T08): the only code that writes journal entries' lines.

``post_journal(spec, user=…, module=…)`` posts a journal in **one transaction**:

1. **validate** — ``validate_journal`` (C-02-T06): every rule, every problem listed;
2. **period** — ``assert_can_post`` (C-02-T07): lock dates (the module's and the GL's) and
   closed periods, for the entry's date and the person;
2b. **rules** — ``check_policy`` (C-03): journal types, account flags, expense-journal rules;
   then the **pre-post cash hook** ``cash_rule`` (C-03-T08, F-07-T03): every bank/cash line of
   any source (journal, spend, transfer, payment, payroll…) against the organisation's
   negative-balance policy — ``NegativeBalanceBlocked`` / ``NegativeBalanceWarning``;
3. **insert** — the entry as a draft, then its lines (``bulk_create``; the append-only trigger
   allows lines only while the entry is a draft, C-02-T04);
4. **sequence** — the organisation's next journal number (``allocate_journal_number``,
   C-02-T05): taken last, so the row lock on the sequence is held for as short a time as possible;
5. **status Posted** — number, ``posted_by``, ``posted_at``;
6. **audit** — one event ``ledger.journalentry.posted`` (A-04) with the number, date, type,
   source and every line (account, debit, credit, book, contact).

Any failure rolls the whole transaction back: no entry, no line, no number used (the next
posting gets it), no audit event.

**States** (C-02-T09) — explicit transitions only, anything else raises ``IllegalTransition``
(``ledger.journal.illegal_transition``):

    Draft ──submit()──▶ Awaiting approval ──post_entry()──▶ Posted ──reverse()──▶ Reversed
      │                  │  ▲                                  ▲
      │                  └──┘ return_to_draft()                │
      └──────────────────── post_entry() ──────────────────────┘

``save_draft(spec)`` keeps a journal as a draft (validated, not checked against lock dates: a
draft in a locked period may be kept); ``submit`` sends it for approval (who may approve is
C-04); ``post_entry`` posts a draft or an approved entry through steps 1–6 with its stored lines;
``reverse`` (C-02-T10) is the only way out of Posted. Reversed is final.

**Reversal** (C-02-T10) — ``reverse(entry, date=…)`` posts the mirror entry (debits ↔ credits,
same books, contacts and tracking) with ``reversal_of`` = the original, under a row lock on the
original, and marks the original Reversed: corrections never edit a posted entry.

Every module posts through this service — sales invoices, bills, payments, payroll, manual
journals (C-04), opening balances (C-05); nothing else writes ``JournalLine`` (import-linter
contract, C-02-T14).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit import service as audit
from numo9.contacts.models import Contact
from numo9.orgsettings.locks import acting_user
from numo9.orgsettings.models import LockModule
from numo9.tenancy.context import acting_practice, current_org, org_context
from numo9.tenancy.models import Organisation

from .approvals import assert_approved
from .models import (
    JournalEntry,
    JournalLine,
    JournalOverride,
    JournalStatus,
    JournalType,
    LedgerError,
)
from .periods import assert_can_post
from .policy import auto_reverse_rule, cash_rule, check_policy
from .sequence import allocate_journal_number, format_journal_number
from .validation import JournalSpec, LineSpec, ValidatedJournal, validate_journal

#: ``user`` not given: the person of the audit context (a request's user; None for a system job).
ACTING: Any = object()
#: ``caller`` of the re-posts of find & recode (C-07-T05): no approval gate, no cash guard.
RECODE_CALLER = "recode"


#: Called with a journal entry after its header and lines are written (draft saved, posted,
#: reversed), in the same transaction: entries and lines are written with bulk inserts and
#: updates that send no model signals. The global search registers its indexer here (A-09-T03).
ENTRY_WRITTEN: list[Any] = []


def _written(entry: JournalEntry) -> JournalEntry:
    for hook in list(ENTRY_WRITTEN):
        hook(entry)
    return entry


def _organisation(organisation: Organisation | None) -> Organisation:
    active = current_org()
    organisation = organisation or active
    if organisation is None:
        raise ValueError("Post a journal inside org_context() or pass organisation=.")
    if active is not None and active.pk != organisation.pk:
        raise ValueError("Journals are posted in the active organisation only.")
    return organisation


def _total(checked: ValidatedJournal) -> Any:
    """The journal's amount for the approval gate: the larger book's debits."""
    return max((debit for debit, _credit in checked.totals.values()), default=0)


def _contact_id(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, Contact):
        return int(value.pk)
    return int(value)


def _project_id(value: Any) -> int | None:
    if value is None or value == "":
        return None
    return int(getattr(value, "pk", value))


def _lines(entry: JournalEntry, checked: ValidatedJournal) -> list[JournalLine]:
    return [
        JournalLine(
            organisation_id=entry.organisation_id,
            entry=entry,
            line_no=line.line_no,
            account=line.account,
            debit=line.debit,
            credit=line.credit,
            book=line.book,
            contact_id=_contact_id(line.spec.contact),
            tracking=dict(line.spec.tracking or {}),
            project_id=_project_id(line.spec.project),
            description=" ".join((line.spec.description or "").split())[:500],
            tax_code=line.spec.tax_code or "",
            tax_category_id=line.tax_category_id,
            currency=line.currency,
            foreign_amount=line.foreign_amount,
            exchange_rate=line.exchange_rate,
        )
        for line in checked.lines
    ]


def _audit_lines(lines: list[JournalLine]) -> list[dict[str, Any]]:
    return [
        {
            "line": line.line_no,
            "account": {"id": str(line.account.public_id), "label": str(line.account)},
            "debit": f"{line.debit:.2f}",
            "credit": f"{line.credit:.2f}",
            "book": line.book,
            "contact": str(line.contact_id) if line.contact_id else None,
            "project": line.project_id,
            "tax_category": line.tax_category_id,
            **(
                {"currency": line.currency, "foreign_amount": f"{line.foreign_amount:.2f}"}
                if line.currency and line.foreign_amount is not None
                else {}
            ),
        }
        for line in lines
    ]


def _number_and_post(
    entry: JournalEntry, lines: list[JournalLine], user: Any, previous_status: str
) -> JournalEntry:
    """Steps 4–6 for an entry whose lines are written: number, Posted, audit event."""
    number = allocate_journal_number(entry.organisation)
    posted_at = timezone.now()
    posted_by = user if getattr(user, "is_authenticated", False) else None
    JournalEntry._base_manager.filter(pk=entry.pk).update(
        status=JournalStatus.POSTED,
        number=number,
        posted_at=posted_at,
        posted_by=posted_by,
        updated_at=posted_at,
    )
    entry.status, entry.number = JournalStatus.POSTED, number
    entry.posted_at, entry.posted_by = posted_at, posted_by
    audit.record(
        "ledger.journalentry.posted",
        obj=entry,
        changes={"status": [previous_status, JournalStatus.POSTED], "number": [None, number]},
        meta={
            "number": format_journal_number(entry.organisation, number),
            "date": entry.date.isoformat(),
            "type": entry.type,
            "journal_type": entry.journal_type,
            "source": {"type": entry.source_type, "id": entry.source_id}
            if entry.source_type
            else None,
            "reversal_of": entry.reversal_of.number if entry.reversal_of is not None else None,
            "lines": _audit_lines(lines),
        },
        actor=posted_by,
    )
    return _written(entry)


#: Checks run on every posting after the lock and period checks, before anything is written:
#: ``guard(validated_journal, spec, organisation, person)`` raises to refuse. Other apps append
#: theirs in ``AppConfig.ready`` (the tax app: the Tax lock, G-03-T07).
POSTING_GUARDS: list[Any] = []
#: Called after an entry is posted, in the same transaction:
#: ``hook(entry, validated_journal, spec, organisation, person)`` (the tax app records late
#: adjustments, G-03-T08).
POSTED_HOOKS: list[Any] = []


def post_journal(
    spec: JournalSpec,
    *,
    organisation: Organisation | None = None,
    user: Any = ACTING,
    module: str = LockModule.GL,
    reversal_of: JournalEntry | None = None,
    caller: str | None = None,
    attachments: Sequence[Any] = (),
    override_reason: str = "",
) -> JournalEntry:
    """Validate, check the period, insert, number and post ``spec`` — all or nothing.

    ``module`` is the lock module of the posting's source (``ar`` for a sales invoice, ``ap`` for
    a bill…); ``user`` defaults to the audit context's person (advisers pass an advisers-only
    lock; a system job is stopped like everyone).
    """
    organisation = _organisation(organisation)
    person = acting_user() if user is ACTING else user
    with org_context(organisation, acting_practice()), transaction.atomic():
        checked = validate_journal(spec, organisation)
        assert_can_post(organisation, spec.date, person, module)
        for guard in POSTING_GUARDS:  # e.g. the Tax lock on journals with tax (G-03-T07)
            guard(checked, spec, organisation, person)
        # C-04-T03: a manual journal over the threshold needs approval — not the re-post of a
        # recode (C-07-T05), which carries an entry that posted already with new coding.
        if reversal_of is None and caller != RECODE_CALLER:
            assert_approved(None, organisation, _total(checked), spec.type)
        documents = list({document.pk: document for document in attachments}.values())
        if reversal_of is None:  # a reversal mirrors an entry that passed the rules
            check_policy(
                checked, caller=caller, attachments=len(documents), organisation=organisation
            )
        if reversal_of is None:
            auto_reverse_rule(spec, organisation, person)
        overridden = (
            cash_rule(checked, organisation, person, override_reason, caller=caller)
            if reversal_of is None
            else []
        )
        entry = JournalEntry(
            organisation=organisation,
            date=spec.date,
            type=spec.type,
            journal_type=spec.journal_type,
            narration=spec.narration,
            source_type=spec.source_type,
            source_id=str(spec.source_id or ""),
            book_scope=checked.book_scope,
            reversal_of=reversal_of,
            auto_reverse_on=spec.auto_reverse_on if reversal_of is None else None,
            status=JournalStatus.DRAFT,
            created_by=person if getattr(person, "is_authenticated", False) else None,
        )
        # The draft is an intermediate row of this transaction: the posting event (below) is its
        # audit record, so the draft is inserted without a "created" event of its own.
        JournalEntry.objects.bulk_create([entry])
        lines = _lines(entry, checked)
        JournalLine.objects.bulk_create(lines)
        _attach(entry, documents, person)
        posted = _number_and_post(entry, lines, person, JournalStatus.DRAFT)
        _record_override(posted, overridden, override_reason, person)
        for hook in POSTED_HOOKS:
            hook(posted, checked, spec, organisation, person)
        return posted


def _record_override(entry: JournalEntry, shortfalls: list[Any], reason: str, person: Any) -> None:
    """An adviser posted past the cash guard (C-03-T08): keep who, when, why and what."""
    if not shortfalls:
        return
    by = person if getattr(person, "is_authenticated", False) else None
    details = [p.as_dict() for p in shortfalls]
    override = JournalOverride.objects.create(
        organisation=entry.organisation,
        entry=entry,
        reason=reason.strip(),
        user=by,
        shortfalls=details,
    )
    audit.record(
        "ledger.journalentry.override",
        obj=entry,
        changes={},
        meta={
            "number": format_journal_number(entry.organisation, entry.number),
            "reason": override.reason,
            "shortfalls": [d["message"] for d in details],
            # F-07-T12: where it came from (a journal, a spend, a transfer, a payment…) and
            # what the policy said for each account (``warn``; ``action`` / ``account_type``
            # are set by the banking policy, absent under the C-03 fallback)
            "source": entry.source_type or entry.type,
            "actions": [
                {"account_type": d["account_type"], "action": d["action"]}
                for d in details
                if "action" in d
            ],
        },
        actor=by,
    )


def _attach(entry: JournalEntry, documents: Sequence[Any], person: Any) -> None:
    """The supporting documents of a journal posted in one go (A-06 attachments)."""
    if not documents:
        return
    from numo9.files.attachments import attach

    for document in documents:
        attach(
            document,
            "ledger.JournalEntry",
            entry.public_id,
            user=person if getattr(person, "is_authenticated", False) else None,
        )


def attachment_count(entry: JournalEntry) -> int:
    """Documents attached to the journal (detached ones and deleted documents don't count)."""
    from django.contrib.contenttypes.models import ContentType

    from numo9.files.models import Attachment

    return (
        Attachment.objects.filter(
            content_type=ContentType.objects.get_for_model(JournalEntry),
            object_public_id=entry.public_id,
            deleted_at__isnull=True,
            document__deleted_at__isnull=True,
        )
        .values("document")
        .distinct()
        .count()
    )


# ---- states (C-02-T09) ---------------------------------------------------------------------

#: The allowed transitions; Posted → Reversed only through ``reverse()`` (C-02-T10).
TRANSITIONS: dict[str, frozenset[str]] = {
    JournalStatus.DRAFT: frozenset({JournalStatus.AWAITING_APPROVAL, JournalStatus.POSTED}),
    JournalStatus.AWAITING_APPROVAL: frozenset({JournalStatus.DRAFT, JournalStatus.POSTED}),
    JournalStatus.POSTED: frozenset({JournalStatus.REVERSED}),
    JournalStatus.REVERSED: frozenset(),
}


class IllegalTransition(LedgerError):
    """A status change the state machine doesn't allow."""


def _status_label(status: str) -> str:
    return str(JournalStatus(status).label).lower()


def assert_transition(entry: JournalEntry, to: str) -> None:
    """Raise ``IllegalTransition`` unless ``entry.status → to`` is allowed."""
    if to not in TRANSITIONS.get(entry.status, frozenset()):
        raise IllegalTransition(
            _("%(journal)s is %(from)s: it can't become %(to)s."),
            code="ledger.journal.illegal_transition",
            params={
                "journal": str(entry),
                "from": _status_label(entry.status),
                "to": _status_label(to),
            },
        )


def _locked(entry: JournalEntry) -> JournalEntry:
    """The entry reloaded under a row lock (two people acting on it wait for each other)."""
    locked: JournalEntry = JournalEntry.objects.select_for_update().get(pk=entry.pk)
    return locked


def _spec_of(entry: JournalEntry) -> JournalSpec:
    lines = entry.lines.order_by("line_no").select_related("account")
    return JournalSpec(
        date=entry.date,
        type=entry.type,
        journal_type=entry.journal_type,
        auto_reverse_on=entry.auto_reverse_on,
        narration=entry.narration,
        source_type=entry.source_type,
        source_id=entry.source_id,
        lines=tuple(
            LineSpec(
                account=line.account,
                debit=line.debit,
                credit=line.credit,
                book=line.book,
                contact=line.contact_id,
                tracking=line.tracking,
                project=line.project_id,
                description=line.description,
                tax_code=line.tax_code,
                tax_category=line.tax_category_id,
                currency=line.currency or "",
                foreign_amount=line.foreign_amount,
                exchange_rate=line.exchange_rate,
            )
            for line in lines
        ),
    )


def save_draft(
    spec: JournalSpec,
    *,
    entry: JournalEntry | None = None,
    organisation: Organisation | None = None,
    user: Any = ACTING,
) -> JournalEntry:
    """Create a draft from ``spec``, or replace a draft's header and lines (validated)."""
    organisation = _organisation(organisation)
    person = acting_user() if user is ACTING else user
    with org_context(organisation, acting_practice()), transaction.atomic():
        checked = validate_journal(spec, organisation)
        auto_reverse_rule(spec, organisation, person)
        if entry is None:
            entry = JournalEntry(
                organisation=organisation,
                created_by=person if getattr(person, "is_authenticated", False) else None,
            )
        else:
            entry = _locked(entry)
            if entry.status != JournalStatus.DRAFT:
                raise IllegalTransition(
                    _("%(journal)s is %(status)s: only drafts can be edited."),
                    code="ledger.journal.not_draft",
                    params={"journal": str(entry), "status": _status_label(entry.status)},
                )
        previous_type = entry.journal_type if entry.pk is not None else None
        entry.date, entry.type, entry.narration = spec.date, spec.type, spec.narration
        entry.journal_type = spec.journal_type
        entry.auto_reverse_on = spec.auto_reverse_on
        entry.source_type, entry.source_id = spec.source_type, str(spec.source_id or "")
        entry.book_scope = checked.book_scope
        entry.save()
        JournalLine.objects.filter(entry=entry).delete()
        JournalLine.objects.bulk_create(_lines(entry, checked))
        if previous_type is not None and previous_type != entry.journal_type:
            audit.record(
                "ledger.journalentry.type_changed",
                obj=entry,
                changes={"journal_type": [previous_type, entry.journal_type]},
                meta={},
                actor=person if getattr(person, "is_authenticated", False) else None,
            )
        return _written(entry)


def _move(entry: JournalEntry, to: str) -> JournalEntry:
    with org_context(entry.organisation, acting_practice()), transaction.atomic():
        entry = _locked(entry)
        assert_transition(entry, to)
        entry.status = to
        entry.save()
        return _written(entry)  # the search index shows the new state (C-04-T14)


def submit(entry: JournalEntry) -> JournalEntry:
    """Draft → Awaiting approval."""
    return _move(entry, JournalStatus.AWAITING_APPROVAL)


def return_to_draft(entry: JournalEntry) -> JournalEntry:
    """Awaiting approval → Draft (sent back for changes)."""
    return _move(entry, JournalStatus.DRAFT)


def post_entry(
    entry: JournalEntry,
    *,
    user: Any = ACTING,
    module: str = LockModule.GL,
    caller: str | None = None,
    override_reason: str = "",
) -> JournalEntry:
    """Draft or Awaiting approval → Posted: steps 1–6 of ``post_journal`` on its stored lines."""
    person = acting_user() if user is ACTING else user
    organisation = entry.organisation
    with org_context(organisation, acting_practice()), transaction.atomic():
        entry = _locked(entry)
        assert_transition(entry, JournalStatus.POSTED)
        spec = _spec_of(entry)
        checked = validate_journal(spec, organisation)
        assert_can_post(organisation, entry.date, person, module)
        for guard in POSTING_GUARDS:
            guard(checked, spec, organisation, person)
        assert_approved(entry, organisation, _total(checked), entry.type)
        check_policy(
            checked,
            caller=caller,
            attachments=attachment_count(entry),
            organisation=organisation,
        )
        auto_reverse_rule(spec, organisation, person)
        overridden = cash_rule(checked, organisation, person, override_reason, caller=caller)
        if entry.book_scope != checked.book_scope:
            JournalEntry._base_manager.filter(pk=entry.pk).update(book_scope=checked.book_scope)
            entry.book_scope = checked.book_scope
        lines = list(entry.lines.order_by("line_no").select_related("account"))
        posted = _number_and_post(entry, lines, person, entry.status)
        _record_override(posted, overridden, override_reason, person)
        for hook in POSTED_HOOKS:
            hook(posted, checked, spec, organisation, person)
        return posted


# ---- reversal (C-02-T10) ----------------------------------------------------------------------


def reverse(
    entry: JournalEntry,
    *,
    date: Any = None,
    narration: str = "",
    user: Any = ACTING,
    module: str = LockModule.GL,
) -> JournalEntry:
    """Posted → Reversed: post the mirror entry (debits ↔ credits) linked to the original.

    The original is locked (``SELECT … FOR UPDATE``) so two people can't reverse it at once; the
    reversal is a new posted entry with its own number, type ``reversal``, the same source and
    ``reversal_of`` = the original, dated ``date`` (the original's date by default) and checked
    against lock dates and closed periods on that date. A reversal can't itself be reversed
    (``ledger.journal.reversal_of_reversal``) and an entry is reversed once (Reversed is final).
    Together they net to zero in every book.
    """
    person = acting_user() if user is ACTING else user
    organisation = entry.organisation
    with org_context(organisation, acting_practice()), transaction.atomic():
        original = _locked(entry)
        if original.reversal_of_id is not None:
            raise IllegalTransition(
                _(
                    "%(journal)s reverses another journal: it can't be reversed itself. Post a new "
                    "journal instead."
                ),
                code="ledger.journal.reversal_of_reversal",
                params={"journal": str(original)},
            )
        assert_transition(original, JournalStatus.REVERSED)
        number = format_journal_number(organisation, original.number)
        lines = original.lines.order_by("line_no").select_related("account")
        spec = JournalSpec(
            date=date or original.date,
            type=JournalType.REVERSAL,
            journal_type=original.journal_type,
            narration=narration or _("Reversal of %(number)s") % {"number": number},
            source_type=original.source_type,
            source_id=original.source_id,
            lines=tuple(
                LineSpec(
                    account=line.account,
                    debit=line.credit,
                    credit=line.debit,
                    book=line.book,
                    contact=line.contact_id,
                    tracking=line.tracking,
                    project=line.project_id,
                    description=line.description,
                    tax_code=line.tax_code,
                    tax_category=line.tax_category_id,
                    # R-02-T01: the reversal mirrors the foreign amount too.
                    currency=line.currency or "",
                    foreign_amount=-line.foreign_amount
                    if line.foreign_amount is not None
                    else None,
                    exchange_rate=line.exchange_rate,
                )
                for line in lines
            ),
        )
        reversal = post_journal(spec, user=person, module=module, reversal_of=original)
        now = timezone.now()
        JournalEntry._base_manager.filter(pk=original.pk).update(
            status=JournalStatus.REVERSED, updated_at=now
        )
        original.status = JournalStatus.REVERSED
        audit.record(
            "ledger.journalentry.reversed",
            obj=original,
            changes={"status": [JournalStatus.POSTED, JournalStatus.REVERSED]},
            meta={
                "number": number,
                "reversed_by": format_journal_number(organisation, reversal.number),
                "date": spec.date.isoformat(),
            },
            actor=person if getattr(person, "is_authenticated", False) else None,
        )
        _written(original)
        return reversal
