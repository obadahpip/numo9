"""Time & expense to invoice (J-03): billable items, the pull into an invoice, release and re-link.

**Billable items** (``billable_items``) — what can still be invoiced to a customer:

- **time**: approved, billable time entries (J-02) of the customer's projects, valued at their
  rate (hours × rate; a missing rate is 0.00) in the organisation's base currency;
- **bill expenses**: lines of posted bills (awaiting payment, partially paid, paid — not void)
  flagged billable to the customer (J-03-T03), at the line's net (before tax) in the bill's
  currency;
- **claim expenses**: lines of approved or reimbursed expense claims flagged billable to the
  customer, at the expense the claim books (net + tax that can't be claimed back) in the claim's
  currency;

each on no invoice yet (no active ``BillableLink``). An item in another currency than the
invoice's is listed but not addable (``billable.currency_mismatch``).

**Pull** (``pull``, J-03-T04) — selected items into a **draft** invoice: the invoice row and then
the items' rows are locked (J-03-T05: two pulls of the same entry are serialised — the second is
refused ``billable.already_billed``; the partial unique index on active links backs it up), the
items are checked
(this organisation, unbilled, the invoice's customer, the invoice's currency), grouped into lines
(``GROUPINGS``) — time and expenses on separate lines, never two projects on one line:

- ``entry`` — one line per item;
- ``task`` — time per project and task, expenses one line per project;
- ``day`` — per project and date;
- ``summary`` — one line per project for its time and one for its expenses.

A group at one hourly rate is a line of *hours × rate*; a group mixing rates (and every expense
group) is one line of 1 × the sum of its items. ``markup_pct`` applies to expenses only (cost ×
(1 + mark-up), rounded to the cent per item). Each line takes the revenue ``account`` asked for
(else the first revenue account), its default sales tax code, the project, and a new
``billable_key``; each item gets an active link to its line and a billed time entry becomes
**Billed**. ``dry_run`` returns the planned lines without writing — the picker's running total
is ``plan_total`` of the same lines, so it equals what is added.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date
from numo9.tenancy.context import org_context

from .models import (
    BillableKind,
    BillableLink,
    BillableLinkStatus,
    TimeEntry,
    TimeEntryStatus,
)

CENT = Decimal("0.01")
QTY = Decimal("0.0001")
HUNDRED = Decimal("100")
ZERO = Decimal("0")

ENTRY, TASK, DAY, SUMMARY = "entry", "task", "day", "summary"
GROUPINGS = (ENTRY, TASK, DAY, SUMMARY)
#: Bills whose lines can be billed on: posted and not void.
BILLABLE_BILL_STATUSES = ("awaiting_payment", "partially_paid", "paid")
#: Expense claims whose lines can be billed on: approved (reimbursed or not).
BILLABLE_CLAIM_STATUSES = ("approved", "paid")


class BillingRefused(ValidationError):
    """A pull (or a release) the rules refuse: ``code`` names the rule; ``params`` may list the
    items concerned (``items``: their keys)."""

    status_code = 400

    def __init__(self, message: Any, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, params=params)


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


# ---- billable items -----------------------------------------------------------------------------


@dataclass
class Item:
    """A billable entry as the picker lists it and the pull groups it."""

    kind: str
    entry: Any
    key: str  # "time:<public id>", "bill_line:<public id>", "claim_line:<public id>"
    project: Any
    task: Any
    date: dt.date
    who: str  # the person (time) or the supplier / claimant (expenses)
    description: str
    quantity: Decimal  # hours for time, 1 for an expense
    rate: Decimal | None  # hourly rate (time)
    cost: Decimal  # hours × rate, or the expense at cost
    currency: str
    customer_id: int | None
    minutes: int = 0
    source: str = ""  # the bill or claim number of an expense
    problems: list[tuple[str, str]] = field(default_factory=list)

    @property
    def is_time(self) -> bool:
        return self.kind == BillableKind.TIME

    @property
    def addable(self) -> bool:
        return not self.problems

    def amount(self, markup_pct: Decimal = ZERO) -> Decimal:
        """What the item adds to the invoice: time at its rate, an expense with the mark-up."""
        if self.is_time or not markup_pct:
            return self.cost
        return money(self.cost * (HUNDRED + markup_pct) / HUNDRED)


def item_key(kind: str, entry: Any) -> str:
    return f"{kind}:{entry.public_id}"


def _person(user: Any) -> str:
    return str(getattr(user, "name", "") or getattr(user, "email", "") or "")


def time_item(entry: TimeEntry, base: str) -> Item:
    minutes = int(entry.minutes or 0)
    hours = Decimal(minutes) / Decimal(60)
    rate = Decimal(entry.rate) if entry.rate is not None else None
    project = entry.project
    return Item(
        kind=BillableKind.TIME,
        entry=entry,
        key=item_key(BillableKind.TIME, entry),
        project=project,
        task=entry.task if entry.task_id else None,
        date=entry.date,
        who=_person(entry.user),
        description=entry.notes,
        quantity=hours.quantize(QTY, rounding=ROUND_HALF_UP),
        rate=rate,
        cost=money(hours * (rate or ZERO)),
        currency=base,
        customer_id=project.contact_id,
        minutes=minutes,
    )


def bill_item(line: Any) -> Item:
    bill = line.document
    return Item(
        kind=BillableKind.BILL_LINE,
        entry=line,
        key=item_key(BillableKind.BILL_LINE, line),
        project=line.project,
        task=None,
        date=bill.date,
        who=bill.contact.display_name,
        description=line.description,
        quantity=Decimal("1"),
        rate=None,
        cost=money(line.net),
        currency=bill.currency,
        customer_id=line.billable_customer_id,
        source=bill.number or "",
    )


def claim_item(line: Any) -> Item:
    from numo9.purchases.expense_tax import receipt_split

    claim = line.claim
    return Item(
        kind=BillableKind.CLAIM_LINE,
        entry=line,
        key=item_key(BillableKind.CLAIM_LINE, line),
        project=line.project,
        task=None,
        date=line.date,
        who=line.merchant or _person(claim.claimant),
        description=line.description,
        quantity=Decimal("1"),
        rate=None,
        cost=money(receipt_split(line).expense),
        currency=claim.currency,
        customer_id=line.billable_customer_id,
        source=claim.number or "",
    )


def _active_links() -> Any:
    return BillableLink.objects.filter(status=BillableLinkStatus.ACTIVE)


def unbilled_time(
    *, customer: Any = None, project: Any = None, until: dt.date | None = None
) -> Any:
    """Approved billable time on no invoice (query, in the current organisation)."""
    query = (
        TimeEntry.objects.filter(
            status=TimeEntryStatus.APPROVED,
            billable=True,
            deleted_at__isnull=True,
            minutes__isnull=False,
        )
        .exclude(pk__in=_active_links().filter(time_entry__isnull=False).values("time_entry"))
        .select_related("project", "task", "user")
    )
    if customer is not None:
        query = query.filter(project__contact=customer)
    if project is not None:
        query = query.filter(project=project)
    if until is not None:
        query = query.filter(date__lte=until)
    return query.order_by("project__code", "task__position", "task_id", "date", "pk")


def unbilled_bill_lines(
    *, customer: Any = None, project: Any = None, until: dt.date | None = None
) -> Any:
    from numo9.purchases.models import BillLine

    query = (
        BillLine.objects.filter(
            billable=True,
            document__status__in=BILLABLE_BILL_STATUSES,
            document__deleted_at__isnull=True,
        )
        .exclude(pk__in=_active_links().filter(bill_line__isnull=False).values("bill_line"))
        .select_related("document", "document__contact", "project")
    )
    if customer is not None:
        query = query.filter(billable_customer=customer)
    if project is not None:
        query = query.filter(project=project)
    if until is not None:
        query = query.filter(document__date__lte=until)
    return query.order_by("project__code", "document__date", "pk")


def unbilled_claim_lines(
    *, customer: Any = None, project: Any = None, until: dt.date | None = None
) -> Any:
    from numo9.purchases.models import ExpenseClaimLine

    query = (
        ExpenseClaimLine.objects.filter(
            billable=True,
            claim__status__in=BILLABLE_CLAIM_STATUSES,
            claim__deleted_at__isnull=True,
        )
        .exclude(pk__in=_active_links().filter(claim_line__isnull=False).values("claim_line"))
        .select_related("claim", "claim__claimant", "project", "tax_code", "account")
    )
    if customer is not None:
        query = query.filter(billable_customer=customer)
    if project is not None:
        query = query.filter(project=project)
    if until is not None:
        query = query.filter(date__lte=until)
    return query.order_by("project__code", "date", "pk")


def _order(item: Item) -> tuple[Any, ...]:
    """The picker's order: project, its time (task by position) before its expenses, date."""
    task = item.task
    return (
        item.project.code.lower() if item.project is not None else "",
        0 if item.is_time else 1,
        task.position if task is not None else 1 << 30,
        task.pk if task is not None else 1 << 62,
        item.date,
        item.kind,
        item.entry.pk,
    )


