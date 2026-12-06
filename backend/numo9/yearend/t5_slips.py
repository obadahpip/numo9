"""T5 box mapping (N-08-T12): from the T5 worksheet to one T5 slip per recipient.

Per recipient, the year's worksheet payments are added up by kind, then

- **eligible dividends** — box 24 actual amount, box 25 taxable amount = 24 × (1 + gross-up),
  box 26 dividend tax credit = 25 × credit rate;
- **dividends other than eligible dividends** — box 10 actual amount, box 11 taxable amount =
  10 × (1 + gross-up), box 12 dividend tax credit = 11 × credit rate;
- **interest from Canadian sources** — box 13.

Each figure is rounded half-up to the cent (the taxable amount before the credit is computed from
it, as on the printed slip).

**Rates are data**: ``data/t5_dividend_rates.json`` — a year-end-owned, versioned table of the
federal gross-up and dividend tax credit rates per tax year (2024–2026: eligible 38 % /
15.0198 %, other than eligible 15 % / 9.0301 %; status "client to confirm"). They are Income Tax
Act figures, not T4127 payroll-deduction figures, so they are kept out of the N-12 payroll
editions (whose template and figures another deliverable owns); a missing year is named
(``yearend.t5.no_rates``), never guessed.

``build_t5_slips(slip_year)`` writes the slips of an **open** slip year like the T4A builder
(update the current original of a recipient, create new ones, soft-delete slips of recipients with
nothing left); payments without a recipient are not on a slip and are counted in ``unassigned``
(the worksheet shows them as "Fix"). ``details`` keeps the recipient type and the currency (CAD);
``sources`` lists the worksheet payments.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from . import boxes as box_catalogue
from .models import (
    ReportType,
    Slip,
    SlipType,
    SlipYear,
    SlipYearStatus,
    T5IncomeKind,
    T5Payment,
    YearendError,
)

RATES_FILE = Path(__file__).resolve().parent / "data" / "t5_dividend_rates.json"
ZERO = Decimal("0")
ONE = Decimal("1")


@dataclass(frozen=True)
class DividendRates:
    gross_up: Decimal
    credit_rate: Decimal


@cache
def _rate_table() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(RATES_FILE.read_text(encoding="utf-8"))
    return data


def rates_version() -> int:
    return int(_rate_table()["version"])


def dividend_rates(tax_year: int) -> dict[str, DividendRates]:
    """``{"eligible": …, "other": …}`` for the tax year, or ``yearend.t5.no_rates``."""
    year = _rate_table()["years"].get(str(tax_year))
    if year is None:
        raise YearendError.on(
            "tax_year",
            _("There are no dividend gross-up and credit rates for %(year)s yet."),
            "yearend.t5.no_rates",
            year=tax_year,
        )
    return {
        kind: DividendRates(Decimal(year[kind]["gross_up"]), Decimal(year[kind]["credit_rate"]))
        for kind in ("eligible", "other")
    }


def t5_boxes(totals: dict[str, Decimal], tax_year: int) -> dict[str, Decimal]:
    """The T5 boxes of one recipient from its totals by kind (module docstring)."""
    money = box_catalogue.money
    out: dict[str, Decimal] = {}
    rates: dict[str, DividendRates] | None = None
    for kind, actual_box, taxable_box, credit_box, rate_key in (
        (T5IncomeKind.ELIGIBLE_DIVIDEND, "24", "25", "26", "eligible"),
        (T5IncomeKind.OTHER_DIVIDEND, "10", "11", "12", "other"),
    ):
        actual = money(totals.get(kind, ZERO))
        if actual == 0:
            continue
        rates = rates or dividend_rates(tax_year)
        rate = rates[rate_key]
        taxable = money(actual * (ONE + rate.gross_up))
        out[actual_box] = actual
        out[taxable_box] = taxable
        out[credit_box] = money(taxable * rate.credit_rate)
    interest = money(totals.get(T5IncomeKind.INTEREST, ZERO))
    if interest != 0:
        out["13"] = interest
    return dict(sorted(out.items(), key=lambda kv: box_catalogue.box_sort_key(SlipType.T5, kv[0])))


@dataclass(frozen=True)
class T5BuildResult:
    created: int
    updated: int
    removed: int
    unassigned: int
    slips: list[Slip]


@transaction.atomic
def build_t5_slips(slip_year: SlipYear, user: Any = None) -> T5BuildResult:
    if slip_year.status != SlipYearStatus.OPEN:
        raise YearendError.on(
            "status",
            _("Slips can be rebuilt only while the year is open. Use an amendment instead."),
            "yearend.slip_year.locked",
        )
    organisation, year = slip_year.organisation, slip_year.tax_year
    with org_context(organisation):
        payments = list(
            T5Payment.objects.filter(tax_year=year, deleted_at__isnull=True)
            .select_related("recipient")
            .order_by("date", "pk")
        )
        totals: dict[int, dict[str, Decimal]] = defaultdict(lambda: defaultdict(lambda: ZERO))
        sources: dict[int, list[dict[str, Any]]] = defaultdict(list)
        recipients: dict[int, Any] = {}
        unassigned = 0
        for payment in payments:
            if payment.recipient is None or payment.recipient.deleted_at is not None:
                unassigned += 1
                continue
            rid = payment.recipient_id
            recipients[rid] = payment.recipient
            totals[rid][payment.kind] += Decimal(payment.amount)
            sources[rid].append(
                {
                    "type": "t5_payment",
                    "id": str(payment.public_id),
                    "date": payment.date.isoformat(),
                    "kind": payment.kind,
                    "amount": f"{payment.amount:.2f}",
                    "source": payment.source,
                }
            )
        current = {
            slip.recipient_id: slip
            for slip in Slip.objects.select_for_update().filter(
                slip_year=slip_year, slip_type=SlipType.T5, is_current=True, deleted_at__isnull=True
            )
        }
        created = updated = removed = 0
        slips: list[Slip] = []
        for rid, recipient in recipients.items():
            boxes = {
                code: box_catalogue.as_text(v) for code, v in t5_boxes(totals[rid], year).items()
            }
            if not boxes:
                continue
            details = {
                "recipient_type": recipient.recipient_type,
                "currency": "CAD",
                "rates_version": rates_version(),
            }
            slip = current.pop(rid, None)
            if slip is not None and slip.report_type == ReportType.ORIGINAL:
                if (slip.boxes, slip.sources, slip.details) != (boxes, sources[rid], details):
                    slip.boxes, slip.sources, slip.details = boxes, sources[rid], details
                    slip.save()
                    updated += 1
            else:
                slip = Slip(
                    organisation=organisation,
                    slip_year=slip_year,
                    slip_type=SlipType.T5,
                    recipient=recipient,
                    boxes=boxes,
                    details=details,
                    sources=sources[rid],
                    created_by=user if getattr(user, "is_authenticated", False) else None,
                )
                slip.save()
                created += 1
            slips.append(slip)
        for stale in current.values():
            stale.is_current = False
            stale.save(update_fields=["is_current", "updated_at"])
            stale.soft_delete()
            removed += 1
    return T5BuildResult(created, updated, removed, unassigned, slips)
