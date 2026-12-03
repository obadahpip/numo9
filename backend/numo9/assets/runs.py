"""Book depreciation runs (I-02): preview, post and roll back "Run depreciation to <period end>".

**Preview** (I-02-T05) — ``preview(organisation, period_end)`` works out, without writing
anything, every **registered** asset's accounting-book charge up to ``period_end`` (a month end):

- an asset already charged by a posted run continues from the month after that run's period end,
  with the accumulated amortization the run left (``DepreciationLine.closing_accumulated``) — and,
  for declining balance, the accumulated amortization at the start of the fiscal year, so the year
  continues on its opening value;
- an asset never charged starts from its first month (in-service date and convention) — or, when it
  was bought before the register's start date (I-01-T08, the conversion date), from that date with
  its opening accumulated amortization;
- a partially disposed asset (I-05) continues from its disposal with the cost still carried
  (``disposals.carried``);
- so **catch-up periods** come by themselves: an asset registered late (in service in August, first
  run in November) is charged August…November in the November run (``PreviewLine.catch_up``), and a
  run after a gap of several months charges every month of the gap.

Each asset's months are run through the shared calculators (``numo9.assets.book.schedule``,
monthly periods inside the organisation's fiscal years — the same functions as the schedule
preview), so the run's total is the sum of the per-asset schedules by construction. Assets whose
books can't be calculated (a registered asset always can — the registration rules require the
fields) are listed in ``skipped`` with what is missing; assets with nothing to charge (fully
amortized, not yet in service) give no line. Lines are grouped by asset type (``by_type``) with the
type's expense and accumulated-amortization accounts — the journal's lines (I-02-T06).

The period is checked first (``check_period``): a month end, not after the current month, after
the latest posted run (equal → "already run", naming its journal).

**Post** (I-02-T06) — ``post_run(organisation, period_end, user=…)`` turns the preview into **one
balanced journal** through the ledger's posting service (C-02 ``post_journal``: the only code that
writes journal lines — import-linter contract): dated the period end, journal type
``depreciation`` (``JournalCategory.DEPRECIATION``, posted by its own process, caller
``depreciation``), every line in the **accounting book**, per asset type one debit to its
amortization expense account and one credit to its accumulated amortization account for the type's
total (descriptions name the type), source ``assets.depreciation_run`` + the run's public id. The
run (status Posted, its lines, journal, total, who and when) and the journal commit together or not
at all, in **one transaction** holding a PostgreSQL **advisory lock** per organisation
(``pg_advisory_xact_lock(7302, organisation)``): two people — or a person and the monthly auto-run
— posting at once are serialised, and the second finds the period posted ("already posted", a
conflict) instead of posting twice; the database's one-posted-run-per-period constraint backs it
up. The scheduler asks for the existing run instead (``if_posted="return"``, I-02-T09). An event
``assets.depreciation_run.posted`` records the period, journal and total.

**Lock dates** (I-02-T07) — a run posts into the general ledger, so a period end **on or before
the GL lock date** that applies to the person (A-05: everyone / everyone except advisers; a
scheduled run is stopped like everyone) is refused before anything is worked out, and the message
names the lock: "GL locked to 30 Jun 2026: …" (``assets.depreciation.locked``, a conflict). The
preview refuses it too, so the wizard says so at step 1. A closed period (C-06) or a lock set
between the check and the posting is caught from the posting service and answered the same way.

**Rollback** (I-02-T08) — ``rollback_run(run, reason=…, user=…)`` undoes the **latest** posted run
only (an earlier one is refused naming the latest: runs are rolled back newest first), only while
its period end is after the GL lock (the same named refusal), and only with a **reason** (10
characters at least). The journal is reversed through the ledger (``ledger.services.reverse``:
the mirror entry dated the period end, the original marked Reversed — never edited or deleted);
the run becomes *Rolled back* with the reversal journal, who, when and the reason. Book values are
restored by construction: the next preview starts from the last *posted* run's lines, so the period
can be run again. An event ``assets.depreciation_run.rolled_back`` keeps the reason, both
journals and the total; the run's own audit diff shows the status change.
"""

from __future__ import annotations

