"""Remittance amounts from posted pay runs (N-07-T05).

**Remittance amount = Σ liability postings of the runs whose pay date is in the period** (N-07
business rule). A run counts once it has its payroll journal (posted, paid — and voided: a voided
run's journal stays in the ledger and its reversal run, posted on the reversal date, carries the
negated amounts, so the two net out in the period they fall in).

The amounts are read from the runs' ``PayRunItem`` rows by the **kind / code convention of N-02**
(``numo9.payroll.glmap``: the same codes that post to the CPP / EI / income tax liability
accounts), so the remittance equals the credit to those control accounts:

==============  ===========  ======================================  ==================
component       kind         codes                                    liability (GL)
==============  ===========  ======================================  ==================
cpp_employee    statutory    ``cpp``                                  CPP payable
cpp2_employee   statutory    ``cpp2``                                 CPP payable
ei_employee     statutory    ``ei``                                   EI payable
income_tax      statutory    ``income_tax``, ``federal_tax``,         Income tax withheld
                             ``provincial_tax``
cpp_employer    employer     ``cpp_employer``                         CPP payable
cpp2_employer   employer     ``cpp2_employer``                        CPP payable
ei_employer     employer     ``ei_employer``                          EI payable
==============  ===========  ======================================  ==================

**Québec (N-07-T06).** QPP / QPP2 / QPIP / Québec income tax and the employer's QPP, QPIP and
Health Services Fund contribution are owed to Revenu Québec, not the CRA. They are kept out of the
CRA remittance (``rq_amount`` on the CRA row says how much, as before) and remitted on a separate
``agency = rq`` remittance of the same period (``AGENCY_COMPONENTS["rq"]``):

==============  ===========  ======================================  ==================
component       kind         codes                                    liability (GL)
==============  ===========  ======================================  ==================
qpp_employee    statutory    ``qpp``                                  QPP payable
qpp2_employee   statutory    ``qpp2``                                 QPP payable
qpip_employee   statutory    ``qpip``                                 QPIP payable
quebec_tax      statutory    ``quebec_tax``                           Québec tax withheld
qpp_employer    employer     ``qpp_employer``                         QPP payable
qpp2_employer   employer     ``qpp2_employer``                        QPP payable
qpip_employer   employer     ``qpip_employer``                        QPIP payable
hsf             employer     ``HSF_CODES`` (``hsf``)                  EHT payable
==============  ===========  ======================================  ==================

The **Health Services Fund** is data, not code: it is the organisation's N-03 employer
contribution type of code ``hsf`` (formula ``eht``: rate × Québec remuneration over the
exemption, from its ``EmployerContributionRate`` rows for QC — the rate follows the employer's
total payroll, which the organisation enters). When the organisation has no such type, no HSF item
is generated and the component stays 0.00. CNESST premiums are paid to the CNESST, not with the
source deductions: they stay out of both remittances. EI of Québec employees (reduced rate) and
their federal tax stay CRA amounts. Other employer liabilities (EHT, workers' compensation,
vacation accrual) are not source deductions and are ignored.

Revenu Québec remittances follow the periods and due dates of the profile in force (Revenu Québec
assigns remitting frequencies on the same basis — documented assumption until a separate RQ
profile is needed) and use the same profile and RP registration; an RQ row is created only when
the period has Québec amounts (and kept, recalculated, once it exists).

``refresh(organisation, day)`` recomputes (or creates) the CRA remittance — and the Revenu Québec
one — of the period containing ``day`` for the remitter profile in force then, under a row lock,
from scratch, so it is safe to call again; ``refresh_for_run(run)`` is called when a run is
posted, paid, voided or reversed (a ``post_save`` signal, on commit). No profile for the pay date
→ no remittance (the screens ask to set the remitter type). A recalculation that changes the
amount of a remittance already (partly) paid sets ``recalculated_after_payment`` and is audited
(``remittances.remittance.recalculated``).
"""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from numo9.tenancy.context import org_context

from .models import AGENCY_FIELDS, COMPONENT_FIELDS, Agency, Remittance
from .profiles import profile_on
from .schedule import period_containing

ZERO = Decimal("0.00")
STATUTORY, EMPLOYER = "statutory", "employer"

#: Employer item codes of the Health Services Fund (an N-03 employer contribution type, data).
HSF_CODES: tuple[str, ...] = ("hsf",)

