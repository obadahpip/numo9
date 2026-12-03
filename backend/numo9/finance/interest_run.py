"""The interest run (FN-04-T07, wireframe FN-04.3): preview, then interest-charge invoices.

``preview(organisation, as_at, contact=…)`` → ``RunPreview`` — writes nothing: the overdue
interest of every open invoice as at the date (``credit_interest.overdue_interest``), grouped into
one **charge per customer and currency** with its lines (invoice, period, days, balance, rate,
amount), the invoices **skipped** with the reason (disputed, opted out, within grace, no rate,
interest invoice), the income account and the default tax code.

``commit(organisation, as_at, user, …)`` — recalculates (``expected_total`` from the preview must
match, so a payment recorded in between is never charged on a stale figure) and, in one
transaction, creates per customer and currency an **ordinary invoice** dated ``as_at`` (due the
same day; reference "Interest charge"): one line per overdue invoice — "Interest on INV-0042:
16 Oct 2026 – 30 Nov 2026, 45 days at 1.5 % per month on 1,000.00" — on the **interest income
account** (``credit_accounts``, mapped or the chart's), tax code **exempt** by default (G-01
``sales.exempt``: interest on an overdue account is an exempt financial service — the accountant
may choose another code). The invoice is **approved and posted** (Dr AR / Cr interest income, no
tax line) unless ``drafts`` asks for drafts to review. Each line's days are recorded as a
``LateFeeCharge`` (shared with D-07) pointing at the interest invoice, so the next run starts where
this one ended and the interest invoice itself never earns interest. A customer's interest is
never charged twice for the same days, even by two runs at once (``sales_late_fee_once_per_day``
and the row lock on the invoices).

Statement lines (the D-07 target) stay with D-07's ``charge_statement``; the run makes invoices.

``run_due(now)`` — the periodic job (``numo9.finance.interest_runs``, hourly): every organisation
whose Finance settings turn the automatic run on is charged, on the 1st of its own month, up to
the last day of the month before; a second run that day finds the days charged and makes nothing.
``manage.py interest_run`` runs the same service by hand (preview, or ``--commit``).
"""

from __future__ import annotations

import datetime as dt
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .credit_accounts import (
    INTEREST_INCOME,
    CreditTermsRefused,
    is_discount_account,
    require_account,
)
from .credit_interest import Calculation, InterestTerms, OverdueInterest, overdue_interest

logger = logging.getLogger(__name__)
ZERO = Decimal("0.00")
JOB = "numo9.finance.interest_runs"
#: The G-01 code interest charges carry by default: interest is an exempt financial service.
DEFAULT_TAX_CODE = "sales.exempt"


@dataclass
class Charge:
    """One interest invoice to be: a customer, a currency and the invoices it charges."""

    contact_id: int
    contact_name: str
    currency: str
    lines: list[OverdueInterest] = field(default_factory=list)

    @property
    def total(self) -> Decimal:
        return sum((line.amount for line in self.lines), ZERO)


@dataclass
class RunPreview:
    as_at: dt.date
    charges: list[Charge]
    skipped: list[OverdueInterest]
    account: Any  # the interest income account, or None when there is none yet
    tax_code: str = DEFAULT_TAX_CODE

    @property
    def total(self) -> Decimal:
        return sum((charge.total for charge in self.charges), ZERO)


@dataclass
class RunResult:
    as_at: dt.date
    invoices: list[Any]
    total: Decimal


def _rate(terms: InterestTerms) -> str:
    rate = f"{terms.rate_pct.normalize():f}"
    if terms.period == "month":
        return _("%(rate)s %% per month") % {"rate": rate}
    return _("%(rate)s %% per year") % {"rate": rate}


def describe(line: OverdueInterest, found: Calculation, terms: InterestTerms) -> str:
    """The interest invoice line's text."""
    return _(
        "Interest on %(invoice)s: %(start)s – %(end)s, %(days)d days at %(rate)s on %(balance)s"
    ) % {
        "invoice": line.number,
        "start": found.start.isoformat(),
        "end": found.end.isoformat(),
        "days": found.days,
        "rate": _rate(terms),
        "balance": f"{found.balance:,.2f}",
    }


def preview(organisation: Any, as_at: dt.date, *, contact: Any = None) -> RunPreview:
    """What a run as at ``as_at`` would charge (module docstring); writes nothing."""
    from numo9.contacts.models import Contact

    from .credit_accounts import account_for

    found = overdue_interest(organisation, as_at, contact=contact, include_skipped=True)
    groups: dict[tuple[int, str], Charge] = {}
    with org_context(organisation):
        names = dict(
            Contact._base_manager.filter(pk__in={line.contact_id for line in found}).values_list(
                "pk", "display_name"
            )
        )
    for line in found:
        if line.skipped is not None:
            continue
        key = (line.contact_id, line.currency)
        if key not in groups:
            groups[key] = Charge(
                line.contact_id, str(names.get(line.contact_id, "")), line.currency
            )
        groups[key].lines.append(line)
    charges = sorted(groups.values(), key=lambda c: (c.contact_name.lower(), c.currency))
    return RunPreview(
        as_at=as_at,
        charges=charges,
        skipped=[line for line in found if line.skipped is not None],
        account=account_for(organisation, INTEREST_INCOME),
    )