import calendar
import datetime as dt
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .book import ZERO, BookSettings, IncompleteSettings, Period, year_of
from .book import schedule as book_schedule
from .models import AssetStatus, FixedAsset
from .run_models import DepreciationLine, DepreciationRun, RunSource, RunStatus

#: Refusals answered with HTTP 409 by the API (the state of the books, not the input).
CONFLICT_CODES = frozenset(
    {
        "assets.depreciation.already_run",
        "assets.depreciation.before_last_run",
        "assets.depreciation.locked",
        "assets.depreciation.in_progress",
        "assets.depreciation.not_latest",
        "assets.depreciation.not_posted",
    }
)


class DepreciationRefused(ValidationError):
    """A run can't be previewed, posted or rolled back (code ``assets.depreciation.…``)."""


def refuse(message: str, code: str, **params: Any) -> DepreciationRefused:
    return DepreciationRefused(message % params if params else message, code=code)


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def last_month_end(today: dt.date) -> dt.date:
    """The wizard's default period end: the end of the month before ``today``'s."""
    return today.replace(day=1) - dt.timedelta(days=1)


def human_date(day: dt.date) -> str:
    """``30 Jun 2026`` — the date as the run's messages write it."""
    from django.utils import translation

    from numo9.documents.formatting import format_date

    return format_date(day, translation.get_language())


def latest_posted(organisation: Any) -> DepreciationRun | None:
    """The organisation's posted run with the latest period end (None before the first run)."""
    with org_context(organisation):
        found: DepreciationRun | None = (
            DepreciationRun.objects.filter(status=RunStatus.POSTED)
            .select_related("journal")
            .order_by("-period_end")
            .first()
        )
        return found


def journal_label(entry: Any) -> str:
    if entry is None:
        return ""
    from numo9.ledger.sequence import format_journal_number

    return format_journal_number(entry.organisation, entry.number) or str(entry.public_id)


#: Short names of the lock modules in the run's messages ("GL locked to 30 Jun 2026").
LOCK_NAMES = {"gl": "GL"}


def lock_refusal(organisation: Any, day: dt.date, user: Any = None) -> DepreciationRefused | None:
    """The refusal naming the lock date that stops a run (or rollback) dated ``day``, if any
    (module docstring, I-02-T07)."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    violation = check_lock(organisation, LockModule.GL, day, person_of(user))
    if violation is None:
        return None
    return refuse(
        _(
            "%(module)s locked to %(lock)s: depreciation dated %(date)s can't be posted or rolled "
            "back. Choose a later period end, or ask someone who manages lock dates."
        ),
        "assets.depreciation.locked",
        module=LOCK_NAMES.get(violation.module, str(LockModule(violation.module).label)),
        lock=human_date(violation.date),
        date=human_date(day),
    )


def posting_refusal(error: Any, day: dt.date) -> DepreciationRefused:
    """A lock or closed-period refusal of the posting service, as the run's refusal."""
    detail = getattr(error, "detail", None)
    reason = str(detail.get("detail", "")) if isinstance(detail, dict) else str(error)
    return refuse(
        _("Depreciation dated %(date)s can't be posted: %(reason)s"),
        "assets.depreciation.locked",
        date=human_date(day),
        reason=reason,
    )


def check_period(
    organisation: Any, period_end: dt.date, today: dt.date | None = None, user: Any = None
) -> None:
    """Refuse a period end the organisation can't run (module docstring)."""
    if period_end != month_end(period_end):
        raise refuse(
            _("Run depreciation to a month end, e.g. %(example)s."),
            "assets.depreciation.period_end",
            example=human_date(month_end(period_end)),
        )
    if today is None:
        from django.utils import timezone

        from numo9.orgsettings.locks import local_date

        today = local_date(organisation, timezone.now())
    if period_end > month_end(today):
        raise refuse(
            _("%(date)s is in the future: run depreciation to %(latest)s at the latest."),
            "assets.depreciation.future",
            date=human_date(period_end),
            latest=human_date(month_end(today)),
        )
    locked = lock_refusal(organisation, period_end, user)
    if locked is not None:
        raise locked
    last = latest_posted(organisation)
    if last is None:
        return
    if last.period_end == period_end:
        raise refuse(
            _(
                "Depreciation to %(date)s is already posted (journal %(journal)s). Choose a later "
                "month end, or roll back that run first."
            ),
            "assets.depreciation.already_run",
            date=human_date(period_end),
            journal=journal_label(last.journal),
        )
    if period_end < last.period_end:
        raise refuse(
            _(
                "Depreciation is already posted to %(last)s: run it to a later month end. To "
                "change an earlier period, roll back the later runs first."
            ),
            "assets.depreciation.before_last_run",
            last=human_date(last.period_end),
        )


