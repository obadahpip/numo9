"""PD7A-style summary of a remittance (N-07-T07).

``pd7a(remittance)`` → what the CRA's PD7A remittance voucher asks for and what the screen's
summary card shows (wireframe N-07.2):

- the RP account, the remitter type, the period, the due date (before / after the business-day
  roll, ``holidays_checked``) and the status;
- **gross payroll** in the period (earnings + taxable benefits of its runs) and the **number of
  employees in the last pay period**;
- the amount **by component** — CPP, CPP2 and EI with the employee and employer shares, income tax
  (federal + provincial, employee only) — and the **remittance amount** (their sum = Σ liability
  postings, N-07-T05), paid so far and the balance;
- the Québec amounts of the period owed to Revenu Québec (``rq_amount``) with a note: they are not
  part of this remittance — they are on the period's Revenu Québec remittance (``rq_remittance``:
  its id); a Revenu Québec remittance (N-07-T06) lists its own components instead — QPP, QPP2 and
  QPIP with the employee and employer shares, Québec income tax (employee) and the Health Services
  Fund (employer only);
- ``recalculated_after_payment`` and the runs of the period, each with its own share of the
  amount (reversals negative; off-cycle runs flagged).

Amounts are strings with two decimals (``"1541.90"``), as everywhere in the API.

``remitted_for_year(organisation, tax_year)`` (N-08-T08) — the T4 Summary's line 82 "remittances
made": what was paid against the CRA remittances of the tax year's remitting periods (Revenu Québec
remittances left out); None when the year has no CRA remittance (the Summary then shows "not
available yet"). Registered as ``numo9.yearend.summaries.REMITTANCE_PROVIDERS["t4"]``.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

from django.db.models import Sum
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .aggregation import AGENCY_COMPONENTS, contributing_runs
from .models import Agency, Remittance, RemittanceStatus, RemitterType

ZERO = Decimal("0.00")

#: PD7A component rows: key, label, employee field (None: employer only), employer field (None:
#: employee only).
ROWS: tuple[tuple[str, str, str | None, str | None], ...] = (
    ("cpp", "CPP", "cpp_employee", "cpp_employer"),
    ("cpp2", "CPP2", "cpp2_employee", "cpp2_employer"),
    ("ei", "EI", "ei_employee", "ei_employer"),
    ("income_tax", "Income tax (federal + provincial)", "income_tax", None),
)
#: The rows of a Revenu Québec remittance (N-07-T06).
RQ_ROWS: tuple[tuple[str, str, str | None, str | None], ...] = (
    ("qpp", "QPP", "qpp_employee", "qpp_employer"),
    ("qpp2", "QPP2", "qpp2_employee", "qpp2_employer"),
    ("qpip", "QPIP", "qpip_employee", "qpip_employer"),
    ("quebec_tax", "Québec income tax", "quebec_tax", None),
    ("hsf", "Health Services Fund", None, "hsf"),
)
ROWS_BY_AGENCY: dict[str, tuple[tuple[str, str, str | None, str | None], ...]] = {
    Agency.CRA: ROWS,
    Agency.RQ: RQ_ROWS,
}


def money(value: Any) -> str:
    return f"{Decimal(value):.2f}"


def _labels() -> dict[str, str]:
    return {
        "cpp": _("CPP"),
        "cpp2": _("CPP2"),
        "ei": _("EI"),
        "income_tax": _("Income tax (federal + provincial)"),
        "qpp": _("QPP"),
        "qpp2": _("QPP2"),
        "qpip": _("QPIP"),
        "quebec_tax": _("Québec income tax"),
        "hsf": _("Health Services Fund"),
    }


def components(remittance: Remittance) -> list[dict[str, Any]]:
    labels = _labels()
    rows: list[dict[str, Any]] = []
    for key, _label, employee, employer in ROWS_BY_AGENCY[remittance.agency]:
        mine = Decimal(getattr(remittance, employee)) if employee else None
        theirs = Decimal(getattr(remittance, employer)) if employer else None
        rows.append(
            {
                "key": key,
                "label": labels[key],
                "employee": None if mine is None else money(mine),
                "employer": None if theirs is None else money(theirs),
                "total": money((mine or ZERO) + (theirs or ZERO)),
            }
        )
    return rows


def run_shares(remittance: Remittance) -> list[dict[str, Any]]:
    """The period's runs, each with its share of the remittance's amount (its agency's)."""
    from numo9.payroll.models import OFF_CYCLE_TYPES, PayRunItem, PayRunType

    organisation = remittance.organisation
    wanted = {
        (kind, code)
        for kind, codes in AGENCY_COMPONENTS[remittance.agency].values()
        for code in codes
    }
    with org_context(organisation):
        runs = list(contributing_runs(organisation, remittance.period_start, remittance.period_end))
        shares: dict[int, Decimal] = defaultdict(lambda: ZERO)
        for run_id, kind, code, total in (
            PayRunItem.objects.filter(line__run_id__in=[r.pk for r in runs])
            .values_list("line__run_id", "kind", "code")
            .annotate(total=Sum("amount"))
        ):
            if (kind, code) in wanted:
                shares[run_id] += Decimal(total or ZERO)
    return [
        {
            "id": str(run.public_id),
            "number": run.number,
            "run_type": run.run_type,
            "status": run.status,
            "pay_date": run.pay_date.isoformat(),
            "off_cycle": run.run_type in OFF_CYCLE_TYPES,
            "reversal": run.run_type == PayRunType.REVERSAL,
            "amount": money(shares[run.pk]),
        }
        for run in runs
    ]


def pd7a(remittance: Remittance) -> dict[str, Any]:
    """The PD7A-style summary (module docstring)."""
    from .aggregation import rq_remittance

    registration = remittance.registration
    cra = remittance.agency == Agency.CRA
    rq = Decimal(remittance.rq_amount) if cra else ZERO
    rq_row = rq_remittance(remittance) if cra and rq else None
    return {
        "id": str(remittance.public_id),
        "agency": remittance.agency,
        "rp_account": registration.display_number,
        "remitter_type": remittance.remitter_type,
        "remitter_type_label": str(RemitterType(remittance.remitter_type).label),
        "period_start": remittance.period_start.isoformat(),
        "period_end": remittance.period_end.isoformat(),
        "nominal_due_date": remittance.nominal_due_date.isoformat(),
        "due_date": remittance.due_date.isoformat(),
        "rolled": remittance.due_date != remittance.nominal_due_date,
        "holidays_checked": remittance.holidays_checked,
        "status": remittance.status,
        "status_label": str(RemittanceStatus(remittance.status).label),
        "gross_payroll": money(remittance.gross_payroll),
        "employee_count": remittance.employee_count,
        "run_count": remittance.run_count,
        "components": components(remittance),
        "amount": money(remittance.amount),
        "paid_amount": money(remittance.paid_amount),
        "balance": money(remittance.balance),
        "agency_label": str(Agency(remittance.agency).label),
        "rq_amount": money(rq),
        "rq_note": (
            _(
                "Québec amounts (QPP, QPIP, Québec income tax) of %(amount)s are owed to Revenu "
                "Québec on a separate remittance; they are not part of this CRA remittance."
            )
            % {"amount": money(rq)}
            if rq
            else ""
        ),
        "rq_remittance": str(rq_row.public_id) if rq_row is not None else None,
        "recalculated_after_payment": remittance.recalculated_after_payment,
        "runs": run_shares(remittance),
    }


def remitted_for_year(organisation: Any, tax_year: int) -> Decimal | None:
    """Paid against the CRA remittances of the tax year's periods (module docstring)."""
    import datetime as dt

    with org_context(organisation):
        rows = Remittance.objects.filter(
            agency=Agency.CRA,
            deleted_at__isnull=True,
            period_start__gte=dt.date(tax_year, 1, 1),
            period_start__lte=dt.date(tax_year, 12, 31),
        )
        if not rows.exists():
            return None
        total = rows.aggregate(total=Sum("paid_amount"))["total"]
    return Decimal(total or ZERO).quantize(Decimal("0.01"))