def _check(items: list[Item], invoice: Any) -> list[Item]:
    """Mark what can't go on ``invoice``: another currency (named with the way out)."""
    for item in items:
        if item.currency != invoice.currency:
            item.problems.append(
                (
                    "billable.currency_mismatch",
                    _(
                        "In %(currency)s: it can't go on a %(invoice)s invoice — invoice it in "
                        "%(currency)s."
                    )
                    % {"currency": item.currency, "invoice": invoice.currency},
                )
            )
    return items


def billable_items(
    invoice: Any,
    *,
    project: Any = None,
    until: dt.date | None = None,
    kinds: Iterable[str] = ("time", "expenses"),
) -> list[Item]:
    """The invoice customer's unbilled billable items (module docstring), each with what keeps
    it off this invoice (``problems``)."""
    from numo9.currencies.rates import base_currency

    wanted = set(kinds)
    customer = invoice.contact
    with org_context(invoice.organisation):
        items: list[Item] = []
        if "time" in wanted:
            base = base_currency(invoice.organisation)
            items += [
                time_item(e, base)
                for e in unbilled_time(customer=customer, project=project, until=until)
            ]
        if "expenses" in wanted:
            items += [
                bill_item(line)
                for line in unbilled_bill_lines(customer=customer, project=project, until=until)
            ]
            items += [
                claim_item(line)
                for line in unbilled_claim_lines(customer=customer, project=project, until=until)
            ]
        return _check(sorted(items, key=_order), invoice)