@dataclass(frozen=True)
class PreviewLine:
    """One asset's charge in the run."""

    asset_id: int
    asset_public_id: str
    number: str
    name: str
    asset_type_id: int
    method: str
    cost: Decimal
    period_start: dt.date
    period_end: dt.date
    months: int
    opening_accumulated: Decimal
    amount: Decimal
    closing_accumulated: Decimal
    closing_nbv: Decimal
    year_opening_accumulated: Decimal | None
    catch_up: bool


@dataclass(frozen=True)
class TypeTotal:
    """The run's total for one asset type, with the journal's accounts."""

    asset_type_id: int
    asset_type_public_id: str
    name: str
    expense_account: Any
    accum_account: Any
    assets: int
    amount: Decimal
    opening_accumulated: Decimal
    closing_accumulated: Decimal
    closing_nbv: Decimal


@dataclass(frozen=True)
class RunPreview:
    period_end: dt.date
    lines: tuple[PreviewLine, ...]
    by_type: tuple[TypeTotal, ...]
    skipped: tuple[tuple[str, tuple[str, ...]], ...] = ()
    last_run: DepreciationRun | None = None
    asset_types: dict[int, Any] = field(default_factory=dict)

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)

    @property
    def period_start(self) -> dt.date | None:
        return min((line.period_start for line in self.lines), default=None)

    @property
    def catch_up_count(self) -> int:
        return sum(1 for line in self.lines if line.catch_up)


class FiscalYears:
    """The organisation's fiscal years, worked out once per run."""

    def __init__(self, organisation: Any) -> None:
        self.organisation = organisation
        self._years: list[Period] = []

    def covering(self, first: dt.date, last: dt.date) -> list[Period]:
        from numo9.ledger.period_close import fiscal_year_of

        if not self._years or first < self._years[0].start:
            start, end = fiscal_year_of(self.organisation, first)
            self._years = [Period(start, end)] + [y for y in self._years if y.start > end]
        while self._years[-1].end < last:
            start, end = fiscal_year_of(self.organisation, self._years[-1].end + dt.timedelta(1))
            self._years.append(Period(start, end))
        return [y for y in self._years if y.end >= first and y.start <= last]


def month_periods(first: dt.date, last: dt.date) -> list[Period]:
    """Monthly periods from ``first`` (any day: the first period starts there) to ``last`` (a
    month end)."""
    periods: list[Period] = []
    start = first
    while start <= last:
        end = month_end(start)
        periods.append(Period(start, end))
        start = end + dt.timedelta(days=1)
    return periods


@dataclass(frozen=True)
class Position:
    """Where an asset's amortization stands before the run."""

    start: dt.date
    accumulated: Decimal
    year_opening: Decimal | None = None
    last_end: dt.date | None = None


def positions(organisation: Any, assets: Iterable[FixedAsset]) -> dict[int, Position]:
    """Each asset's starting point (module docstring): after its last posted line, else from the
    register start or its first month."""
    from .book import first_month
    from .start import bought_before_start, register_start

    start = register_start(organisation)
    last: dict[int, dict[str, Any]] = {}
    with org_context(organisation):
        rows = (
            DepreciationLine.objects.filter(run__status=RunStatus.POSTED, deleted_at__isnull=True)
            .order_by("asset_id", "-period_end")
            .distinct("asset_id")
            .values("asset_id", "period_end", "closing_accumulated", "year_opening_accumulated")
        )
        for values in rows:
            last[values["asset_id"]] = values
    found: dict[int, Position] = {}
    for asset in assets:
        row = last.get(asset.pk)
        if row is not None:
            found[asset.pk] = Position(
                start=row["period_end"] + dt.timedelta(days=1),
                accumulated=Decimal(row["closing_accumulated"]),
                year_opening=row["year_opening_accumulated"],
                last_end=row["period_end"],
            )
        elif bought_before_start(asset, start):
            found[asset.pk] = Position(start.date, Decimal(asset.opening_accum_dep or 0))
        else:
            assert asset.in_service_date is not None  # noqa: S101 — registered
            first = first_month(
                asset.in_service_date,
                "half_month" if asset.convention == "half_month" else "full_month",
            )
            found[asset.pk] = Position(max(first, start.date), ZERO)
    # I-05: the rest of a partially disposed asset continues after its disposal.
    from .disposals import carried, resumed_position

    for asset_id, state in carried(organisation, list(assets)).items():
        row = last.get(asset_id)
        resumed = resumed_position(state, row["period_end"] if row is not None else None)
        if resumed is not None:
            found[asset_id] = resumed
    return found


