"""Contractor payments path (N-11-T07): contractors are paid through accounts payable, never
through a pay run, so nothing is withheld and the amount lands in T4A box 048.

A contractor (N-11 ``payroll_treatment(worker, pay_date)`` → no withholding, slip T4A) has no
pay-run line: pay runs refuse contractors (``payroll.run.contractor``) and the statutory
calculators (``numo9.payroll.runs.CALCULATORS``) only run on pay-run lines. Their fees are bills
(E-02) to the worker's supplier contact paid by bill payments (E-06); the N-08 T4A aggregator
(``numo9.yearend.t4a.collect``) reads those posted payments and, because the contact belongs to a
worker whose treatment on the payment date is a T4A, reports them on the **worker's** T4A in box
048 (fees for services) — or the box mapped to the expense account (``T4ABoxMapping``).

- ``supplier_contact(worker, user=None)`` — the worker's linked contact (``Worker.contact``,
  M-01), created on first use as a contractor + supplier contact with the worker's legal name and
  ``t4a_flag`` set (B-01: payments to it are reported on T4A slips);
- ``contractor_run(organisation, pay_date, items, bank_account, user)`` — a **contractor run**:
  for each ``ContractorItem(worker, amount, description, account, supplier_invoice_no, tax_code)``
  a bill to the worker's contact (net = the fee; GST/HST only when the contractor charges it —
  never a source deduction) is approved through the normal bill rules (routing, approval limits,
  AP lock date) and paid in full from ``bank_account`` on the pay date. All or nothing. Each row
  gives gross, deductions (always 0.00) and net (= what the bill payment paid);
- ``pay_contractor(worker, …)`` — the same for one worker;
- ``t4a_worksheet(worker, tax_year)`` — the worker's T4A boxes and sources from the aggregator
  (the "T4A worksheet" the payment appears on).

Refusals (``people.contractor_payment.*``): ``not_contractor`` — the worker's treatment on the pay
date is statutory (an employee is paid through a pay run, with source deductions);
``amount`` — the fee must be more than zero; ``empty`` — a run needs at least one item;
``worker_archived``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .classification import payroll_treatment
from .models import PeopleError, Worker

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
SOURCE = "people.contractor_payment"


@dataclass(frozen=True)
class ContractorItem:
    """One contractor's fee in a contractor run."""

    worker: Worker
    amount: Decimal
    description: str = ""
    account: Any = None  # the expense account (mapped accounts go to their T4A box)
    supplier_invoice_no: str = ""
    tax_code: Any = None  # GST/HST the contractor charges, if registered (never withheld)


@dataclass(frozen=True)
class ContractorPaymentRow:
    worker: Worker
    bill: Any
    payment: Any
    gross: Decimal
    deductions: Decimal
    net: Decimal
    t4a_box: str


@dataclass(frozen=True)
class ContractorRunResult:
    pay_date: dt.date
    rows: list[ContractorPaymentRow] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((row.net for row in self.rows), ZERO)