# ---- grouping into lines (J-03-T04) -------------------------------------------------------------


@dataclass
class PlannedLine:
    """An invoice line the pull adds, with the items it carries."""

    project: Any
    description: str
    quantity: Decimal
    unit_price: Decimal
    items: list[Item]
    amounts: list[Decimal]  # per item, what it adds (mark-up applied)
    kind: str  # "time" or "expenses"

    @property
    def amount(self) -> Decimal:
        """The line before tax, as the invoice calculator rounds it."""
        return money(self.quantity * self.unit_price)


def plan_total(lines: Sequence[PlannedLine]) -> Decimal:
    return sum((line.amount for line in lines), ZERO)


def _hours(minutes: int) -> str:
    return f"{minutes // 60}:{minutes % 60:02d}"


def _task_name(item: Item) -> str:
    return item.task.name if item.task is not None else _("General")


def _range(items: list[Item]) -> str:
    first = min(i.date for i in items)
    last = max(i.date for i in items)
    if first == last:
        return format_date(first)
    return _("%(from)s to %(to)s") % {"from": format_date(first), "to": format_date(last)}


def _describe(kind: str, grouping: str, items: list[Item], markup_pct: Decimal) -> str:
    code = items[0].project.code
    if kind == "time":
        minutes = sum(i.minutes for i in items)
        if grouping == ENTRY:
            item = items[0]
            text = _("%(project)s · %(task)s — %(person)s, %(date)s") % {
                "project": code,
                "task": _task_name(item),
                "person": item.who,
                "date": format_date(item.date),
            }
            return f"{text}: {item.description}" if item.description else text
        if grouping == TASK:
            return _("%(project)s · %(task)s — %(hours)s h") % {
                "project": code,
                "task": _task_name(items[0]),
                "hours": _hours(minutes),
            }
        if grouping == DAY:
            return _("%(project)s — time on %(date)s (%(hours)s h)") % {
                "project": code,
                "date": format_date(items[0].date),
                "hours": _hours(minutes),
            }
        return _("%(project)s — time, %(range)s (%(hours)s h)") % {
            "project": code,
            "range": _range(items),
            "hours": _hours(minutes),
        }
    markup = (
        _(" (+%(markup)s %%)") % {"markup": f"{markup_pct.normalize():f}"} if markup_pct else ""
    )
    if grouping == ENTRY:
        item = items[0]
        what = " — ".join(p for p in (item.who, item.description) if p) or item.source
        return _("%(project)s — %(what)s") % {"project": code, "what": what} + markup
    if grouping == DAY:
        return (
            _("%(project)s — expenses on %(date)s")
            % {"project": code, "date": format_date(items[0].date)}
            + markup
        )
    return _("%(project)s — expenses") % {"project": code} + markup


