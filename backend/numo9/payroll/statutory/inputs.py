"""Input assembly (N-04-T02): a pay-run line → ``CalcInput`` — the only part of the engine that
reads the database (ADR-0016).

``assemble(run, line, constants=…, ytd=…)`` collects:

- **gross by base** from the line's stored N-03 bases (``PayRunLine.bases``, else
  ``benefits.bases_for(line)``): *I* federal and provincial = the taxable bases **plus** the pre-tax
  deductions taken off them (T4127 deducts *F* and *U1* itself), *PI* pensionable, *IE* insurable,
  QPIP-insurable, cash and taxable benefits;
- **deductions per pay**: union dues (*U1*: the line's pre-tax ``union_dues`` deductions) and the
  other pre-tax deductions (*F*: RRSP / RPP), federal and provincial;
- **P** — the run's schedule (``offcycle.calculation_flags``), else the pay schedule of the
  worker's pay record on the pay date (``payroll.calc.no_periods`` when there is neither);
- **TD1** — ``numo9.people.td1.claim_for(worker, pay_date)``: federal and provincial claim code /
  TC (the basic personal amount when no form is on file, warning ``people.td1.missing``),
  additional tax *L*, prescribed zone;
- **exemptions** — ``numo9.people.classification.payroll_treatment`` (what is withheld at all),
  the CPP / QPP age window from the date of birth and the edition's ``cpp_min_age`` /
  ``cpp_max_age`` (``qpp_…`` for Quebec) — pensionable from the month after the minimum birthday
  to the month of the maximum one, *PM* = those months in the tax year — and the worker's
  recorded statutory status (``record_for``);
- **bonus method** (N-04-T17, a run flagged ``bonus_method``) — the line's whole taxable
  remuneration is the non-periodic payment *B*; the worker's regular pay per period it is added
  to comes from ``regular_pay``;
- **YTD** — given by the caller, else the accumulator of N-04-T03 (``ytd.ytd_for`` before this
  run: posted lines plus runs in progress paid earlier).

Seams (no record exists yet in the people data — ADR-0016): ``register_record_source`` supplies a
worker's CPT30 election, CPP disability, EI-exempt status, prescribed-zone deduction (*HD*),
authorised deductions (*F1*), other credits (*K3*), LSVCC shares per pay and exempt income;
``register_ei_rate_source`` an organisation's reduced EI employer multiplier. Without a source
the defaults apply (contributes, insurable, nothing authorised, the edition's multiplier).
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.payroll.constants import PayrollConstants, constants_for
from numo9.payroll.jurisdictions import QUEBEC
from numo9.payroll.models import PayItemKind, PayrollError, PayRun, PayRunLine
from numo9.payroll.runs import PayRunRefused, run_memo

from .dto import (
    EXEMPT_DISABILITY,
    EXEMPT_ELECTION,
    EXEMPT_NOT_WITHHELD,
    EXEMPT_OVER_AGE,
    EXEMPT_UNDER_AGE,
    MONTHS_IN_YEAR,
    YTD,
    ZERO,
    CalcInput,
    ClaimInput,
    Deductions,
    Exemptions,
    GrossBases,
    RunFlags,
    TD1Input,
    cents,
)

UNION_DUES = "union_dues"

# ---- seams -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class StatutoryRecord:
    """A worker's statutory status on a pay date (from a registered source; defaults = none)."""

    pension_election_on: dt.date | None = None  # CPT30 signed: stops the month after
    pension_disability_from: dt.date | None = None  # CPP / QPP disability pension from
    ei_exempt: bool = False
    prescribed_zone_deduction: Decimal = ZERO  # HD, annual
    authorised_deductions: Decimal = ZERO  # F1, annual
    other_credits: Decimal = ZERO  # K3 base, annual
    lsvcc: Decimal = ZERO  # LCF base: LSVCC shares withheld per pay
    tax_exempt_income: Decimal = ZERO


RecordSource = Callable[[Any, dt.date], StatutoryRecord | None]
EIRateSource = Callable[[Any, dt.date], Decimal | None]
_RECORD_SOURCES: list[RecordSource] = []
_EI_RATE_SOURCES: list[EIRateSource] = []


def register_record_source(source: RecordSource) -> None:
    """Add where a worker's statutory status comes from (first answer wins)."""
    if source not in _RECORD_SOURCES:
        _RECORD_SOURCES.append(source)


def unregister_record_source(source: RecordSource) -> None:
    if source in _RECORD_SOURCES:
        _RECORD_SOURCES.remove(source)


