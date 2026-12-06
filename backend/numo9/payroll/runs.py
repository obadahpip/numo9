"""The pay-run state machine (N-02-T05): explicit transitions, each with its guards.

::

    draft ─calculate─▶ calculated ─submit─▶ submitted ─approve─▶ approved ─post─▶ posted
                        ▲  │ ▲                │                   │                │ mark paid
                        │  └─┘ recalculate    │ send back         │ send back      ▼
                        └─────────────────────┴───────────────────┘              paid
                                                  posted / paid ──reversal run──▶ voided

Every other move raises ``PayRunRefused`` (``payroll.run.illegal_transition``). Each transition
runs in one transaction under a row lock on the run (``SELECT … FOR UPDATE``), so two people
acting at once are serialised and the second sees the first's result.

Guards:

- **edits** (items and lines) are allowed in *draft* and *calculated* only
  (``payroll.run.not_editable``); editing a calculated run marks it **stale** — it stays
  calculated, but can't be submitted until it is recalculated (``payroll.run.stale``);
- **calculate** needs at least one line (``payroll.run.empty``); it runs the registered
  calculators (``CALCULATORS``: N-04's statutory engine registers itself there) on every line,
  sums the lines into the run, runs the ``CALCULATED_HOOKS`` (N-04-T19: the constants snapshot),
  clears ``stale`` and stamps who and when;
- **submit** needs a calculated run that isn't stale and no line with a negative net pay
  (``payroll.run.negative_net`` names the employee) — except in a correction run, which may
  recover an overpayment;
- **approve** — never by the run's **preparer** (the person who created or submitted it:
  ``approval.self_approval`` from the A-03 segregation-of-duties helper); the approval limit and
  routing are ``numo9.payroll.approvals`` (N-02-T08);
- **send back** (submitted or approved → calculated) needs a reason;
- **post** is ``numo9.payroll.posting`` (N-02-T10); **mark paid** — posted → paid;
- **voided** only through a reversal run (N-02-T11); **discard** — a draft or calculated run is
  archived (soft delete).
"""

from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import (
    PayItemKind,
    PayRun,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
)

S = PayRunStatus

#: status → the statuses a transition may move it to.
TRANSITIONS: dict[str, frozenset[str]] = {
    S.DRAFT: frozenset({S.CALCULATED}),
    S.CALCULATED: frozenset({S.CALCULATED, S.SUBMITTED}),
    S.SUBMITTED: frozenset({S.APPROVED, S.CALCULATED}),
    S.APPROVED: frozenset({S.POSTED, S.CALCULATED}),
    S.POSTED: frozenset({S.PAID, S.VOIDED}),
    S.PAID: frozenset({S.VOIDED}),
    S.VOIDED: frozenset(),
}
#: Statuses whose lines and items may change.
EDITABLE: frozenset[str] = frozenset({S.DRAFT, S.CALCULATED})
#: Who prepared a run: never its approver (segregation of duties, A-03-T08).
PREPARER_FIELDS: tuple[str, ...] = ("created_by", "submitted_by")
MIN_REASON = 3

#: ``calculator(run, line)`` — fills a line's generated items (statutory deductions, employer
#: contributions…) before the line is summed. N-04 registers the statutory engine here.
Calculator = Callable[[PayRun, PayRunLine], None]
CALCULATORS: list[Calculator] = []
#: ``hook(run, lines)`` — after every line is calculated and the totals summed, inside the same
#: transaction, before the run is saved as calculated (N-04-T19 stores the constants snapshot).
CALCULATED_HOOKS: list[Callable[[PayRun, list[PayRunLine]], None]] = []
#: ``progress(done, total)`` is called after every ``PROGRESS_CHUNK`` lines (the job tray).
PROGRESS_CHUNK = 50


_MEMO = "_run_memo"


def run_memo[T](run: PayRun, key: Any, factory: Callable[[], T]) -> T:
    """``factory()`` once per run object and key: what every line of one calculation shares (the
    constants of a province, the RP account, the organisation's pay item types, an employer
    rate) is looked up once, not once per line (N-04-T19). The memo lives on the run object
    ``calculate`` locks, so a new calculation starts empty."""
    memo: dict[Any, Any] = run.__dict__.setdefault(_MEMO, {})
    if key not in memo:
        memo[key] = factory()
    value: T = memo[key]
    return value


def line_run(line: PayRunLine) -> PayRun | None:
    """The line's run when it is already loaded (lines read through ``run.lines``), else None —
    never a query of its own."""
    found: PayRun | None = line._state.fields_cache.get("run")
    return found


class PayRunRefused(ValidationError):
    """A pay-run action the rules refuse; ``code`` names the rule."""


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def allowed_actions(run: PayRun) -> list[str]:
    """What the run's status allows next (the screens' buttons; the server re-checks)."""
    actions: dict[str, list[str]] = {
        S.DRAFT: ["calculate", "discard"],
        S.CALCULATED: ["calculate", "discard"] + ([] if run.stale else ["submit"]),
        S.SUBMITTED: ["approve", "send_back"],
        S.APPROVED: ["post", "send_back"],
        S.POSTED: ["mark_paid", "reverse"],
        S.PAID: ["reverse"],
        S.VOIDED: [],
    }
    return actions.get(str(run.status), [])