#: Components of each agency's remittance: field → (item kind, item codes).
AGENCY_COMPONENTS: dict[str, dict[str, tuple[str, tuple[str, ...]]]] = {
    Agency.CRA: {
        "cpp_employee": (STATUTORY, ("cpp",)),
        "cpp_employer": (EMPLOYER, ("cpp_employer",)),
        "cpp2_employee": (STATUTORY, ("cpp2",)),
        "cpp2_employer": (EMPLOYER, ("cpp2_employer",)),
        "ei_employee": (STATUTORY, ("ei",)),
        "ei_employer": (EMPLOYER, ("ei_employer",)),
        "income_tax": (STATUTORY, ("income_tax", "federal_tax", "provincial_tax")),
    },
    Agency.RQ: {
        "qpp_employee": (STATUTORY, ("qpp",)),
        "qpp_employer": (EMPLOYER, ("qpp_employer",)),
        "qpp2_employee": (STATUTORY, ("qpp2",)),
        "qpp2_employer": (EMPLOYER, ("qpp2_employer",)),
        "qpip_employee": (STATUTORY, ("qpip",)),
        "qpip_employer": (EMPLOYER, ("qpip_employer",)),
        "quebec_tax": (STATUTORY, ("quebec_tax",)),
        "hsf": (EMPLOYER, HSF_CODES),
    },
}

#: Revenu Québec item codes: summed into the CRA row's ``rq_amount`` (never its amount) — the
#: amount of the RQ remittance of the period.
RQ_CODES: dict[str, tuple[str, ...]] = {
    kind: tuple(c for k, codes in AGENCY_COMPONENTS[Agency.RQ].values() if k == kind for c in codes)
    for kind in (STATUTORY, EMPLOYER)
}


@dataclass
class Figures:
    """What the runs of a period add up to (for one agency)."""

    components: dict[str, Decimal] = field(
        default_factory=lambda: dict.fromkeys(COMPONENT_FIELDS, ZERO)
    )
    rq_amount: Decimal = ZERO
    gross_payroll: Decimal = ZERO
    employee_count: int = 0
    runs: list[Any] = field(default_factory=list)

    @property
    def amount(self) -> Decimal:
        return sum(self.components.values(), ZERO)


def contributing_runs(organisation: Any, start: dt.date, end: dt.date) -> Any:
    """Runs with a payroll journal whose pay date is in ``start … end``, oldest first."""
    from numo9.payroll.models import PayRun

    with org_context(organisation):
        return (
            PayRun.objects.filter(
                deleted_at__isnull=True,
                journal__isnull=False,
                pay_date__gte=start,
                pay_date__lte=end,
            )
            .select_related("journal")
            .order_by("pay_date", "year", "sequence")
        )


def _employee_count(runs: list[Any]) -> int:
    """Employees paid in the last pay period of the remitting period (PD7A): the distinct
    workers of the latest pay date's regular runs (else of the latest run), reversals and voided
    runs left out."""
    from numo9.payroll.models import PayRunLine, PayRunStatus, PayRunType

    counted = [
        r for r in runs if r.run_type != PayRunType.REVERSAL and r.status != PayRunStatus.VOIDED
    ]
    if not counted:
        return 0
    regular = [r for r in counted if r.run_type == PayRunType.REGULAR] or counted
    last = max(r.pay_date for r in regular)
    ids = [r.pk for r in regular if r.pay_date == last]
    return PayRunLine.objects.filter(run_id__in=ids).values("worker_id").distinct().count()


def figures(organisation: Any, start: dt.date, end: dt.date, agency: str = Agency.CRA) -> Figures:
    """Sum the period's runs (module docstring table)."""
    from numo9.payroll.models import PayRunItem, PayRunLine

    out = Figures(components=dict.fromkeys(AGENCY_FIELDS[agency], ZERO))
    with org_context(organisation):
        runs = list(contributing_runs(organisation, start, end))
        out.runs = runs
        if not runs:
            return out
        ids = [r.pk for r in runs]
        sums: dict[tuple[str, str], Decimal] = defaultdict(lambda: ZERO)
        for kind, code, total in (
            PayRunItem.objects.filter(line__run_id__in=ids, kind__in=(STATUTORY, EMPLOYER))
            .values_list("kind", "code")
            .annotate(total=Sum("amount"))
        ):
            sums[(kind, code)] += Decimal(total or ZERO)
        for name, (kind, codes) in AGENCY_COMPONENTS[agency].items():
            out.components[name] = sum((sums[(kind, code)] for code in codes), ZERO)
        out.rq_amount = sum(
            (sums[(kind, code)] for kind, codes in RQ_CODES.items() for code in codes), ZERO
        )
        lines = PayRunLine.objects.filter(run_id__in=ids).aggregate(
            gross=Sum("gross"), benefits=Sum("benefits")
        )
        out.gross_payroll = Decimal(lines["gross"] or ZERO) + Decimal(lines["benefits"] or ZERO)
        out.employee_count = _employee_count(runs)
    return out


def _locked(
    organisation: Any, registration: Any, start: dt.date, agency: str = Agency.CRA
) -> Remittance | None:
    found: Remittance | None = (
        Remittance.objects.select_for_update()
        .filter(
            agency=agency,
            registration=registration,
            period_start=start,
            deleted_at__isnull=True,
        )
        .first()
    )
    return found