def registered_assets(organisation: Any) -> list[FixedAsset]:
    with org_context(organisation):
        return list(
            FixedAsset.objects.filter(status=AssetStatus.REGISTERED, deleted_at__isnull=True)
            .select_related(
                "asset_type", "asset_type__dep_expense_account", "asset_type__accum_dep_account"
            )
            .order_by("asset_type__name", "number", "pk")
        )


def asset_line(
    asset: FixedAsset,
    settings: BookSettings,
    position: Position,
    period_end: dt.date,
    years: FiscalYears,
) -> PreviewLine | None:
    """The asset's charge from its position to ``period_end`` (None when nothing is charged)."""
    if position.start > period_end:
        return None
    months = month_periods(position.start, period_end)
    covering = years.covering(position.start, period_end)
    year_opening = None
    if (
        position.year_opening is not None
        and position.last_end is not None
        and year_of(covering, months[0]).start <= position.last_end
    ):
        year_opening = Decimal(position.year_opening)
    rows = book_schedule(
        settings,
        months,
        position.accumulated,
        years=covering,
        year_opening_accumulated=year_opening,
    )
    charged = [row for row in rows if row.charge > 0]
    if not charged:
        return None
    amount = sum((row.charge for row in rows), ZERO)
    first_charged = charged[0].period.start
    closing = position.accumulated + amount
    return PreviewLine(
        asset_id=asset.pk,
        asset_public_id=str(asset.public_id),
        number=asset.number,
        name=asset.name,
        asset_type_id=asset.asset_type_id,
        method=settings.method,
        cost=Decimal(settings.cost),
        period_start=first_charged,
        period_end=period_end,
        months=sum(row.months for row in rows),
        opening_accumulated=position.accumulated,
        amount=amount,
        closing_accumulated=closing,
        closing_nbv=Decimal(settings.cost) - closing,
        year_opening_accumulated=rows[-1].year_opening_accumulated,
        catch_up=first_charged < period_end.replace(day=1),
    )


def by_type(lines: Iterable[PreviewLine], types: dict[int, Any]) -> tuple[TypeTotal, ...]:
    grouped: dict[int, list[PreviewLine]] = defaultdict(list)
    for line in lines:
        grouped[line.asset_type_id].append(line)
    totals = []
    for type_id, rows in grouped.items():
        asset_type = types[type_id]
        totals.append(
            TypeTotal(
                asset_type_id=type_id,
                asset_type_public_id=str(asset_type.public_id),
                name=asset_type.name,
                expense_account=asset_type.dep_expense_account,
                accum_account=asset_type.accum_dep_account,
                assets=len(rows),
                amount=sum((r.amount for r in rows), ZERO),
                opening_accumulated=sum((r.opening_accumulated for r in rows), ZERO),
                closing_accumulated=sum((r.closing_accumulated for r in rows), ZERO),
                closing_nbv=sum((r.closing_nbv for r in rows), ZERO),
            )
        )
    return tuple(sorted(totals, key=lambda t: t.name.lower()))