def _lock_invoices(organisation: Any, ids: list[int]) -> None:
    from numo9.sales.models import Invoice

    list(Invoice._base_manager.select_for_update().filter(pk__in=ids).order_by("pk"))


def commit(
    organisation: Any,
    as_at: dt.date,
    user: Any = None,
    *,
    contact: Any = None,
    expected_total: Decimal | None = None,
    tax_code: str = DEFAULT_TAX_CODE,
    account: Any = None,
    drafts: bool = False,
) -> RunResult:
    """Create the interest invoices of a run (module docstring)."""
    from numo9.contacts.models import Contact
    from numo9.sales.models import Invoice, InvoiceLine, LateFeeCharge, LateFeeTarget
    from numo9.sales.posting import approve, recalculate
    from numo9.tax.resolver import code_for

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(organisation), transaction.atomic():
        income = account or require_account(organisation, INTEREST_INCOME)
        if is_discount_account(organisation, income):  # FN-04-T09: E-07 alone posts discounts
            raise CreditTermsRefused(
                _("Interest can't post to an early-payment discount account."),
                code="finance.credit_terms.discount_account",
            )
        shown = preview(organisation, as_at, contact=contact)
        _lock_invoices(
            organisation, [line.invoice_id for charge in shown.charges for line in charge.lines]
        )
        shown = preview(organisation, as_at, contact=contact)  # after the lock: nothing moved
        if expected_total is not None and Decimal(expected_total) != shown.total:
            raise CreditTermsRefused(
                _(
                    "The interest changed since the preview (%(expected)s, now %(total)s): "
                    "preview the run again."
                ),
                code="finance.interest_run.stale",
                params={
                    "expected": f"{Decimal(expected_total):.2f}",
                    "total": f"{shown.total:.2f}",
                },
            )
        code = code_for(tax_code, "sales", as_at, organisation) if tax_code else None
        made: list[Any] = []
        for charge in shown.charges:
            invoice = Invoice(
                organisation=organisation,
                contact=Contact._base_manager.get(pk=charge.contact_id),
                date=as_at,
                due_date=as_at,
                currency=charge.currency,
                reference=str(_("Interest charge")),
                created_by=person,
            )
            invoice.save()
            charged = [
                (line, line.calculation, line.terms)
                for line in charge.lines
                if line.calculation is not None and line.terms is not None
            ]
            for position, (line, found, terms) in enumerate(charged):
                InvoiceLine(
                    organisation=organisation,
                    document=invoice,
                    position=position,
                    description=describe(line, found, terms),
                    quantity=Decimal("1"),
                    unit_price=line.amount,
                    account=income,
                    tax_code=code,
                ).save()
            invoice = recalculate(invoice)
            for line, found, terms in charged:
                LateFeeCharge(
                    organisation=organisation,
                    invoice_id=line.invoice_id,
                    start=found.start,
                    end=as_at,
                    days=found.days,
                    balance=found.balance,
                    rate_pct=terms.annual_pct,
                    amount=found.amount,
                    target=LateFeeTarget.FEE_INVOICE,
                    fee_invoice=invoice,
                    created_by=person,
                ).save()
            if not drafts:
                invoice = approve(invoice, person)
            made.append(invoice)
        return RunResult(as_at, made, shown.total)


# ---- the periodic job ----------------------------------------------------------------------


def run_due(now: dt.datetime | None = None) -> dict[str, int]:
    """Charge every organisation with the automatic run on, on the 1st of its month (module
    docstring). One transaction per organisation; a failing one is logged and skipped."""
    from numo9.orgsettings.locks import local_date
    from numo9.tenancy.models import Organisation

    from .models import FinanceSettings

    now = now or timezone.now()
    counts = {"organisations": 0, "invoices": 0, "failed": 0}
    with_auto = FinanceSettings._base_manager.filter(
        auto_interest_run=True, deleted_at__isnull=True
    ).values_list("organisation_id", flat=True)
    for organisation in Organisation.objects.filter(pk__in=list(with_auto)).order_by("pk"):
        today = local_date(organisation, now)
        if today.day != 1:
            continue
        as_at = today - dt.timedelta(days=1)  # the last day of the month before
        try:
            result = commit(organisation, as_at)
        except Exception:  # one organisation never stops the others
            logger.exception("interest run failed for organisation %s", organisation.pk)
            counts["failed"] += 1
            continue
        counts["organisations"] += 1
        counts["invoices"] += len(result.invoices)
    return counts