def _row(
    organisation: Any, profile: Any, period: Any, agency: str, *, create: bool
) -> Remittance | None:
    """The locked remittance of the agency for the period (created when asked and missing)."""
    remittance = _locked(organisation, profile.registration, period.start, agency)
    if remittance is not None or not create:
        return remittance
    try:
        with transaction.atomic():
            Remittance(
                organisation=organisation,
                profile=profile,
                registration=profile.registration,
                agency=agency,
                remitter_type=profile.remitter_type,
                period_start=period.start,
                period_end=period.end,
                nominal_due_date=period.nominal_due,
                due_date=period.due_date,
                holidays_checked=period.holidays_checked,
            ).save()
    except IntegrityError:  # created by a concurrent refresh: take its row
        pass
    remittance = _locked(organisation, profile.registration, period.start, agency)
    if remittance is None:  # pragma: no cover - the row exists now, ours or theirs
        raise RuntimeError("remittance row missing after create")
    return remittance


def _apply(remittance: Remittance, found: Figures, user: Any) -> Remittance:
    """Write the figures on the locked row, flag / audit a change after payment, run hooks."""
    from numo9.audit.service import record

    before = Decimal(remittance.amount)
    for name, value in found.components.items():
        setattr(remittance, name, value)
    remittance.amount = found.amount
    if remittance.agency == Agency.CRA:
        remittance.rq_amount = found.rq_amount
    remittance.gross_payroll = found.gross_payroll
    remittance.employee_count = found.employee_count
    remittance.run_count = len(found.runs)
    remittance.calculated_at = timezone.now()
    changed_after_payment = Decimal(remittance.paid_amount) > 0 and found.amount != before
    if changed_after_payment:
        remittance.recalculated_after_payment = True
    remittance.save()
    if changed_after_payment:
        record(
            "remittances.remittance.recalculated",
            obj=remittance,
            changes={"amount": [f"{before:.2f}", f"{found.amount:.2f}"]},
            meta={
                "paid": f"{Decimal(remittance.paid_amount):.2f}",
                "runs": [r.number for r in found.runs],
                "agency": remittance.agency,
            },
            actor=user if getattr(user, "is_authenticated", False) else None,
        )
    _after_refresh(remittance)
    return remittance


def refresh(organisation: Any, day: dt.date, *, user: Any = None) -> Remittance | None:
    """Recompute (or create) the CRA remittance of the period containing ``day`` — and its
    Revenu Québec remittance when the period has Québec amounts (docstring); returns the CRA
    one."""
    profile = profile_on(organisation, day)
    if profile is None:
        return None
    period = period_containing(profile.remitter_type, day)
    with org_context(organisation), transaction.atomic():
        remittance = _row(organisation, profile, period, Agency.CRA, create=True)
        if remittance is None:  # pragma: no cover - created when missing
            raise RuntimeError("remittance row missing after create")
        found = figures(organisation, remittance.period_start, remittance.period_end)
        _apply(remittance, found, user)
        rq = _row(organisation, profile, period, Agency.RQ, create=bool(found.rq_amount))
        if rq is not None:
            _apply(rq, figures(organisation, rq.period_start, rq.period_end, Agency.RQ), user)
        return remittance


def rq_remittance(remittance: Remittance) -> Remittance | None:
    """The Revenu Québec remittance of a CRA remittance's period (None: no Québec amounts)."""
    with org_context(remittance.organisation):
        found: Remittance | None = Remittance.objects.filter(
            agency=Agency.RQ,
            registration_id=remittance.registration_id,
            period_start=remittance.period_start,
            deleted_at__isnull=True,
        ).first()
        return found


#: Called with each refreshed remittance inside the transaction (status machine, events — T08,
#: T11).
AFTER_REFRESH: list[Any] = []


def _after_refresh(remittance: Remittance) -> None:
    for hook in AFTER_REFRESH:
        hook(remittance)


def refresh_for_run(run: Any) -> Remittance | None:
    return refresh(run.organisation, run.pay_date)


def refresh_all(organisation: Any) -> int:
    """Recompute every period that has posted runs (repair; returns how many)."""
    from numo9.payroll.models import PayRun

    with org_context(organisation):
        days = sorted(
            set(
                PayRun.objects.filter(deleted_at__isnull=True, journal__isnull=False).values_list(
                    "pay_date", flat=True
                )
            )
        )
    done: set[int] = set()
    for day in days:
        remittance = refresh(organisation, day)
        if remittance is not None:
            done.add(remittance.pk)
    return len(done)


def on_run_saved(sender: Any, instance: Any, **kwargs: Any) -> None:
    """``post_save`` of ``PayRun``: a run with its journal refreshes its period once the
    transaction commits (posting, paid, voided, the reversal run)."""
    if instance.journal_id is None or instance.deleted_at is not None:
        return
    run_id, organisation = instance.pk, instance.organisation

    def later() -> None:
        from numo9.payroll.models import PayRun

        with org_context(organisation):
            run = PayRun.objects.filter(pk=run_id).first()
        if run is not None:
            refresh_for_run(run)

    transaction.on_commit(later)