def preview(
    organisation: Any,
    period_end: dt.date,
    *,
    today: dt.date | None = None,
    check: bool = True,
    user: Any = None,
) -> RunPreview:
    """Every registered asset's charge to ``period_end`` (module docstring); nothing is written."""
    if check:
        check_period(organisation, period_end, today, user)
    from .disposals import carried, carried_settings

    assets = registered_assets(organisation)
    start_at = positions(organisation, assets)
    rests = carried(organisation, assets)  # I-05: partially disposed assets amortize the rest
    years = FiscalYears(organisation)
    lines: list[PreviewLine] = []
    skipped: list[tuple[str, tuple[str, ...]]] = []
    types: dict[int, Any] = {}
    with org_context(organisation):
        for asset in assets:
            try:
                settings = carried_settings(BookSettings.of(asset), rests.get(asset.pk))
            except IncompleteSettings as missing:
                skipped.append((asset.number, missing.fields))
                continue
            line = asset_line(asset, settings, start_at[asset.pk], period_end, years)
            if line is not None:
                lines.append(line)
                types[asset.asset_type_id] = asset.asset_type
    return RunPreview(
        period_end=period_end,
        lines=tuple(lines),
        by_type=by_type(lines, types),
        skipped=tuple(skipped),
        last_run=latest_posted(organisation),
        asset_types=types,
    )


# ---- post (I-02-T06) -----------------------------------------------------------------------------

#: ``pg_advisory_xact_lock(namespace, organisation)``: one run of an organisation at a time.
LOCK_NAMESPACE = 7302  # "I-02"
SOURCE_TYPE = "assets.depreciation_run"
#: The process the ledger lets post journals of type ``depreciation`` (C-03 ``SYSTEM_CALLERS``).
CALLER = "depreciation"


@dataclass(frozen=True)
class PostResult:
    """What ``post_run`` did: the posted run and whether this call posted it."""

    run: DepreciationRun
    created: bool

    @property
    def journal(self) -> Any:
        return self.run.journal


def serialise_runs(organisation: Any) -> None:
    """Hold the organisation's run lock until the transaction ends (module docstring)."""
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, organisation.pk])


