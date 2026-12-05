"""Loan continuity (FN-05-T03, wireframe FN-05.1, EXTRA X14): every loan rolled forward over a
period, in one book, with the current / long-term split at the report date.

``continuity(organisation, date_from, date_to, book="accounting")`` → ``Continuity`` with one
``LoanRoll`` per loan, borrowed and lent loans apart:

- **opening** — the loan account's balance in the book the day before ``date_from`` (credit −
  debit for a borrowed loan, a liability; debit − credit for a lent one, a receivable);
- **additions** — what increased it in the period (disbursements, draws, an opening entry: credits
  of a borrowed loan's account, debits of a lent one's); **principal repaid** — what decreased it;
- **closing** = opening + additions − principal repaid = the loan account's balance in the book on
  ``date_to`` (the GL tie-out, ``Continuity.gl`` / ``difference``);
- **interest charged** — the loan's own postings (journals with source ``finance.loan`` and the
  loan's id: payments, accruals and their reversals, statement interest) to its interest account
  in the book, expense for a borrowed loan and income for a lent one; **interest paid** — the
  interest of the loan's payment and statement-interest postings whose journal is posted (not
  reversed) and dated in the period (cash: the same in both books);
- **current portion** = the principal due within 12 months after ``date_to``: the closing balance
  less the principal of the **active** schedule version's lines due after the 12 months (so a rate
  change inside the window is already in, and a payment that is overdue at the report date stays
  current), never below 0 nor above the closing; a **line of credit** and a loan whose account is
  a current account (shareholder loans by default) are current in full; a loan without a schedule
  on a non-current account is long-term; **long-term** = closing − current;
- **schedule** — the schedule's balance on ``date_to`` (amount financed less the principal of the
  lines posted by then; a line of credit's draws less repayments) — a warning when the accounting
  book's closing differs from it.

Loans are every non-draft loan with a loan account; a loan that starts after ``date_to`` (its
disbursement or opening-balance date) is left out, as is a loan with nothing in the period and
nothing owed on either date. A **foreign-currency** loan's GL figures are in the base currency
(R-02 revaluation); its schedule principal is converted at the ``date_to`` rate (``resolve_rate``)
for the split — without a rate the split falls back to the account's classification and a warning
names the loan. A loan account linked to two loans (not something FN-01 does) is reported on the
first loan only, with a warning. Nothing here posts.
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
SOURCE_TYPE = "finance.loan"
CURRENT_SUBTYPES = frozenset(
    {"current_liability", "current_asset", "bank", "payroll_liability", "sales_tax_control"}
)


def horizon(day: dt.date) -> dt.date:
    """Twelve months after ``day`` (29 Feb → 28 Feb)."""
    try:
        return day.replace(year=day.year + 1)
    except ValueError:
        return day.replace(year=day.year + 1, day=28)


def _cents(value: Any) -> Decimal:
    return Decimal(value or 0).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class LoanRoll:
    loan: Any
    opening: Decimal = ZERO
    additions: Decimal = ZERO
    repaid: Decimal = ZERO
    interest_charged: Decimal = ZERO
    interest_paid: Decimal = ZERO
    current: Decimal = ZERO
    schedule: Decimal | None = None
    #: How the current portion was found: ``schedule``, ``revolving``, ``current_account``,
    #: ``no_schedule``, ``no_rate``.
    split: str = "schedule"

    @property
    def closing(self) -> Decimal:
        return self.opening + self.additions - self.repaid

    @property
    def long_term(self) -> Decimal:
        return self.closing - self.current

    @property
    def borrowed(self) -> bool:
        return bool(self.loan.is_borrowed)

    def as_dict(self) -> dict[str, Any]:
        loan = self.loan
        return {
            "loan": str(loan.public_id),
            "label": loan.label,
            "reference": loan.reference,
            "type": loan.type,
            "direction": loan.direction,
            "currency": loan.currency,
            "account": loan.loan_account.code if loan.loan_account_id else None,
            "opening": f"{self.opening:.2f}",
            "additions": f"{self.additions:.2f}",
            "repaid": f"{self.repaid:.2f}",
            "interest_charged": f"{self.interest_charged:.2f}",
            "interest_paid": f"{self.interest_paid:.2f}",
            "closing": f"{self.closing:.2f}",
            "current": f"{self.current:.2f}",
            "long_term": f"{self.long_term:.2f}",
            "schedule": None if self.schedule is None else f"{self.schedule:.2f}",
            "split": self.split,
        }


@dataclass
class Continuity:
    date_from: dt.date
    date_to: dt.date
    book: str
    rolls: list[LoanRoll]
    #: The loan accounts' balances in the GL on ``date_to`` by direction (borrowed / lent).
    gl: dict[str, Decimal] = field(default_factory=dict)
    warnings: list[dict[str, str]] = field(default_factory=list)

    @property
    def borrowed(self) -> list[LoanRoll]:
        return [r for r in self.rolls if r.borrowed]

    @property
    def lent(self) -> list[LoanRoll]:
        return [r for r in self.rolls if not r.borrowed]

    def closing(self, direction: str) -> Decimal:
        rows = self.borrowed if direction == "borrowed" else self.lent
        return sum((r.closing for r in rows), ZERO)

    def difference(self, direction: str) -> Decimal:
        return self.closing(direction) - self.gl.get(direction, ZERO)

    def total(self, direction: str, name: str) -> Decimal:
        rows = self.borrowed if direction == "borrowed" else self.lent
        return sum((getattr(r, name) for r in rows), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "date_from": self.date_from.isoformat(),
            "date_to": self.date_to.isoformat(),
            "book": self.book,
            "borrowed": [r.as_dict() for r in self.borrowed],
            "lent": [r.as_dict() for r in self.lent],
            "tieout": {
                direction: {
                    "closing": f"{self.closing(direction):.2f}",
                    "gl": f"{self.gl.get(direction, ZERO):.2f}",
                    "difference": f"{self.difference(direction):.2f}",
                }
                for direction in ("borrowed", "lent")
            },
            "warnings": list(self.warnings),
        }


def start_of(loan: Any) -> dt.date | None:
    """When the loan entered the books: its disbursement, else its opening-balance date."""
    found: dt.date | None = loan.disbursement_date or loan.opening_balance_date
    return found


def report_loans(organisation: Any, date_to: dt.date) -> list[Any]:
    """Non-draft loans with a loan account that started on or before ``date_to``."""
    from numo9.finance.models import Loan, LoanStatus

    with org_context(organisation):
        loans = list(
            Loan.objects.filter(loan_account__isnull=False, deleted_at__isnull=True)
            .exclude(status=LoanStatus.DRAFT)
            .select_related("loan_account", "interest_account", "contact")
            .order_by("direction", "pk")
        )
    return [loan for loan in loans if (start_of(loan) or date_to) <= date_to]


def schedule_balance_on(loan: Any, day: dt.date) -> Decimal:
    """What the schedule says is owed at the end of ``day`` (module docstring)."""
    from numo9.finance.models import LoanScheduleLine, ScheduleLineStatus

    if loan.is_revolving:
        from numo9.finance.revolving import balance_on

        return balance_on(loan, day)
    start = start_of(loan)
    if start is None or start > day:
        return ZERO
    amount = loan.opening_balance if loan.is_existing and loan.opening_balance else loan.principal
    with org_context(loan.organisation):
        repaid = LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            status=ScheduleLineStatus.POSTED,
            posted_journal__date__lte=day,
        ).aggregate(total=Sum("principal"))["total"]
    return Decimal(amount) - Decimal(repaid or ZERO)


def principal_due_after(loan: Any, day: dt.date) -> Decimal | None:
    """Σ principal of the active schedule version's lines due after ``day`` (in the loan's
    currency); None when the loan has no active schedule."""
    from numo9.finance.models import LoanScheduleLine, LoanScheduleVersion

    with org_context(loan.organisation):
        if not LoanScheduleVersion.objects.filter(loan=loan, active=True).exists():
            return None
        found = LoanScheduleLine.objects.filter(
            organisation=loan.organisation,
            version__loan=loan,
            version__active=True,
            due__gt=day,
        ).aggregate(total=Sum("principal"))["total"]
    return Decimal(found or ZERO)


def split_current(
    organisation: Any, roll: LoanRoll, date_to: dt.date, base: str, warn: Any
) -> None:
    """Set ``roll.current`` / ``roll.split`` (module docstring: the current portion)."""
    loan = roll.loan
    closing = roll.closing
    if closing <= 0:
        roll.current, roll.split = ZERO, "schedule"
        return
    if loan.is_revolving:
        roll.current, roll.split = closing, "revolving"
        return
    if loan.loan_account.subtype in CURRENT_SUBTYPES:
        roll.current, roll.split = closing, "current_account"
        return
    later = principal_due_after(loan, horizon(date_to))
    if later is None:
        roll.current, roll.split = ZERO, "no_schedule"
        return
    if loan.currency and loan.currency.upper() != base:
        from numo9.currencies.rates import RateMissing, resolve_rate

        try:
            rate = resolve_rate(organisation, loan.currency, date_to).rate
        except RateMissing:
            roll.current, roll.split = ZERO, "no_rate"
            warn(
                "finance.continuity.no_rate",
                _("There's no %(currency)s rate on %(date)s: %(loan)s is shown as long-term.")
                % {"currency": loan.currency, "date": date_to.isoformat(), "loan": loan.label},
            )
            return
        later = _cents(later * rate)
    long_term = min(max(later, ZERO), closing)
    roll.current, roll.split = closing - long_term, "schedule"


def _interest_charged(
    organisation: Any, loans: list[Any], date_from: dt.date, date_to: dt.date, book: str
) -> dict[int, Decimal]:
    """Per loan: its own journals' lines on its interest account in the book (signed: expense for
    a borrowed loan, income for a lent one)."""
    from numo9.ledger.balances import posted_lines

    by_public = {str(loan.public_id): loan for loan in loans if loan.interest_account_id}
    if not by_public:
        return {}
    accounts = {loan.interest_account_id for loan in by_public.values()}
    rows = (
        posted_lines(
            book,
            date_from=date_from,
            date_to=date_to,
            accounts=accounts,
            organisation=organisation,
        )
        .filter(entry__source_type=SOURCE_TYPE, entry__source_id__in=list(by_public))
        .values("entry__source_id", "account_id")
        .annotate(debit=Sum("debit"), credit=Sum("credit"))
        .order_by()
    )
    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for row in rows:
        loan = by_public[row["entry__source_id"]]
        if row["account_id"] != loan.interest_account_id:
            continue
        net = Decimal(row["debit"] or 0) - Decimal(row["credit"] or 0)
        out[loan.pk] += net if loan.is_borrowed else -net
    return out


def interest_paid(loans: list[Any], date_from: dt.date, date_to: dt.date) -> dict[int, Decimal]:
    """Per loan: the interest of its payment and statement-interest postings whose journal is
    posted (not reversed) and dated in the period."""
    from numo9.finance.models import LoanPosting, PostingKind, PostingStatus
    from numo9.ledger.models import JournalStatus

    if not loans:
        return {}
    organisation = loans[0].organisation
    with org_context(organisation):
        rows = (
            LoanPosting.objects.filter(
                loan__in=[loan.pk for loan in loans],
                kind__in=(PostingKind.PAYMENT, PostingKind.STATEMENT_INTEREST),
                status=PostingStatus.POSTED,
                entry__status=JournalStatus.POSTED,
                entry__date__gte=date_from,
                entry__date__lte=date_to,
            )
            .values("loan_id")
            .annotate(total=Sum("interest"))
            .order_by()
        )
        return {row["loan_id"]: Decimal(row["total"] or ZERO) for row in rows}


def continuity(
    organisation: Any, date_from: dt.date, date_to: dt.date, book: str = "accounting"
) -> Continuity:
    """Every loan rolled forward over ``date_from`` … ``date_to`` in ``book`` (module docstring)."""
    from numo9.currencies.rates import base_currency
    from numo9.ledger.balances import balances, totals

    result = Continuity(date_from, date_to, book, [])

    def warn(code: str, message: str) -> None:
        result.warnings.append({"code": code, "message": message})

    loans = report_loans(organisation, date_to)
    seen: dict[int, Any] = {}
    owners: list[Any] = []
    for loan in loans:
        first = seen.get(loan.loan_account_id)
        if first is None:
            seen[loan.loan_account_id] = loan
            owners.append(loan)
        else:
            warn(
                "finance.continuity.shared_account",
                _("%(loan)s uses the loan account of %(first)s: its figures are reported there.")
                % {"loan": loan.label, "first": first.label},
            )
    accounts = [loan.loan_account_id for loan in owners]
    with org_context(organisation):
        opening = balances(
            book,
            as_of=date_from - dt.timedelta(days=1),
            accounts=accounts,
            organisation=organisation,
        )
        moves = totals(
            book, date_from=date_from, as_of=date_to, accounts=accounts, organisation=organisation
        )
        charged = _interest_charged(organisation, owners, date_from, date_to, book)
        paid = interest_paid(owners, date_from, date_to)
        base = base_currency(organisation).upper()
    for loan in owners:
        sign = -1 if loan.is_borrowed else 1
        debit, credit = moves.get(loan.loan_account_id, (ZERO, ZERO))
        roll = LoanRoll(
            loan,
            opening=sign * opening.get(loan.loan_account_id, ZERO),
            additions=Decimal(credit if loan.is_borrowed else debit),
            repaid=Decimal(debit if loan.is_borrowed else credit),
            interest_charged=charged.get(loan.pk, ZERO),
            interest_paid=paid.get(loan.pk, ZERO),
        )
        idle = not (roll.opening or roll.additions or roll.repaid or roll.interest_charged)
        if idle and not roll.interest_paid:
            continue
        split_current(organisation, roll, date_to, base, warn)
        if book == "accounting":
            roll.schedule = schedule_balance_on(loan, date_to)
            if roll.schedule != roll.closing:
                warn(
                    "finance.continuity.schedule_difference",
                    _(
                        "%(loan)s: the loan account shows %(ledger)s, the schedule %(schedule)s on "
                        "%(date)s."
                    )
                    % {
                        "loan": loan.label,
                        "ledger": f"{roll.closing:.2f}",
                        "schedule": f"{roll.schedule:.2f}",
                        "date": date_to.isoformat(),
                    },
                )
        result.rolls.append(roll)
    for direction in ("borrowed", "lent"):
        sign = -1 if direction == "borrowed" else 1
        ids = [loan.loan_account_id for loan in owners if loan.is_borrowed == (sign < 0)]
        if not ids:
            result.gl[direction] = ZERO
            continue
        with org_context(organisation):
            found = balances(book, as_of=date_to, accounts=ids, organisation=organisation)
        result.gl[direction] = sign * sum(found.values(), ZERO)
    return result


__all__ = [
    "Continuity",
    "LoanRoll",
    "continuity",
    "horizon",
    "interest_paid",
    "principal_due_after",
    "report_loans",
    "schedule_balance_on",
    "split_current",
    "start_of",
]
