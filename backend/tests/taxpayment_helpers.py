"""Shared helpers of the tax-payment tests (G-09)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

D = dt.date


def obligation(org: Organisation, **fields: Any) -> Any:
    """A GST/HST obligation of 1,234.56 for Q3 2026 (fields override)."""
    from numo9.taxpayments.models import TaxObligation

    values: dict[str, Any] = {
        "organisation": org,
        "kind": "gst_hst",
        "agency": "cra",
        "program_account": "123456782RT0001",
        "label": "GST/HST — 2026-07-01 to 2026-09-30",
        "period_start": D(2026, 7, 1),
        "period_end": D(2026, 9, 30),
        "due_date": D(2026, 10, 31),
        "amount_due": Decimal("1234.56"),
        "source_type": "test",
        "natural_key": "gst_hst:test-q3",
    }
    values.update(fields)
    with org_context(org):
        row = TaxObligation(**values)
        row.save()
        return row


def registration(org: Organisation, kind: str = "rt", frequency: str = "quarterly") -> Any:
    """The organisation's RT (or QST) registration from 1 Jan 2026 with its filing periods."""
    from numo9.tax.registrations import create_registration

    number = "123456782RT0001" if kind == "rt" else "1234567890TQ0001"
    return create_registration(
        org, type=kind, number=number, effective_from=D(2026, 1, 1), frequency=frequency
    )


def period(registration: Any, day: dt.date) -> Any:
    from numo9.tax.models import FilingPeriod

    with org_context(registration.organisation):
        return FilingPeriod.objects.get(registration=registration, start__lte=day, end__gte=day)


def tax_return(period: Any, lines: dict[str, str], status: str = "draft", **fields: Any) -> Any:
    """A return of ``period`` holding ``lines`` (text amounts) in ``status``."""
    from numo9.tax.models import TaxReturn

    values: dict[str, Any] = {"lines": lines, "status": status}
    if status == "filed":
        values.setdefault("filed_on", period.end + dt.timedelta(days=20))
        values.setdefault("confirmation_no", "GH-2026-0001")
    values.update(fields)
    with org_context(period.organisation):
        row = TaxReturn(
            organisation=period.organisation,
            registration=period.registration,
            period=period,
            **values,
        )
        row.save()
        return row


def confirmed_computation(
    org: Organisation,
    tax_year: int = 2026,
    *,
    total_tax: str = "12000.00",
    schedule: list[tuple[str, str]] | None = None,
    due_date: str = "2027-03-31",
) -> Any:
    """A G-08 computation of ``tax_year`` with a confirmed version whose steps hold the balance
    and the next year's instalment schedule (quarterly 3,000.00 by default)."""
    from django.utils import timezone

    from numo9.corptax.models import TaxComputation, TaxComputationVersion

    plan = schedule or [
        (f"{tax_year + 1}-03-31", "3000.00"),
        (f"{tax_year + 1}-06-30", "3000.00"),
        (f"{tax_year + 1}-09-30", "3000.00"),
        (f"{tax_year + 1}-12-31", "3000.00"),
    ]
    steps = {
        "balance": {
            "federal": "9000.00",
            "provincial": "3000.00",
            "total_tax": total_tax,
            "due_date": due_date,
        },
        "instalments": {
            "required": True,
            "frequency": "quarterly",
            "schedule": [{"due_date": d, "amount": a} for d, a in plan],
        },
    }
    with org_context(org):
        computation = TaxComputation(
            organisation=org,
            tax_year=tax_year,
            year_start=D(tax_year, 1, 1),
            year_end=D(tax_year, 12, 31),
        )
        computation.save()
        version = TaxComputationVersion(
            organisation=org,
            computation=computation,
            number=1,
            status="confirmed",
            steps=steps,
            total_tax=Decimal(total_tax),
            ledger_version="test",
            confirmed_at=timezone.now(),
        )
        version.save()
        computation.confirmed_version = version
        computation.save()
        return computation


def payment(obl: Any, **fields: Any) -> Any:
    """A tax payment of the obligation's balance, initiated through the stub provider."""
    from numo9.taxpayments.models import TaxPayment

    values: dict[str, Any] = {
        "organisation": obl.organisation,
        "obligation": obl,
        "amount": obl.balance,
        "route": "provider",
        "provider_key": "stub",
        "status": "initiated",
        "idempotency_key": f"{obl.organisation.public_id}:{obl.public_id}:"
        f"{int(obl.balance * 100)}:{fields.pop('attempt_no', 1)}",
    }
    values.update(fields)
    with org_context(obl.organisation):
        row = TaxPayment(**values)
        row.save()
        return row