def register_ei_rate_source(source: EIRateSource) -> None:
    """Add where an organisation's reduced EI employer multiplier comes from."""
    if source not in _EI_RATE_SOURCES:
        _EI_RATE_SOURCES.append(source)


def unregister_ei_rate_source(source: EIRateSource) -> None:
    if source in _EI_RATE_SOURCES:
        _EI_RATE_SOURCES.remove(source)


def record_for(worker: Any, pay_date: dt.date) -> StatutoryRecord:
    for source in list(_RECORD_SOURCES):
        found = source(worker, pay_date)
        if found is not None:
            return found
    return StatutoryRecord()


def ei_multiplier_for(organisation: Any, pay_date: dt.date) -> Decimal | None:
    for source in list(_EI_RATE_SOURCES):
        found = source(organisation, pay_date)
        if found is not None:
            return Decimal(found)
    return None


# ---- pieces ------------------------------------------------------------------------------------


def _d(value: Any) -> Decimal:
    return Decimal(str(value)) if value not in (None, "") else ZERO


def stored_bases(line: PayRunLine) -> Mapping[str, Any]:
    """The line's N-03 bases: as stored at calculation, else worked out from its items."""
    if line.bases:
        return dict(line.bases)
    from numo9.payroll.benefits import bases_for

    return bases_for(line).as_dict()


def gross_from(bases: Mapping[str, Any]) -> GrossBases:
    return GrossBases(
        taxable_federal=_d(bases.get("taxable_federal")) + _d(bases.get("pre_tax_federal")),
        taxable_provincial=_d(bases.get("taxable_provincial"))
        + _d(bases.get("pre_tax_provincial")),
        pensionable=_d(bases.get("pensionable")),
        insurable=_d(bases.get("insurable")),
        qpip_insurable=_d(bases.get("qpip_insurable")),
        gross_cash=_d(bases.get("gross_cash")),
        taxable_benefits=_d(bases.get("taxable_benefits")),
    )


def union_dues(line: PayRunLine, quebec: bool) -> tuple[Decimal, Decimal]:
    """(federal, provincial) pre-tax union dues of the line — T4127 *U1*."""
    from numo9.payroll.benefits import _types_by_code
    from numo9.payroll.treatment import treatment_of

    deductions = list(line.items.filter(kind=PayItemKind.DEDUCTION).select_related("item_type"))
    federal = provincial = ZERO
    if not deductions:
        return federal, provincial
    by_code = _types_by_code(line)
    for item in deductions:
        type_code = item.item_type.code if item.item_type is not None else ""
        if UNION_DUES not in (item.code, type_code):
            continue
        t = treatment_of(item, by_code)
        if not t.is_pre_tax:
            continue
        amount = Decimal(item.amount)
        if t.taxable_federal:
            federal += amount
        if t.taxable_quebec if quebec else t.taxable_provincial:
            provincial += amount
    return federal, provincial


def deductions_from(
    bases: Mapping[str, Any], dues: tuple[Decimal, Decimal], record: StatutoryRecord
) -> Deductions:
    federal_dues, provincial_dues = dues
    return Deductions(
        rpp_rrsp=max(ZERO, _d(bases.get("pre_tax_federal")) - federal_dues),
        union_dues=federal_dues,
        rpp_rrsp_provincial=max(ZERO, _d(bases.get("pre_tax_provincial")) - provincial_dues),
        union_dues_provincial=provincial_dues,
        prescribed_zone=record.prescribed_zone_deduction,
        authorised=record.authorised_deductions,
        other_credits=record.other_credits,
        lsvcc=record.lsvcc,
    )