def _person(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def supplier_contact(worker: Worker, user: Any = None) -> Any:
    """The worker's linked contact, created (contractor + supplier, T4A flag) on first use."""
    from numo9.contacts.models import Contact, ContactRole

    with org_context(worker.organisation), transaction.atomic():
        locked = Worker.objects.select_for_update().get(pk=worker.pk)
        if locked.contact_id is not None:
            contact = locked.contact
            roles = list(contact.roles or [])
            missing = [r for r in (ContactRole.CONTRACTOR, ContactRole.SUPPLIER) if r not in roles]
            if missing or not contact.t4a_flag:
                contact.roles = roles + missing
                contact.t4a_flag = True
                contact.save()
        else:
            contact = Contact(
                organisation=worker.organisation,
                display_name=locked.display_name,
                legal_name=f"{locked.legal_first_name} {locked.legal_last_name}".strip(),
                roles=[ContactRole.CONTRACTOR, ContactRole.SUPPLIER],
                t4a_flag=True,
                created_by=_person(user),
            )
            contact.save()  # validates itself (B-01)
            locked.contact = contact
            locked.save(update_fields=["contact", "updated_at"])
        worker.contact = contact
        return contact


def _check(item: ContractorItem, pay_date: dt.date) -> Decimal:
    worker = item.worker
    if worker.deleted_at is not None:
        raise PeopleError.on(
            "worker", _("This worker is archived."), "people.contractor_payment.worker_archived"
        )
    treatment = payroll_treatment(worker, pay_date)
    if treatment.slip != "T4A":
        raise PeopleError.on(
            "worker",
            _(
                "%(worker)s is an employee on %(date)s: employees are paid through a pay run, "
                "with source deductions."
            ),
            "people.contractor_payment.not_contractor",
            worker=worker.display_name,
            date=pay_date.isoformat(),
        )
    amount = Decimal(item.amount).quantize(CENT)
    if amount <= ZERO:
        raise PeopleError.on(
            "amount",
            _("A contractor payment is more than zero."),
            "people.contractor_payment.amount",
        )
    return amount


def _default_account(organisation: Any) -> Any:
    """The first live expense account of the chart (the run's default fee account)."""
    from numo9.ledger.models import Account

    found = (
        Account.objects.filter(type="expense", deleted_at__isnull=True, system_role="")
        .order_by("code")
        .first()
    )
    if found is None:
        raise PeopleError.on(
            "account",
            _("Choose the expense account for the contractor fees."),
            "people.contractor_payment.account",
        )
    return found


def _reference(contact: Any, pay_date: dt.date) -> str:
    """A supplier reference when the contractor gave no invoice number ("FEES-2026-03-13", then
    "-2", "-3" for another payment that day) — bills may require one (A-05 setting)."""
    from numo9.purchases.uniqueness import number_conflict

    base = f"FEES-{pay_date.isoformat()}"
    candidate, n = base, 1
    while number_conflict(contact, candidate) is not None:
        n += 1
        candidate = f"{base}-{n}"
    return candidate


def _bill(item: ContractorItem, amount: Decimal, pay_date: dt.date, user: Any) -> Any:
    from numo9.purchases.bills import recalculate
    from numo9.purchases.models import Bill, BillLine

    worker = item.worker
    contact = supplier_contact(worker, user)
    draft = Bill(
        organisation=worker.organisation,
        contact=contact,
        date=pay_date,
        due_date=pay_date,
        created_by=_person(user),
        supplier_invoice_no=item.supplier_invoice_no or _reference(contact, pay_date),
        tax_mode="exclusive" if item.tax_code is not None else "no_tax",
    )
    draft.save()
    BillLine(
        organisation=worker.organisation,
        document=draft,
        position=0,
        description=item.description or str(_("Contractor fees")),
        quantity=Decimal("1"),
        unit_price=amount,
        account=item.account or _default_account(worker.organisation),
        tax_code=item.tax_code,
    ).save()
    return recalculate(draft)


def contractor_run(
    organisation: Any,
    pay_date: dt.date,
    items: list[ContractorItem],
    bank_account: Any,
    user: Any,
) -> ContractorRunResult:
    """Pay contractors through AP on ``pay_date`` (module docstring); all or nothing."""
    from numo9.purchases.bill_payments import pay_bill
    from numo9.purchases.bill_posting import approve

    if not items:
        raise PeopleError.on(
            "items",
            _("Add at least one contractor to pay."),
            "people.contractor_payment.empty",
        )
    rows: list[ContractorPaymentRow] = []
    with org_context(organisation), transaction.atomic():
        for item in items:
            amount = _check(item, pay_date)
            treatment = payroll_treatment(item.worker, pay_date)
            bill = approve(_bill(item, amount, pay_date, user), user)
            payment = pay_bill(
                bill,
                bank_account,
                pay_date,
                Decimal(bill.total),
                user,
                reference=str(_("Contractor fees")),
                discount=ZERO,
            )
            rows.append(
                ContractorPaymentRow(
                    worker=item.worker,
                    bill=bill,
                    payment=payment,
                    gross=Decimal(bill.total),
                    deductions=ZERO,  # contractors: no CPP / QPP, EI or income tax withheld
                    net=Decimal(payment.amount),
                    t4a_box=treatment.t4a_box,
                )
            )
    return ContractorRunResult(pay_date=pay_date, rows=rows)


def pay_contractor(
    worker: Worker,
    pay_date: dt.date,
    amount: Decimal,
    bank_account: Any,
    user: Any,
    **fields: Any,
) -> ContractorPaymentRow:
    """One contractor's fee paid through AP (``contractor_run`` with one item)."""
    result = contractor_run(
        worker.organisation,
        pay_date,
        [ContractorItem(worker=worker, amount=amount, **fields)],
        bank_account,
        user,
    )
    return result.rows[0]


def t4a_worksheet(worker: Worker, tax_year: int) -> dict[str, Any]:
    """The worker's T4A boxes and sources for the tax year (N-08 aggregator)."""
    from numo9.yearend.t4a import collect

    for draft in collect(worker.organisation, tax_year):
        if draft.worker is not None and draft.worker.pk == worker.pk:
            return {"boxes": draft.boxes, "sources": draft.sources}
    return {"boxes": {}, "sources": []}
