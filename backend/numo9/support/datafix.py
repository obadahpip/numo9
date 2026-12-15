"""Data-fix framework (T-05H-T14): production data corrections as reviewed code, one per ticket.

Ledger history is never edited. A data fix may only

- **reverse** a posted journal (``ctx.reverse(entry, reason)`` → ``ledger.services.reverse``),
- post an **adjusting** journal (``ctx.adjust(date, lines, narration)`` →
  ``ledger.services.post_journal``, type ``adjustment``, category *Adjusting*), or
- make an **audited field update** on a non-ledger record (``ctx.update(obj, field=value,
  reason=…)`` — journal entries and lines are refused: history is corrected by journals only),

all through the engines that validate them (balanced, open period, lock dates, accounts of the
organisation). A fix is a ``DataFix`` subclass registered for its ticket::

    @register("1234")
    class FixDuplicateFee(DataFix):
        title = "Reverse the duplicated Stripe fee journal of 2026-11-09"

        def run(self, ctx: FixContext) -> None:
            entry = JournalEntry.objects.get(number=...)
            ctx.reverse(entry, "Duplicated by the payout retry (ticket #1234)")

kept in ``numo9/support/datafixes/t<ticket>.py`` on the ``fix/<ticket>-…`` branch, and run with
``manage.py data_fix <ticket> --org <id> --dry-run`` then ``--apply``.

**Organisation scope.** The run is inside the organisation's tenant context (scoped managers
and row-level security see only its rows) and every record an operation touches must belong to
it: anything else raises ``CrossOrgTarget`` and nothing is written.

**Dry run.** The fix runs for real inside a transaction that is rolled back: the engines check
everything they would check on apply, and the printed diff lists each operation (journal lines
with debits and credits, field ``old → new``); nothing — journals, numbers, audit — remains.

**Audit.** Every audit event written while the fix applies — the engines' own (journal posted,
reversed, record changed) and the framework's ``support.data_fix.*`` — carries
``meta.ticket`` and ``meta.data_fix``, and is attributed to "Data fix #<ticket>".
"""

from __future__ import annotations

import datetime as dt
import importlib
import pkgutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import models, transaction

from numo9.audit.context import audit_context
from numo9.audit.models import ActorKind
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

ZERO = Decimal("0.00")


class DataFixError(Exception):
    """A data fix refused (message for the operator)."""


class CrossOrgTarget(DataFixError):
    """An operation named a record of another organisation."""


class UnknownFix(DataFixError):
    pass


@dataclass
class Operation:
    kind: str  # reverse | adjust | update
    summary: str
    lines: list[str] = field(default_factory=list)

    def render(self) -> str:
        return "\n".join([f"- {self.summary}", *(f"    {line}" for line in self.lines)])


class DataFix:
    """One ticket's correction (see the module docstring)."""

    ticket: str = ""
    title: str = ""

    def run(self, ctx: FixContext) -> None:  # pragma: no cover — every fix overrides
        raise NotImplementedError


REGISTRY: dict[str, type[DataFix]] = {}


def register(ticket: str) -> Callable[[type[DataFix]], type[DataFix]]:
    def decorate(cls: type[DataFix]) -> type[DataFix]:
        key = str(ticket).lstrip("#")
        if key in REGISTRY and REGISTRY[key] is not cls:
            raise DataFixError(f"Ticket {key} already has a data fix ({REGISTRY[key].__name__}).")
        cls.ticket = key
        REGISTRY[key] = cls
        return cls

    return decorate


def discover() -> None:
    """Import every module of ``numo9.support.datafixes`` (each registers its fix)."""
    package = importlib.import_module("numo9.support.datafixes")
    for info in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{info.name}")


def get_fix(ticket: str) -> type[DataFix]:
    discover()
    key = str(ticket).lstrip("#")
    if key not in REGISTRY:
        raise UnknownFix(f"No data fix is registered for ticket {key}.")
    return REGISTRY[key]


def _money(value: Any) -> str:
    return f"{Decimal(value or 0):,.2f}"