def _label(status: str) -> str:
    return str(PayRunStatus(status).label).lower()


def assert_transition(run: PayRun, target: str) -> None:
    if not can_transition(run.status, target):
        raise PayRunRefused(
            _("%(run)s is %(status)s: it can't become %(target)s."),
            code="payroll.run.illegal_transition",
            params={"run": str(run), "status": _label(run.status), "target": _label(target)},
        )


def person(user: Any) -> Any:
    """The acting user, or None for a system process."""
    return user if getattr(user, "is_authenticated", False) else None


def locked(run: PayRun) -> PayRun:
    """The run re-read under a row lock (call inside a transaction)."""
    return PayRun._base_manager.select_for_update().get(pk=run.pk)


def is_preparer(user: Any, run: PayRun) -> bool:
    from numo9.rbac.duties import is_creator

    return is_creator(user, run, PREPARER_FIELDS)


def assert_not_preparer(user: Any, run: PayRun) -> None:
    from numo9.rbac.duties import assert_not_creator

    assert_not_creator(person(user), run, fields=PREPARER_FIELDS)


def _move(
    run: PayRun,
    target: str,
    *,
    actor: Any = None,
    action: str = "",
    meta: dict[str, Any] | None = None,
    **fields: Any,
) -> PayRun:
    """Set the status (checked) and fields, save, and write the transition's audit event
    (``payroll.payrun.<action>``, the target status by default — N-02-T20)."""
    from .audit import record

    assert_transition(run, target)
    before = run.status
    run.status = target
    for name, value in fields.items():
        setattr(run, name, value)
    run.save()
    record(run, action or str(target), before, actor, **(meta or {}))
    return run


# ---- edits ----------------------------------------------------------------------------------


def assert_editable(run: PayRun) -> None:
    if run.status not in EDITABLE:
        raise PayRunRefused(
            _(
                "%(run)s is %(status)s: its lines can't change. Send it back to be recalculated "
                "first, or correct a posted run with a reversal."
            ),
            code="payroll.run.not_editable",
            params={"run": str(run), "status": _label(run.status)},
        )


def mark_edited(run: PayRun) -> PayRun:
    """Something in the run changed: a calculated run becomes stale (status unchanged)."""
    assert_editable(run)
    if run.status == S.CALCULATED and not run.stale:
        run.stale = True
        run.save(update_fields=["stale", "updated_at"])
    return run


def _refresh_line(line: PayRunLine) -> None:
    line.recompute()
    line.save()


def add_item(
    line: PayRunLine,
    *,
    kind: str,
    code: str,
    amount: Decimal,
    description: str = "",
    quantity: Decimal | None = None,
    rate: Decimal | None = None,
    account: Any = None,
    manual: bool = True,
    item_type: Any = None,
) -> PayRunItem:
    """Add an item to a line (a one-off earning or deduction); the run becomes stale.
    ``item_type`` — its N-03 pay item type (``numo9.payroll.items.add_typed_item`` works out the
    amount from the type's calculation)."""
    with org_context(line.organisation), transaction.atomic():
        run = locked(line.run)
        mark_edited(run)
        item = PayRunItem(
            organisation_id=line.organisation_id,
            line=line,
            kind=PayItemKind(kind),
            code=code,
            amount=amount,
            description=description,
            quantity=quantity,
            rate=rate,
            account=account,
            manual=manual,
            item_type=item_type,
            sort=line.items.count(),
        )
        item.full_clean(exclude=["organisation", "line"])
        item.save()
        _refresh_line(line)
        return item


def change_item(item: PayRunItem, **fields: Any) -> PayRunItem:
    """Change an item's amount, quantity, rate or description; the run becomes stale."""
    allowed = {"amount", "quantity", "rate", "description", "account"}
    unknown = set(fields) - allowed
    if unknown:
        raise TypeError(f"Pay-run items can't change {sorted(unknown)}.")
    with org_context(item.organisation), transaction.atomic():
        run = locked(item.line.run)
        mark_edited(run)
        for name, value in fields.items():
            setattr(item, name, value)
        item.save()
        _refresh_line(item.line)
        return item


def remove_item(item: PayRunItem) -> None:
    with org_context(item.organisation), transaction.atomic():
        run = locked(item.line.run)
        mark_edited(run)
        line = item.line
        item.delete()
        _refresh_line(line)


def remove_line(line: PayRunLine) -> None:
    """Take a worker out of a draft or calculated run (its items go with it)."""
    with org_context(line.organisation), transaction.atomic():
        run = locked(line.run)
        mark_edited(run)
        line.delete()
        run.recompute_totals()
        run.save()


