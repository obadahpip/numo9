"""T4A aggregator (N-08-T09): fees for services and other configured boxes from what the
organisation paid in the tax year.

**Who gets a T4A** — the supplier of a bill payment when

- the contact is flagged ``t4a_flag`` (B-01: "payments to this contact are reported on T4A
  slips"), or
- the contact is linked to a worker (``Worker.contact``, M-01) whose payroll treatment on the
  payment date is a T4A (``numo9.people.classification.payroll_treatment`` — N-11: a contractor;
  never ``Worker.type`` directly). A reclassification during the year is honoured per payment.

The slip's holder is the worker when the worker is a contractor on the payment date (the slip
prints the SIN from the worker master), otherwise the contact (business number).

**What is reported** — CRA rules (RC4157): amounts are reported for **the year they are paid**
(posted ``BillPayment`` rows dated in the tax year; void and pending payments are ignored),
**without GST/HST or PST**. Each payment's cash amount is spread over the bill's lines in proportion
to their net amounts, scaled to the bill's amount before tax (``total − tax_total``, which also
removes the document discount), and converted to CAD at the payment's exchange rate. A line goes to
box 048 (fees for services) unless its account has a ``T4ABoxMapping`` (box 020, 028…). Amounts are
summed unrounded per holder and box and rounded half-up to the cent at the end; a holder whose boxes
are all zero gets no slip (zero-amount slips are not issued).

``build_t4a_slips(slip_year)`` writes the result as original T4A slips of an **open** slip year:
the current original slip of a holder is updated, a new holder gets a new slip and a holder who no
longer qualifies loses its slip (soft-deleted). Every slip lists its sources (payment, bill, date,
box, amount). After the year is reviewed, changes go through amendments (N-08-T19).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import (
    T4A_DEFAULT_BOX,
    ReportType,
    Slip,
    SlipType,
    SlipYear,
    SlipYearStatus,
    T4ABoxMapping,
    YearendError,
    holder_key_for,
)

ZERO = Decimal("0")


@dataclass
class T4ADraft:
    """The boxes of one T4A holder before they are written as a slip."""

    worker: Any = None
    contact: Any = None
    raw: dict[str, Decimal] = field(default_factory=lambda: defaultdict(lambda: ZERO))
    sources: list[dict[str, Any]] = field(default_factory=list)

    @property
    def holder_key(self) -> str:
        return holder_key_for(
            worker_id=getattr(self.worker, "pk", None) if self.worker is not None else None,
            contact_id=None if self.worker is not None else self.contact.pk,
        )

    @property
    def boxes(self) -> dict[str, Decimal]:
        rounded = {code: box_catalogue.money(value) for code, value in self.raw.items()}
        return {code: value for code, value in rounded.items() if value != 0}


@dataclass(frozen=True)
class BuildResult:
    created: int
    updated: int
    removed: int
    slips: list[Slip]


def _mapping() -> dict[int, str]:
    return dict(
        T4ABoxMapping.objects.filter(deleted_at__isnull=True).values_list("account_id", "box")
    )


def _workers_by_contact() -> dict[int, Any]:
    from numo9.people.models import Worker

    found: dict[int, Any] = {}
    for worker in Worker.objects.filter(contact__isnull=False, deleted_at__isnull=True):
        found.setdefault(worker.contact_id, worker)
    return found


def _bill_shares(bill: Any, mapping: dict[int, str]) -> list[tuple[str, Decimal]]:
    """(box, share of the bill's pre-tax amount) per line, shares in the bill's currency."""
    lines = list(bill.lines.all())
    before_tax = Decimal(bill.total) - Decimal(bill.tax_total)
    nets = sum((Decimal(line.net) for line in lines), ZERO)
    if not lines or nets == 0:
        return [(T4A_DEFAULT_BOX, before_tax)]
    return [
        (mapping.get(line.account_id, T4A_DEFAULT_BOX), before_tax * Decimal(line.net) / nets)
        for line in lines
    ]


def collect(organisation: Any, tax_year: int) -> list[T4ADraft]:
    """The T4A holders of the tax year with their unrounded boxes and sources."""
    from numo9.people.classification import payroll_treatment
    from numo9.purchases.models import BillPayment, BillPaymentStatus

    with org_context(organisation):
        mapping = _mapping()
        workers = _workers_by_contact()
        payments = (
            BillPayment.objects.filter(
                status=BillPaymentStatus.POSTED,
                date__gte=dt.date(tax_year, 1, 1),
                date__lte=dt.date(tax_year, 12, 31),
                deleted_at__isnull=True,
            )
            .select_related("bill", "contact")
            .prefetch_related("bill__lines")
            .order_by("date", "pk")
        )
        drafts: dict[str, T4ADraft] = {}
        for payment in payments:
            contact = payment.contact
            worker = workers.get(contact.pk)
            contractor = (
                worker is not None and payroll_treatment(worker, payment.date).slip == "T4A"
            )
            if not (contractor or contact.t4a_flag):
                continue
            draft = T4ADraft(worker=worker if contractor else None, contact=contact)
            draft = drafts.setdefault(draft.holder_key, draft)
            bill = payment.bill
            total = Decimal(bill.total)
            if total == 0:
                continue
            fraction = Decimal(payment.amount) / total
            rate = Decimal(payment.exchange_rate or 1)
            for box, share in _bill_shares(bill, mapping):
                amount = share * fraction * rate
                draft.raw[box] += amount
                draft.sources.append(
                    {
                        "type": "bill_payment",
                        "id": str(payment.public_id),
                        "bill": bill.number or str(bill.public_id),
                        "date": payment.date.isoformat(),
                        "box": box,
                        "amount": box_catalogue.as_text(amount),
                    }
                )
        return [d for d in drafts.values() if d.boxes]


@transaction.atomic
def build_t4a_slips(slip_year: SlipYear, user: Any = None) -> BuildResult:
    """Write the T4A slips of an open slip year from ``collect`` (module docstring)."""
    if slip_year.status != SlipYearStatus.OPEN:
        raise YearendError.on(
            "status",
            _("Slips can be rebuilt only while the year is open. Use an amendment instead."),
            "yearend.slip_year.locked",
        )
    organisation = slip_year.organisation
    drafts = collect(organisation, slip_year.tax_year)
    created = updated = removed = 0
    slips: list[Slip] = []
    with org_context(organisation):
        current = {
            slip.holder_key: slip
            for slip in Slip.objects.select_for_update().filter(
                slip_year=slip_year,
                slip_type=SlipType.T4A,
                is_current=True,
                deleted_at__isnull=True,
            )
        }
        for draft in drafts:
            slip = current.pop(draft.holder_key, None)
            values = {
                "boxes": {code: box_catalogue.as_text(v) for code, v in draft.boxes.items()},
                "sources": draft.sources,
            }
            if slip is not None and slip.report_type == ReportType.ORIGINAL:
                if slip.boxes != values["boxes"] or slip.sources != values["sources"]:
                    slip.boxes, slip.sources = values["boxes"], values["sources"]
                    slip.save()
                    updated += 1
            else:
                slip = Slip(
                    organisation=organisation,
                    slip_year=slip_year,
                    slip_type=SlipType.T4A,
                    worker=draft.worker,
                    contact=None if draft.worker is not None else draft.contact,
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                    **values,
                )
                slip.save()
                created += 1
            slips.append(slip)
        for stale in current.values():
            stale.is_current = False
            stale.save(update_fields=["is_current", "updated_at"])
            stale.soft_delete()
            removed += 1
    return BuildResult(created, updated, removed, slips)
