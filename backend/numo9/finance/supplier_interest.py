"""Supplier interest (FN-04-T08): late interest a supplier charges us, posted **Dr interest
expense** (or the **penalty** account when it is a not-deductible penalty) **/ Cr AP** through an
ordinary bill to the supplier, and recorded as ``SupplierInterest`` so it is never counted twice.

Two ways in:

- ``record_from_statement(line, user, non_deductible=…)`` — an interest line on the supplier's
  statement (B-02-T07): a positive line the reconciliation (B-02-T08) left unmatched — an interest
  line that matches one of our documents (or whose number is already on one of the supplier's
  bills) is already in the books and is refused (``finance.supplier_interest.matched``), and a
  line is recorded once (``finance.supplier_interest.recorded``). The bill is dated the line's
  date, numbered with the line's invoice number or reference (else
  ``INT-<statement date>-<line>``), one line on the interest expense / penalty account with the
  exempt purchase code (no input tax credit: interest is an exempt financial service).
- ``accrue(organisation, as_at, user, contact=…, non_deductible=…)`` — interest per the
  supplier's terms (the bill's payment term, else the supplier's purchase term; FN-04-T02 late
  interest fields) on each overdue bill, computed by the FN-04-T06 calculator on the bill's
  overdue balance day by day (bill payments with their discounts and supplier credits applied,
  from their dates; the holdback is not due): one bill per supplier and currency dated
  ``as_at`` (``INT-<as_at>-<currency>``), a line per overdue bill; each overdue bill's days are
  recorded, so the next accrual starts where this one ended. ``preview_accrual`` shows the same,
  writing nothing.

**No double count (FN-04-T09).** Every interest bill line FN-04 makes is flagged "interest
included", and people flag the interest lines of the bills suppliers send. A supplier whose
interest is on such a line of a posted bill is accrued only **after** that bill's date
(``included_until``); an interest line earns no interest (it is left out of the overdue balance);
an interest line on a statement that matches a bill already entered is refused (above). Discounts
are never posted here: E-07 posts them with the payment, FN-04 reads them as part of what settled
a bill.

The bills are approved (posted) unless ``drafts``; a routing rule may still send one for approval
(E-02-T07), like any bill.

``non_deductible_interest(organisation, start, end)`` — the penalties recorded in a period, per
interest bill and in total: what the K-07 tax-adjustment suggestion adds back for the tax book
(FN-05-T09 turns it into a draft tax-adjustment journal once K-07 is built).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Q, Sum
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .credit_accounts import INTEREST_EXPENSE, PENALTY, CreditTermsRefused, require_account
from .credit_interest import Calculation, InterestTerms, calculate
from .models import SupplierInterest, SupplierInterestSource

ZERO = Decimal("0.00")
DEFAULT_TAX_CODE = "purchase.exempt"


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def _refuse(message: str, code: str, **params: Any) -> CreditTermsRefused:
    return CreditTermsRefused(message, code=code, params=params or None)


def _make_bill(
    organisation: Any,
    contact: Any,
    date: dt.date,
    currency: str,
    number: str,
    lines: list[tuple[str, Decimal]],
    account: Any,
    person: Any,
) -> Any:
    from numo9.purchases.bills import recalculate
    from numo9.purchases.models import Bill, BillLine
    from numo9.tax.resolver import code_for

    code = code_for(DEFAULT_TAX_CODE, "purchase", date, organisation)
    bill = Bill(
        organisation=organisation,
        contact=contact,
        date=date,
        due_date=date,
        currency=currency,
        supplier_invoice_no=number,
        reference=str(_("Supplier interest")),
        created_by=person,
    )
    bill.save()
    for position, (description, amount) in enumerate(lines):
        BillLine(
            organisation=organisation,
            document=bill,
            position=position,
            description=description[:500],
            quantity=Decimal("1"),
            unit_price=amount,
            account=account,
            tax_code=code,
            interest_included=True,  # FN-04-T09: the supplier's interest, never accrued again
        ).save()
    return recalculate(bill)


def _post(bill: Any, person: Any, drafts: bool) -> Any:
    if drafts:
        return bill
    from numo9.purchases.bill_posting import approve

    return approve(bill, person)


# ---- from a supplier statement -----------------------------------------------------------


def record_from_statement(
    line: Any, user: Any = None, *, non_deductible: bool = False, drafts: bool = False
) -> SupplierInterest:
    """Record an interest line of a supplier's statement (module docstring)."""
    from numo9.contacts.reconciliation import reconcile

    statement = line.statement
    organisation = statement.organisation
    person = _person(user)
    with org_context(organisation), transaction.atomic():
        if Decimal(line.amount) <= ZERO:
            raise _refuse(
                _("Only an amount the supplier charges (more than zero) can be interest."),
                "finance.supplier_interest.not_positive",
            )
        if SupplierInterest.objects.filter(statement_line=line).exists():
            raise _refuse(
                _("This statement line is already recorded as interest."),
                "finance.supplier_interest.recorded",
            )
        from numo9.purchases.uniqueness import number_conflict

        number = (
            line.invoice_number.strip()
            or line.reference.strip()
            or f"INT-{statement.statement_date.isoformat()}-{line.position}"
        )
        matched = any(pair.line_id == line.pk for pair in reconcile(statement).pairs)
        if matched or number_conflict(statement.contact, number) is not None:
            raise _refuse(
                _("This statement line matches one of your documents: it is already in the books."),
                "finance.supplier_interest.matched",
            )
        account = require_account(organisation, PENALTY if non_deductible else INTEREST_EXPENSE)
        text = line.description.strip() or _("Interest charged by %(supplier)s") % {
            "supplier": statement.contact.display_name
        }
        bill = _make_bill(
            organisation,
            statement.contact,
            line.date,
            statement.currency,
            number,
            [(text, Decimal(line.amount))],
            account,
            person,
        )
        record = SupplierInterest(
            organisation=organisation,
            contact=statement.contact,
            source=SupplierInterestSource.STATEMENT,
            date=line.date,
            currency=statement.currency,
            amount=Decimal(line.amount),
            non_deductible=non_deductible,
            bill=bill,
            statement_line=line,
            created_by=person,
        )
        record.save()
        _post(bill, person, drafts)
        return record