def regular_pay(run: PayRun, line: PayRunLine, periods: int) -> tuple[dict[str, Decimal], str]:
    """Bonus method (N-04-T17): the worker's regular remuneration per pay, which the
    non-periodic payment is added to — ``(fields of GrossBases, warning)``:

    - the latest **regular** run line of the worker in the tax year (posted or in progress,
      before this run): its taxable bases and pre-tax deductions;
    - else the worker's pay record on the pay date: annual salary ÷ *P*, or hours per period ×
      hourly rate (``payroll.calc.bonus_regular_estimate``);
    - else nothing (``payroll.calc.bonus_no_regular_pay``: the payment is taxed as the year's
      only income).
    """
    from numo9.payroll.models import PayBasis, PayRunType
    from numo9.payroll.population import pay_on

    from .ytd import earlier_lines

    found = (
        earlier_lines(line.worker, run.organisation, run.pay_date, before=run)
        .filter(run__run_type=PayRunType.REGULAR)
        .order_by("-run__pay_date", "-run_id")
        .first()
    )
    if found is not None:
        bases = stored_bases(found)
        return {
            "regular_taxable": _d(bases.get("taxable_federal")) + _d(bases.get("pre_tax_federal")),
            "regular_taxable_provincial": _d(bases.get("taxable_provincial"))
            + _d(bases.get("pre_tax_provincial")),
            "regular_pre_tax": _d(bases.get("pre_tax_federal")),
            "regular_pre_tax_provincial": _d(bases.get("pre_tax_provincial")),
        }, ""
    pay = pay_on(line.worker, None, run.pay_date)
    if pay is None:
        return {}, "payroll.calc.bonus_no_regular_pay"
    if pay.pay_basis == PayBasis.SALARY:
        amount = _d(pay.annual_salary) / Decimal(periods)
    else:
        amount = _d(pay.hours_per_period) * _d(pay.hourly_rate)
    amount = cents(amount)
    return {"regular_taxable": amount, "regular_taxable_provincial": amount}, (
        "payroll.calc.bonus_regular_estimate"
    )


def periods_for(run: PayRun, line: PayRunLine) -> int:
    """T4127 *P*: the run's schedule, else the worker's pay schedule on the pay date."""
    from numo9.payroll.offcycle import calculation_flags
    from numo9.payroll.population import pay_on

    periods = calculation_flags(run).get("periods_per_year")
    if not periods:
        pay = pay_on(line.worker, None, run.pay_date)
        periods = pay.schedule.periods_per_year if pay is not None else None
    if not periods:
        raise PayRunRefused(
            _(
                "%(worker)s has no pay schedule on %(date)s: income tax is annualised with the "
                "pay periods a year. Give the run or the worker's pay a schedule."
            ),
            code="payroll.calc.no_periods",
            params={"worker": str(line.worker), "date": run.pay_date.isoformat()},
        )
    return int(periods)


def td1_from(found: Any) -> TD1Input:
    """``TD1Input`` from ``td1.claim_for``'s ``TD1ForPay``."""

    def claim(c: Any) -> ClaimInput:
        return ClaimInput(
            jurisdiction=c.jurisdiction,
            code=c.code,
            tc=Decimal(c.tc),
            total=Decimal(c.total_claim_amount),
            defaulted=c.defaulted,
            exempt=c.exempt,
        )

    return TD1Input(
        federal=claim(found.federal),
        provincial=claim(found.provincial),
        additional_tax=Decimal(found.additional_tax),
        prescribed_zone=found.prescribed_zone,
    )


def _month_after(day: dt.date) -> dt.date:
    """The first day of the month after ``day``'s month."""
    return dt.date(day.year + (day.month == MONTHS_IN_YEAR), day.month % MONTHS_IN_YEAR + 1, 1)


def _birthday(born: dt.date, age: int) -> dt.date:
    try:
        return born.replace(year=born.year + age)
    except ValueError:  # 29 February in a common year: the 28th
        return born.replace(year=born.year + age, day=28)


def _age_limit(constants: PayrollConstants, name: str) -> int:
    value = constants.federal_misc.get(name)
    if value is None:
        raise PayrollError.on(
            "edition",
            _("%(edition)s has no %(figure)s.")
            % {"edition": constants.edition_name, "figure": name},
            "payroll.constants.missing",
        )
    return int(value)


def pension_window(
    born: dt.date | None, record: StatutoryRecord, constants: PayrollConstants
) -> tuple[dt.date | None, dt.date | None, str]:
    """``(start, end, reason)`` — the pensionable window is ``[start, end)``; ``reason`` is
    why the worker stops contributing at ``end``. Empty bounds are open."""
    plan = "qpp" if constants.quebec else "cpp"
    start: dt.date | None = None
    ends: list[tuple[dt.date, str]] = []
    if born is not None:
        start = _month_after(_birthday(born, _age_limit(constants, f"{plan}_min_age")))
        max_age = constants.federal_misc.get(f"{plan}_max_age")
        if max_age is not None:
            ends.append((_month_after(_birthday(born, int(max_age))), EXEMPT_OVER_AGE))
    if record.pension_election_on is not None:
        ends.append((_month_after(record.pension_election_on), EXEMPT_ELECTION))
    if record.pension_disability_from is not None:
        ends.append((_month_after(record.pension_disability_from), EXEMPT_DISABILITY))
    if not ends:
        return start, None, ""
    end, reason = min(ends)
    return start, end, reason