def _group_key(item: Item, grouping: str) -> tuple[Any, ...]:
    kind = "time" if item.is_time else "expenses"
    base: tuple[Any, ...] = (kind, item.project.pk)
    if grouping == ENTRY:
        return (*base, item.key)
    if grouping == TASK:
        return (*base, item.task.pk if item.is_time and item.task is not None else None)
    if grouping == DAY:
        return (*base, item.date)
    return base


def plan_lines(
    items: Sequence[Item], grouping: str = ENTRY, markup_pct: Decimal = ZERO
) -> list[PlannedLine]:
    """Group ``items`` into the lines the pull adds (module docstring), in the order the items
    come (the picker's: project, task, date)."""
    if grouping not in GROUPINGS:
        raise BillingRefused(
            _("Choose how to group the lines: per entry, per task, per day or one summary line."),
            code="billable.grouping",
        )
    markup = Decimal(markup_pct or 0)
    if markup < 0:
        raise BillingRefused(_("Enter a mark-up of zero or more."), code="billable.markup")
    groups: dict[tuple[Any, ...], list[Item]] = {}
    for item in items:
        groups.setdefault(_group_key(item, grouping), []).append(item)
    lines: list[PlannedLine] = []
    for key, members in groups.items():
        kind = key[0]
        amounts = [m.amount(markup) for m in members]
        rates = {m.rate for m in members}
        if kind == "time" and len(rates) == 1:
            rate = next(iter(rates)) or ZERO
            minutes = sum(m.minutes for m in members)
            quantity = (Decimal(minutes) / Decimal(60)).quantize(QTY, rounding=ROUND_HALF_UP)
            unit_price = Decimal(rate).quantize(QTY, rounding=ROUND_HALF_UP)
        else:
            quantity = Decimal("1")
            unit_price = sum(amounts, ZERO)
        lines.append(
            PlannedLine(
                project=members[0].project,
                description=_describe(kind, grouping, members, markup),
                quantity=quantity,
                unit_price=unit_price,
                items=members,
                amounts=amounts,
                kind=kind,
            )
        )
    return lines


# ---- the pull (J-03-T04) ------------------------------------------------------------------------


@dataclass
class Selection:
    """What the person picked: item keys (``"time:<id>"``…)."""

    keys: list[str]

    def ids(self) -> dict[str, list[str]]:
        found: dict[str, list[str]] = {kind: [] for kind in BillableKind.values}
        for key in self.keys:
            kind, _sep, public_id = str(key).partition(":")
            if kind not in found or not public_id:
                raise BillingRefused(
                    _("%(key)s isn't a billable item.") % {"key": str(key)[:80]},
                    code="billable.unknown_item",
                    params={"items": [str(key)[:80]]},
                )
            found[kind].append(public_id)
        return found


def _valid_uuid(values: list[str]) -> list[str]:
    good: list[str] = []
    for value in values:
        try:
            good.append(str(uuid.UUID(value)))
        except ValueError:
            continue
    return good