# ---- accrued per the supplier's terms ----------------------------------------------------


@dataclass(frozen=True)
class AccruedLine:
    bill_id: int
    number: str  # the supplier's invoice number, else our bill number
    contact_id: int
    currency: str
    terms: InterestTerms
    calculation: Calculation

    @property
    def amount(self) -> Decimal:
        return self.calculation.amount


@dataclass
class SupplierCharge:
    contact_id: int
    currency: str
    lines: list[AccruedLine] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)


def _terms_of(bill: Any) -> InterestTerms | None:
    return InterestTerms.of_term(bill.terms) or InterestTerms.of_term(
        getattr(bill.contact, "purchase_payment_term", None)
    )


def _bill_movements(
    bill_ids: list[int], as_at: dt.date
) -> dict[int, list[tuple[dt.date, Decimal]]]:
    from numo9.purchases.models import BillPayment, BillPaymentStatus, SupplierCreditApplication

    out: dict[int, list[tuple[dt.date, Decimal]]] = defaultdict(list)
    paid = BillPayment._base_manager.filter(bill_id__in=bill_ids, date__lte=as_at).filter(
        Q(status=BillPaymentStatus.POSTED)
        | Q(status=BillPaymentStatus.VOID, void_entry__date__gt=as_at)
    )
    for bill_id, day, amount, discount in paid.values_list("bill_id", "date", "amount", "discount"):
        out[bill_id].append((day, Decimal(amount) + Decimal(discount)))
    for bill_id, day, amount in SupplierCreditApplication._base_manager.filter(
        bill_id__in=bill_ids, date__lte=as_at
    ).values_list("bill_id", "date", "amount"):
        out[bill_id].append((day, Decimal(amount)))
    return out


def included_until(organisation: Any) -> dict[int, dt.date]:
    """Per supplier, the latest date up to which its interest is already in the books: the date
    of its latest posted bill with a line flagged "interest included" (FN-04-T09) — the supplier
    billed its interest (or FN-04 recorded it) to that date, so accrual starts after it."""
    from django.db.models import Max

    from numo9.purchases.models import BillLine, BillStatus

    with org_context(organisation):
        rows = (
            BillLine._base_manager.filter(
                organisation=organisation,
                interest_included=True,
                document__deleted_at__isnull=True,
                document__status__in=(
                    BillStatus.AWAITING_PAYMENT,
                    BillStatus.PARTIALLY_PAID,
                    BillStatus.PAID,
                ),
            )
            .values("document__contact_id")
            .annotate(last=Max("document__date"))
        )
        return {row["document__contact_id"]: row["last"] for row in rows}


def _interest_lines(bill_ids: list[int]) -> dict[int, Decimal]:
    """Per bill, the amount of its lines flagged "interest included" (they earn no interest)."""
    from numo9.purchases.models import BillLine

    out: dict[int, Decimal] = defaultdict(lambda: ZERO)
    for bill_id, amount in BillLine._base_manager.filter(
        document_id__in=bill_ids, interest_included=True
    ).values_list("document_id", "amount"):
        out[bill_id] += Decimal(amount or 0)
    return out