def person_of(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def journal_spec(run: DepreciationRun, result: RunPreview) -> Any:
    """The run's journal (module docstring): per asset type Dr expense / Cr accumulated."""
    from numo9.ledger.models import Book, JournalCategory, JournalType
    from numo9.ledger.validation import JournalSpec, LineSpec

    lines: list[Any] = []
    for total in result.by_type:
        if total.amount <= 0:
            continue
        description = _("Amortization — %(type)s (%(count)s assets)") % {
            "type": total.name,
            "count": total.assets,
        }
        lines.append(
            LineSpec(
                account=total.expense_account,
                debit=total.amount,
                book=Book.ACCOUNTING,
                description=description,
            )
        )
        lines.append(
            LineSpec(
                account=total.accum_account,
                credit=total.amount,
                book=Book.ACCOUNTING,
                description=description,
            )
        )
    return JournalSpec(
        date=result.period_end,
        type=JournalType.ADJUSTMENT,
        journal_type=JournalCategory.DEPRECIATION,
        narration=_("Depreciation to %(date)s") % {"date": human_date(result.period_end)},
        source_type=SOURCE_TYPE,
        source_id=str(run.public_id),
        lines=tuple(lines),
    )


def run_key(organisation: Any, period_end: dt.date) -> str:
    """The idempotency key of the organisation's run to ``period_end``."""
    return f"depreciation:{organisation.public_id}:{period_end.isoformat()}"


def post_run(
    organisation: Any,
    period_end: dt.date,
    *,
    user: Any = None,
    source: str = RunSource.MANUAL,
    today: dt.date | None = None,
    if_posted: str = "refuse",
) -> PostResult:
    """Post the run to ``period_end`` once (module docstring). ``if_posted="return"`` returns the
    run already posted for the period instead of refusing (the scheduler)."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.orgsettings.locks import LockedPeriod

    person = person_of(user)
    with org_context(organisation), transaction.atomic(), acting_as(person):
        serialise_runs(organisation)
        if if_posted == "return":
            existing = (
                DepreciationRun.objects.filter(status=RunStatus.POSTED, period_end=period_end)
                .select_related("journal")
                .first()
            )
            if existing is not None:
                return PostResult(existing, False)
        check_period(organisation, period_end, today, person)
        result = preview(organisation, period_end, check=False)
        if result.total <= 0:
            raise refuse(
                _("There is nothing to depreciate to %(date)s: no registered asset has a charge."),
                "assets.depreciation.nothing_to_post",
                date=human_date(period_end),
            )
        run = DepreciationRun(
            organisation=organisation,
            period_end=period_end,
            period_start=result.period_start,
            status=RunStatus.PREVIEW,
            source=source,
            idempotency_key=run_key(organisation, period_end),
            created_by=person,
        )
        run.save()
        DepreciationLine.objects.bulk_create(
            [
                DepreciationLine(
                    organisation=organisation,
                    run=run,
                    asset_id=line.asset_id,
                    asset_type_id=line.asset_type_id,
                    method=line.method,
                    period_start=line.period_start,
                    period_end=line.period_end,
                    months=line.months,
                    opening_accumulated=line.opening_accumulated,
                    amount=line.amount,
                    closing_accumulated=line.closing_accumulated,
                    closing_nbv=line.closing_nbv,
                    year_opening_accumulated=line.year_opening_accumulated,
                )
                for line in result.lines
            ],
            batch_size=1000,
        )
        try:
            entry = post_journal(
                journal_spec(run, result),
                organisation=organisation,
                user=person,
                caller=CALLER,
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, period_end) from error
        run.status = RunStatus.POSTED
        run.journal = entry
        run.total = result.total
        run.asset_count = len(result.lines)
        run.posted_at = timezone.now()
        run.posted_by = person
        run.save()
        audit.record(
            "assets.depreciation_run.posted",
            obj=run,
            meta={
                "period_end": period_end.isoformat(),
                "journal": journal_label(entry),
                "total": f"{result.total:.2f}",
                "assets": len(result.lines),
                "catch_up_assets": result.catch_up_count,
                "source": source,
            },
            actor=person,
        )
        return PostResult(run, True)


# ---- rollback (I-02-T08) -------------------------------------------------------------------------

#: The shortest reason accepted for a rollback.
MIN_REASON = 10


def rollback_run(run: DepreciationRun, *, reason: str, user: Any = None) -> DepreciationRun:
    """Roll back ``run`` (module docstring)."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import reverse
    from numo9.orgsettings.locks import LockedPeriod

    person = person_of(user)
    organisation = run.organisation
    reason = " ".join((reason or "").split())
    if len(reason) < MIN_REASON:
        raise refuse(
            _("Say why the run is rolled back (%(min)s characters at least)."),
            "assets.depreciation.reason_required",
            min=MIN_REASON,
        )
    with org_context(organisation), transaction.atomic(), acting_as(person):
        serialise_runs(organisation)
        locked: DepreciationRun = DepreciationRun.objects.select_related("journal").get(pk=run.pk)
        if locked.status != RunStatus.POSTED:
            raise refuse(
                _("The run to %(date)s is %(status)s: only a posted run can be rolled back."),
                "assets.depreciation.not_posted",
                date=human_date(locked.period_end),
                status=str(locked.get_status_display()).lower(),
            )
        latest = latest_posted(organisation)
        if latest is not None and latest.pk != locked.pk:
            raise refuse(
                _("Only the latest run can be rolled back: roll back the run to %(latest)s first."),
                "assets.depreciation.not_latest",
                latest=human_date(latest.period_end),
            )
        refused = lock_refusal(organisation, locked.period_end, person)
        if refused is not None:
            raise refused
        assert locked.journal is not None  # noqa: S101 — a posted run has its journal (database)
        try:
            reversal = reverse(
                locked.journal,
                date=locked.period_end,
                narration=_("Rollback of depreciation to %(date)s — %(reason)s")
                % {"date": human_date(locked.period_end), "reason": reason},
                user=person,
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, locked.period_end) from error
        locked.status = RunStatus.ROLLED_BACK
        locked.reversal_journal = reversal
        locked.rolled_back_at = timezone.now()
        locked.rolled_back_by = person
        locked.rollback_reason = reason[:500]
        locked.save()
        audit.record(
            "assets.depreciation_run.rolled_back",
            obj=locked,
            meta={
                "period_end": locked.period_end.isoformat(),
                "journal": journal_label(locked.journal),
                "reversal": journal_label(reversal),
                "total": f"{locked.total:.2f}",
                "reason": reason[:500],
            },
            actor=person,
        )
        return locked


__all__ = [
    "CONFLICT_CODES",
    "DepreciationRefused",
    "PostResult",
    "PreviewLine",
    "RunPreview",
    "TypeTotal",
    "check_period",
    "last_month_end",
    "latest_posted",
    "month_end",
    "post_run",
    "preview",
    "rollback_run",
    "run_key",
]