class FixContext:
    """The operations a fix may perform, all limited to ``organisation``."""

    def __init__(self, organisation: Organisation, ticket: str, *, apply: bool) -> None:
        self.organisation = organisation
        self.ticket = ticket
        self.apply = apply
        self.operations: list[Operation] = []

    # ---- scope -----------------------------------------------------------------------------

    def check(self, obj: models.Model) -> None:
        owner = getattr(obj, "organisation_id", None)
        if owner != self.organisation.pk:
            raise CrossOrgTarget(
                f"{obj._meta.label} {getattr(obj, 'public_id', obj.pk)} belongs to another "
                f"organisation than {self.organisation.public_id}: refused, nothing written."
            )

    # ---- operations ------------------------------------------------------------------------

    def reverse(self, entry: Any, reason: str, *, date: dt.date | None = None) -> Any:
        from numo9.ledger.services import reverse

        self.check(entry)
        reversal = reverse(
            entry, date=date, narration=f"Data fix #{self.ticket}: {reason}", user=None
        )
        self.operations.append(
            Operation(
                "reverse",
                f"Reverse journal {entry.number or entry.public_id} dated {entry.date} — {reason}",
                [
                    f"{line.account.code} {line.account}: debit {_money(line.debit)} "
                    f"credit {_money(line.credit)} [{line.book}]"
                    for line in reversal.lines.select_related("account").order_by("line_no")
                ],
            )
        )
        return reversal

    def adjust(
        self, date: dt.date, lines: Iterable[Any], narration: str, *, book: str | None = None
    ) -> Any:
        """Post an adjusting journal; ``lines`` are ``ledger.validation.LineSpec``."""
        from numo9.ledger.models import Account, JournalCategory, JournalType
        from numo9.ledger.services import post_journal
        from numo9.ledger.validation import JournalSpec

        specs = list(lines)
        for spec in specs:
            account = spec.account
            if not isinstance(account, Account):
                account = Account._base_manager.get(pk=account)
            self.check(account)
            if spec.contact is not None and hasattr(spec.contact, "organisation_id"):
                self.check(spec.contact)
        entry = post_journal(
            JournalSpec(
                date=date,
                lines=specs,
                type=JournalType.ADJUSTMENT,
                journal_type=JournalCategory.ADJUSTING,
                narration=f"Data fix #{self.ticket}: {narration}",
                source_type="support.datafix",
                source_id=self.ticket,
            ),
            organisation=self.organisation,
            user=None,
        )
        self.operations.append(
            Operation(
                "adjust",
                f"Post adjusting journal {entry.number} dated {date} — {narration}",
                [
                    f"{line.account.code} {line.account}: debit {_money(line.debit)} "
                    f"credit {_money(line.credit)} [{line.book}]"
                    for line in entry.lines.select_related("account").order_by("line_no")
                ],
            )
        )
        return entry

    def update(self, obj: models.Model, *, reason: str, **values: Any) -> models.Model:
        """An audited field update on a non-ledger record of the organisation."""
        from numo9.audit.service import record

        self.check(obj)
        if obj._meta.app_label == "ledger" and obj._meta.model_name in (
            "journalentry",
            "journalline",
        ):
            raise DataFixError(
                "Journals are corrected by reversal or adjusting journals, never edited."
            )
        names = [f.name for f in obj._meta.concrete_fields]
        unknown = sorted(set(values) - set(names))
        if unknown or "organisation" in values:
            raise DataFixError(
                f"Not an updatable field of {obj._meta.label}: {unknown or ['organisation']}."
            )
        changes = {name: [getattr(obj, name), value] for name, value in values.items()}
        for name, value in values.items():
            setattr(obj, name, value)
        obj.save(update_fields=[*values, *(["updated_at"] if "updated_at" in names else [])])
        record(
            "support.data_fix.field_updated",
            obj=obj,
            organisation=self.organisation,
            changes=changes,
            meta={"reason": reason},
        )
        self.operations.append(
            Operation(
                "update",
                f"Update {obj._meta.label} {getattr(obj, 'public_id', obj.pk)} — {reason}",
                [f"{name}: {old!r} → {new!r}" for name, (old, new) in changes.items()],
            )
        )
        return obj


class _DryRun(Exception):
    pass


@dataclass
class FixResult:
    ticket: str
    title: str
    applied: bool
    operations: list[Operation]

    def render(self) -> str:
        head = f"Data fix #{self.ticket}: {self.title} — {'APPLIED' if self.applied else 'DRY RUN'}"
        body = [op.render() for op in self.operations] or ["- (no change)"]
        return "\n".join([head, *body])


def run_fix(ticket: str, organisation: Organisation, *, apply: bool) -> FixResult:
    """Run the fix of ``ticket`` for ``organisation`` (dry run unless ``apply``)."""
    from numo9.audit.service import record

    from .models import SupportRequest

    key = str(ticket).lstrip("#")
    if not key.isdigit() or not SupportRequest.objects.filter(pk=int(key)).exists():
        raise DataFixError(f"There is no support ticket #{key}: a data fix needs its ticket.")
    fix_class = get_fix(key)
    fix = fix_class()
    ctx = FixContext(organisation, key, apply=apply)
    meta = {"ticket": key, "data_fix": fix_class.__name__}
    try:
        with (
            audit_context(kind=ActorKind.SYSTEM.value, label=f"Data fix #{key}", meta=meta),
            org_context(organisation),
            transaction.atomic(),
        ):
            fix.run(ctx)
            record(
                "support.data_fix.applied",
                object_type="support.DataFix",
                object_id=key,
                object_label=fix.title[:300],
                organisation=organisation,
                meta={"operations": [op.summary for op in ctx.operations]},
            )
            if not apply:
                raise _DryRun
    except _DryRun:
        pass
    return FixResult(key, fix.title, apply, ctx.operations)