def preview_accrual(
    organisation: Any, as_at: dt.date, *, contact: Any = None
) -> list[SupplierCharge]:
    """What ``accrue`` would record as at ``as_at`` (module docstring); writes nothing."""
    from numo9.purchases.models import Bill, BillStatus

    with org_context(organisation):
        bills = Bill._base_manager.filter(
            organisation=organisation,
            deleted_at__isnull=True,
            status__in=(BillStatus.AWAITING_PAYMENT, BillStatus.PARTIALLY_PAID),
            date__lte=as_at,
            due_date__lt=as_at,
        ).select_related("terms", "contact__purchase_payment_term")
        if contact is not None:
            bills = bills.filter(contact=contact)
        interest_bills = set(SupplierInterest.objects.values_list("bill_id", flat=True))
        rows = [b for b in bills.order_by("due_date", "pk") if b.pk not in interest_bills]
        ids = [b.pk for b in rows]
        moves = _bill_movements(ids, as_at)
        charged: dict[int, dt.date] = {}
        for bill_id, end in SupplierInterest.objects.filter(for_bill_id__in=ids).values_list(
            "for_bill_id", "end"
        ):
            charged[bill_id] = max(end, charged.get(bill_id, end))
        included = included_until(organisation)
        interest_only = _interest_lines(ids)
    groups: dict[tuple[int, str], SupplierCharge] = {}
    for bill in rows:
        terms = _terms_of(bill)
        if terms is None or bill.due_date is None:
            continue
        since = max(
            [d for d in (charged.get(bill.pk), included.get(bill.contact_id)) if d is not None],
            default=None,
        )
        total = (
            Decimal(bill.total)
            - Decimal(bill.holdback_amount or 0)
            - interest_only.get(bill.pk, ZERO)  # no interest on interest
        )
        found = calculate(terms, total, moves.get(bill.pk, []), bill.due_date, as_at, since)
        if found is None:
            continue
        key = (bill.contact_id, bill.currency)
        groups.setdefault(key, SupplierCharge(bill.contact_id, bill.currency)).lines.append(
            AccruedLine(
                bill.pk,
                bill.supplier_invoice_no or bill.number,
                bill.contact_id,
                bill.currency,
                terms,
                found,
            )
        )
    return list(groups.values())


def accrue(
    organisation: Any,
    as_at: dt.date,
    user: Any = None,
    *,
    contact: Any = None,
    non_deductible: bool = False,
    drafts: bool = False,
) -> list[SupplierInterest]:
    """Accrue supplier interest per the suppliers' terms as at ``as_at`` (module docstring)."""
    from numo9.contacts.models import Contact
    from numo9.purchases.models import Bill

    person = _person(user)
    made: list[SupplierInterest] = []
    with org_context(organisation), transaction.atomic():
        account = require_account(organisation, PENALTY if non_deductible else INTEREST_EXPENSE)
        charges = preview_accrual(organisation, as_at, contact=contact)
        list(
            Bill._base_manager.select_for_update()
            .filter(pk__in=[line.bill_id for c in charges for line in c.lines])
            .order_by("pk")
        )
        charges = preview_accrual(organisation, as_at, contact=contact)
        for charge in charges:
            supplier = Contact._base_manager.get(pk=charge.contact_id)
            texts = [
                (
                    _("Interest on %(bill)s: %(start)s – %(end)s, %(days)d days on %(balance)s")
                    % {
                        "bill": line.number,
                        "start": line.calculation.start.isoformat(),
                        "end": line.calculation.end.isoformat(),
                        "days": line.calculation.days,
                        "balance": f"{line.calculation.balance:,.2f}",
                    },
                    line.amount,
                )
                for line in charge.lines
            ]
            bill = _make_bill(
                organisation,
                supplier,
                as_at,
                charge.currency,
                f"INT-{as_at.isoformat()}-{charge.currency}",
                texts,
                account,
                person,
            )
            for line in charge.lines:
                record = SupplierInterest(
                    organisation=organisation,
                    contact=supplier,
                    source=SupplierInterestSource.ACCRUAL,
                    date=as_at,
                    currency=charge.currency,
                    amount=line.amount,
                    non_deductible=non_deductible,
                    bill=bill,
                    for_bill_id=line.bill_id,
                    start=line.calculation.start,
                    end=as_at,
                    days=line.calculation.days,
                    created_by=person,
                )
                record.save()
                made.append(record)
            _post(bill, person, drafts)
    return made


# ---- the K-07 feed -----------------------------------------------------------------------


@dataclass(frozen=True)
class NonDeductible:
    rows: list[dict[str, Any]]
    total: Decimal


def non_deductible_interest(organisation: Any, start: dt.date, end: dt.date) -> NonDeductible:
    """Penalty interest recorded in ``start`` – ``end`` (module docstring): per interest bill,
    in the base currency at the bill's rate, with its account; the bills must be posted."""
    from numo9.purchases.models import BillStatus

    with org_context(organisation):
        rows = (
            SupplierInterest.objects.filter(
                non_deductible=True,
                date__gte=start,
                date__lte=end,
                bill__journal_entry__isnull=False,
            )
            .exclude(bill__status=BillStatus.VOID)
            .values("bill_id", "bill__number", "contact__display_name", "bill__exchange_rate")
            .annotate(amount=Sum("amount"))
            .order_by("bill_id")
        )
        out = [
            {
                "bill": row["bill__number"],
                "supplier": row["contact__display_name"],
                "amount": (Decimal(row["amount"]) * Decimal(row["bill__exchange_rate"])).quantize(
                    Decimal("0.01")
                ),
            }
            for row in rows
        ]
    return NonDeductible(out, sum((row["amount"] for row in out), ZERO))