def _load(invoice: Any, selection: Selection) -> list[Item]:
    """The selected items, read now **under a row lock** (J-03-T05): ``SELECT … FOR UPDATE`` on
    each entry row, in primary-key order per table (time, bill lines, claim lines — always the
    same order, so two pulls never deadlock). A concurrent pull of the same entry waits here until
    the first commits, then reads the entry as billed and is refused (``billable.already_billed``).
    Missing items are refused."""
    from numo9.currencies.rates import base_currency
    from numo9.purchases.models import BillLine, ExpenseClaimLine

    ids = selection.ids()
    items: list[Item] = []
    times = (
        TimeEntry.objects.select_for_update(of=("self",))
        .filter(public_id__in=_valid_uuid(ids[BillableKind.TIME]), deleted_at__isnull=True)
        .select_related("project", "task", "user")
        .order_by("pk")
    )
    base = base_currency(invoice.organisation)
    items += [time_item(entry, base) for entry in times]
    bills = (
        BillLine.objects.select_for_update(of=("self",))
        .filter(public_id__in=_valid_uuid(ids[BillableKind.BILL_LINE]))
        .select_related("document", "document__contact", "project")
        .order_by("pk")
    )
    items += [bill_item(line) for line in bills]
    claims = (
        ExpenseClaimLine.objects.select_for_update(of=("self",))
        .filter(public_id__in=_valid_uuid(ids[BillableKind.CLAIM_LINE]))
        .select_related("claim", "claim__claimant", "project", "tax_code", "account")
        .order_by("pk")
    )
    items += [claim_item(line) for line in claims]
    found = {item.key for item in items}
    missing = [key for key in selection.keys if key not in found]
    if missing:
        raise BillingRefused(
            _("Some of the items chosen don't exist in this organisation."),
            code="billable.unknown_item",
            params={"items": missing},
        )
    return sorted(items, key=_order)


def _billed_elsewhere(items: list[Item]) -> list[str]:
    """Keys of items that are no longer billable: billed (an active link), or not approved."""
    taken: list[str] = []
    active = _active_links()
    for item in items:
        field_name = {
            BillableKind.TIME: "time_entry",
            BillableKind.BILL_LINE: "bill_line",
            BillableKind.CLAIM_LINE: "claim_line",
        }[BillableKind(item.kind)]
        if active.filter(**{field_name: item.entry}).exists():
            taken.append(item.key)
    return taken


def _refuse_unbillable(items: list[Item], invoice: Any) -> None:
    taken = _billed_elsewhere(items)
    if taken:
        raise BillingRefused(
            _(
                "Already billed: %(count)d of the items chosen are on an invoice now (someone "
                "may have just added them). Reload the list and choose again."
            )
            % {"count": len(taken)},
            code="billable.already_billed",
            params={"items": taken},
        )
    not_billable: list[str] = []
    for item in items:
        if item.is_time:
            entry = item.entry
            ok = entry.status == TimeEntryStatus.APPROVED and entry.billable
        elif item.kind == BillableKind.BILL_LINE:
            ok = item.entry.billable and item.entry.document.status in BILLABLE_BILL_STATUSES
        else:
            ok = item.entry.billable and item.entry.claim.status in BILLABLE_CLAIM_STATUSES
        if not ok:
            not_billable.append(item.key)
    if not_billable:
        raise BillingRefused(
            _(
                "%(count)d of the items chosen can't be billed: only approved billable time and "
                "billable expenses of posted bills or approved claims can."
            )
            % {"count": len(not_billable)},
            code="billable.not_billable",
            params={"items": not_billable},
        )
    other = [item.key for item in items if item.customer_id != invoice.contact_id]
    if other:
        raise BillingRefused(
            _("%(count)d of the items chosen are for another customer than %(customer)s.")
            % {"count": len(other), "customer": invoice.contact.display_name},
            code="billable.contact_mismatch",
            params={"items": other},
        )
    _check(items, invoice)
    currency = [item.key for item in items if not item.addable]
    if currency:
        raise BillingRefused(
            _(
                "%(count)d of the items chosen are in another currency than the invoice "
                "(%(currency)s): invoice them in their own currency."
            )
            % {"count": len(currency), "currency": invoice.currency},
            code="billable.currency_mismatch",
            params={"items": currency},
        )