# ---- transitions ----------------------------------------------------------------------------


def calculate(
    run: PayRun, user: Any = None, *, progress: Callable[[int, int], None] | None = None
) -> PayRun:
    """Draft or calculated (re)calculation: calculators, line and run totals, the
    ``CALCULATED_HOOKS``, stale cleared. ``progress(done, total)`` — every ``PROGRESS_CHUNK``
    lines and at the end (``numo9.payroll.statutory.orchestrator`` reports to the job tray)."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        if current.status not in EDITABLE:  # submitted → calculated is "send back", not this
            raise PayRunRefused(
                _("%(run)s is %(status)s: only a draft or calculated run can be calculated."),
                code="payroll.run.illegal_transition",
                params={"run": str(current), "status": _label(current.status)},
            )
        lines = list(current.lines.select_related("worker").order_by("id"))
        if not lines:
            raise PayRunRefused(
                _("%(run)s has no employees yet. Add the people to pay, then calculate."),
                code="payroll.run.empty",
                params={"run": str(current)},
            )
        for done, line in enumerate(lines, start=1):
            for calculator in list(CALCULATORS):
                calculator(current, line)
            _refresh_line(line)
            if progress is not None and (done % PROGRESS_CHUNK == 0 or done == len(lines)):
                progress(done, len(lines))
        current.recompute_totals()
        for hook in list(CALCULATED_HOOKS):
            hook(current, lines)
        return _move(
            current,
            S.CALCULATED,
            actor=user,
            meta={"employees": len(lines), "net": f"{current.net:.2f}"},
            stale=False,
            calculated_at=timezone.now(),
            calculated_by=person(user),
        )


def submit(run: PayRun, user: Any = None) -> PayRun:
    """Calculated → submitted (for approval)."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        assert_transition(current, S.SUBMITTED)
        if current.stale:
            raise PayRunRefused(
                _("%(run)s changed after it was calculated. Recalculate it, then submit."),
                code="payroll.run.stale",
                params={"run": str(current)},
            )
        # A correction run may recover an overpayment (negative net); no other run may.
        negative = (
            None
            if current.run_type == PayRunType.CORRECTION
            else current.lines.filter(net__lt=0).select_related("worker").order_by("id").first()
        )
        if negative is not None:
            raise PayRunRefused(
                _(
                    "%(worker)s's net pay is negative (%(net)s). Reduce the deductions or add "
                    "earnings before submitting."
                ),
                code="payroll.run.negative_net",
                params={"worker": str(negative.worker), "net": f"{negative.net:.2f}"},
            )
        return _move(
            current,
            S.SUBMITTED,
            actor=user,
            submitted_at=timezone.now(),
            submitted_by=person(user),
        )


def approve(run: PayRun, user: Any, *, limit: Decimal | None = None) -> PayRun:
    """Submitted → approved: never by the preparer. ``numo9.payroll.approvals.approve`` checks the
    approval limit first and passes it here."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        assert_transition(current, S.APPROVED)
        assert_not_preparer(user, current)
        return _move(
            current,
            S.APPROVED,
            actor=user,
            meta={"limit": f"{limit:.2f}" if limit is not None else None},
            approved_at=timezone.now(),
            approved_by=person(user),
            approval_limit=limit,
        )


def send_back(run: PayRun, user: Any, reason: str) -> PayRun:
    """Submitted or approved → calculated, with a reason (the preparer fixes and resubmits)."""
    text = " ".join((reason or "").split())
    if len(text) < MIN_REASON:
        raise PayRunRefused(
            _("Say why the pay run is sent back (at least %(min)d characters)."),
            code="payroll.run.reason_required",
            params={"min": MIN_REASON},
        )
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        if current.status not in (S.SUBMITTED, S.APPROVED):
            raise PayRunRefused(
                _("%(run)s is %(status)s: only a submitted or approved run can be sent back."),
                code="payroll.run.illegal_transition",
                params={"run": str(current), "status": _label(current.status)},
            )
        return _move(
            current,
            S.CALCULATED,
            actor=user,
            action="sent_back",
            meta={"reason": text},
            submitted_at=None,
            submitted_by=None,
            approved_at=None,
            approved_by=None,
            approval_limit=None,
        )


def mark_paid(run: PayRun, user: Any = None) -> PayRun:
    """Posted → paid (net pay sent: EFT file sent or cheques issued)."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        assert_transition(current, S.PAID)
        return _move(current, S.PAID, actor=user, paid_at=timezone.now())


def discard(run: PayRun, user: Any = None) -> PayRun:
    """Archive a draft or calculated run (soft delete); it frees its pay period."""
    with org_context(run.organisation), transaction.atomic():
        current = locked(run)
        if current.status not in EDITABLE:
            raise PayRunRefused(
                _("%(run)s is %(status)s: only a draft or calculated run can be discarded."),
                code="payroll.run.not_discardable",
                params={"run": str(current), "status": _label(current.status)},
            )
        current.soft_delete()
        return current