def pension_status(
    born: dt.date | None, record: StatutoryRecord, constants: PayrollConstants, pay_date: dt.date
) -> tuple[str, int]:
    """``(exempt reason, PM)`` on the pay date: ``""`` when the worker contributes; *PM* = the
    months of the pay date's year inside the pensionable window."""
    start, end, reason = pension_window(born, record, constants)
    year = pay_date.year
    months = 0
    for month in range(1, MONTHS_IN_YEAR + 1):
        first = dt.date(year, month, 1)
        if (start is None or first >= start) and (end is None or first < end):
            months += 1
    if start is not None and pay_date < start:
        return EXEMPT_UNDER_AGE, months
    if end is not None and pay_date >= end:
        return reason, months
    return "", months


def exemptions_for(
    worker: Any, pay_date: dt.date, constants: PayrollConstants, record: StatutoryRecord
) -> Exemptions:
    from numo9.people.classification import payroll_treatment

    treatment = payroll_treatment(worker, pay_date)
    reason, months = pension_status(
        getattr(worker, "date_of_birth", None), record, constants, pay_date
    )
    if not treatment.withhold_cpp_qpp:
        reason = EXEMPT_NOT_WITHHELD
    return Exemptions(
        withhold_pension=treatment.withhold_cpp_qpp,
        withhold_ei=treatment.withhold_ei,
        withhold_tax=treatment.withhold_income_tax,
        pension_exempt_reason=reason,
        pensionable_months=months,
        ei_exempt=record.ei_exempt,
        tax_exempt_income=record.tax_exempt_income,
    )


# ---- per-run memo -------------------------------------------------------------------------------


def run_constants(run: PayRun, province: str) -> PayrollConstants:
    """``constants_for(run.pay_date, province)`` once per run (a refusal is remembered too)."""

    def look_up() -> PayrollConstants | PayrollError:
        try:
            return constants_for(run.pay_date, province)
        except PayrollError as error:
            return error

    found = run_memo(run, ("constants", province), look_up)
    if isinstance(found, PayrollError):
        raise found
    return found


# ---- assembly ----------------------------------------------------------------------------------


def province_of(run: PayRun, line: PayRunLine) -> str:
    if line.province:
        return str(line.province)
    from numo9.people.td1 import province_for_pay

    return province_for_pay(line.worker, run.pay_date)


def assemble(
    run: PayRun,
    line: PayRunLine,
    *,
    constants: PayrollConstants | None = None,
    ytd: YTD | None = None,
) -> CalcInput:
    """The ``CalcInput`` of a line (module docstring). ``PayrollError`` when no edition of the
    pay date's tax year is in force."""
    from numo9.payroll.offcycle import calculation_flags
    from numo9.people.td1 import claim_for

    from .ytd import payroll_account, ytd_for

    pay_date = run.pay_date
    province = province_of(run, line)
    constants = constants or constants_for(pay_date, province)
    quebec = province == QUEBEC
    worker = line.worker
    bases = stored_bases(line)
    record = record_for(worker, pay_date)
    flags = calculation_flags(run)
    td1 = claim_for(worker, pay_date)
    warnings: list[str] = list(bases.get("warnings") or [])
    if td1.td1_missing:
        warnings.append("people.td1.missing")
    if td1.prescribed_zone and not record.prescribed_zone_deduction:
        warnings.append("payroll.calc.prescribed_zone_amount")
    periods = periods_for(run, line)
    gross = gross_from(bases)
    if flags["bonus_method"]:
        # The bonus method (N-04-T17): everything the off-cycle line pays is non-periodic.
        regular, warning = regular_pay(run, line, periods)
        gross = dataclasses.replace(gross, bonus=gross.taxable_federal, **regular)
        if warning:
            warnings.append(warning)
    return CalcInput(
        pay_date=pay_date,
        province=province,
        periods=periods,
        worker_id=int(worker.pk),
        line_id=int(line.pk),
        quebec=quebec,
        flags=RunFlags(
            run_type=str(flags["run_type"]),
            off_cycle=bool(flags["off_cycle"]),
            bonus_method=bool(flags["bonus_method"]),
        ),
        gross=gross,
        deductions=deductions_from(bases, union_dues(line, quebec), record),
        td1=td1_from(td1),
        exemptions=exemptions_for(worker, pay_date, constants, record),
        ytd=ytd
        or ytd_for(
            worker,
            run.organisation,
            pay_date,
            before=run,
            account=run_memo(run, "account", lambda: payroll_account(run.organisation, pay_date)),
        ),
        ei_employer_multiplier=ei_multiplier_for(run.organisation, pay_date),
        warnings=tuple(dict.fromkeys(warnings)),
    )