def _revenue_account(account: Any) -> Any:
    from numo9.ledger.models import Account

    if account is not None:
        return account
    found = (
        Account.objects.filter(type="revenue", subtype="revenue", deleted_at__isnull=True)
        .order_by("code")
        .first()
    ) or Account.objects.filter(type="revenue", deleted_at__isnull=True).order_by("code").first()
    return found


def _lock_invoice(invoice: Any) -> Any:
    from numo9.sales.models import Invoice, InvoiceStatus

    locked = Invoice._base_manager.select_for_update().get(pk=invoice.pk)
    if locked.status != InvoiceStatus.DRAFT or locked.deleted_at is not None:
        raise BillingRefused(
            _(
                "Billable items are added to a draft invoice. To bill more on %(invoice)s, "
                "start a new invoice."
            )
            % {"invoice": str(locked)},
            code="billable.invoice_not_draft",
        )
    return locked


@dataclass
class PullResult:
    lines: list[PlannedLine]
    invoice: Any = None
    links: list[BillableLink] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return plan_total(self.lines)


def pull(
    invoice: Any,
    keys: Sequence[str],
    *,
    grouping: str = ENTRY,
    markup_pct: Decimal = ZERO,
    account: Any = None,
    user: Any = None,
    dry_run: bool = False,
) -> PullResult:
    """Add the selected billable items to the draft ``invoice`` (module docstring). Refusals:
    ``billable.invoice_not_draft``, ``.unknown_item``, ``.already_billed``, ``.not_billable``,
    ``.contact_mismatch``, ``.currency_mismatch``, ``.grouping``, ``.markup``, ``.no_items``."""
    from numo9.sales.models import InvoiceLine
    from numo9.sales.posting import recalculate
    from numo9.tax.defaults import default_code

    if not keys:
        raise BillingRefused(_("Choose at least one item to bill."), code="billable.no_items")
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(invoice.organisation), transaction.atomic():
        locked = _lock_invoice(invoice)
        items = _load(locked, Selection(list(dict.fromkeys(keys))))
        _refuse_unbillable(items, locked)
        lines = plan_lines(items, grouping, Decimal(markup_pct or 0))
        if dry_run:
            return PullResult(lines=lines, invoice=locked)
        revenue = _revenue_account(account)
        tax_code = default_code(revenue, "sales", locked.date) if revenue is not None else None
        position = InvoiceLine._base_manager.filter(document=locked).order_by("-position").first()
        next_position = (position.position + 1) if position is not None else 0
        links: list[BillableLink] = []
        for offset, planned in enumerate(lines):
            key = uuid.uuid4()
            line = InvoiceLine(
                organisation=locked.organisation,
                document=locked,
                position=next_position + offset,
                description=planned.description,
                quantity=planned.quantity,
                unit_price=planned.unit_price,
                account=revenue,
                tax_code=tax_code,
                project=planned.project,
                billable_key=key,
            )
            line.save()
            for item, amount in zip(planned.items, planned.amounts, strict=True):
                link = BillableLink(
                    organisation=locked.organisation,
                    kind=item.kind,
                    invoice=locked,
                    invoice_line=line,
                    line_key=key,
                    quantity=item.quantity if item.quantity > 0 else Decimal("1"),
                    cost=item.cost,
                    markup_pct=ZERO if item.is_time else Decimal(markup_pct or 0),
                    amount=amount,
                    currency=item.currency,
                    created_by=person,
                    **{_entry_field(item.kind): item.entry},
                )
                try:
                    with transaction.atomic():  # a savepoint: the unique index is the last word
                        link.save()
                except IntegrityError:
                    raise BillingRefused(
                        _(
                            "Already billed: one of the items chosen is on an invoice now. Reload "
                            "the list and choose again."
                        ),
                        code="billable.already_billed",
                        params={"items": [item.key]},
                    ) from None
                links.append(link)
                if item.is_time:
                    item.entry.status = TimeEntryStatus.BILLED
                    item.entry.save(update_fields=["status", "updated_at"])
        locked.version += 1
        locked.save(update_fields=["version", "updated_at"])
        recalculate(locked)
        return PullResult(lines=lines, invoice=locked, links=links)


def _entry_field(kind: str) -> str:
    from .models import ENTRY_FIELDS

    return ENTRY_FIELDS[BillableKind(kind)]
