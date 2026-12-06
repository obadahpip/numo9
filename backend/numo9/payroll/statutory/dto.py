"""The DTOs of the statutory engine (N-04-T02, ADR-0016) and the rounding helper.

Everything here is a frozen dataclass of plain values (``Decimal`` for money and rates, never
float). ``CalcInput`` is what the formulas read — built from a pay-run line by
``inputs.assemble`` or directly by tests and the CRA fixtures (``CalcInput.from_dict``). The field
names follow CRA T4127 Option 1 where T4127 names the variable (in the comments).

**Stable interface** (ADR-0016): fields are only ever added, with a default.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import types
import typing
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from types import MappingProxyType
from typing import Any

CENT = Decimal("0.01")
ZERO = Decimal("0")
MONTHS_IN_YEAR = 12  # a calendar fact, not a statutory figure


def cents(value: Decimal | int | str) -> Decimal:
    """``value`` rounded to the cent, half up (ADR-0016 rounding policy)."""
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def cents_down(value: Decimal | int | str) -> Decimal:
    """``value`` with the third decimal dropped (T4127: the CPP / QPP basic exemption per pay)."""
    return Decimal(value).quantize(CENT, rounding=ROUND_DOWN)


def floor0(value: Decimal) -> Decimal:
    """``value``, or 0 when negative (T4127: "if the result is negative, use 0")."""
    return value if value > 0 else ZERO


def _frozen(values: Mapping[str, Decimal] | None = None) -> Mapping[str, Decimal]:
    return MappingProxyType(dict(values or {}))


# ---- input -------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RunFlags:
    """What kind of run the line is in (``offcycle.calculation_flags``)."""

    run_type: str = "regular"
    off_cycle: bool = False
    bonus_method: bool = False


@dataclass(frozen=True)
class GrossBases:
    """The line's amounts per base for the pay period (N-03 ``PayRunLine.bases``)."""

    taxable_federal: Decimal = ZERO  # I — taxable remuneration before pre-tax deductions
    taxable_provincial: Decimal = ZERO  # I for the province (Quebec taxable income for QC)
    pensionable: Decimal = ZERO  # PI
    insurable: Decimal = ZERO  # IE
    qpip_insurable: Decimal = ZERO  # QPIP-insurable earnings (Quebec only)
    gross_cash: Decimal = ZERO
    taxable_benefits: Decimal = ZERO
    bonus: Decimal = ZERO  # B — non-periodic payments in the period (bonus method, T17)
    # Bonus method (T17): the worker's regular remuneration per pay, used to annualise when the
    # line holds only the non-periodic payment (an off-cycle bonus run) — I and F of a regular pay.
    regular_taxable: Decimal = ZERO
    regular_taxable_provincial: Decimal = ZERO
    regular_pre_tax: Decimal = ZERO
    regular_pre_tax_provincial: Decimal = ZERO

    @property
    def periodic_taxable(self) -> Decimal:
        """The periodic part of *I*: the taxable remuneration less the non-periodic payment."""
        return self.taxable_federal - self.bonus


@dataclass(frozen=True)
class Deductions:
    """Amounts that reduce taxable income. Per pay unless marked annual."""

    rpp_rrsp: Decimal = ZERO  # F — RPP / RRSP / PRPP contributions deducted at source
    alimony: Decimal = ZERO  # F2 — support payments deducted at source (court order)
    union_dues: Decimal = ZERO  # U1
    rpp_rrsp_provincial: Decimal = ZERO  # F for the provincial calculation
    union_dues_provincial: Decimal = ZERO  # U1 for the provincial calculation
    prescribed_zone: Decimal = ZERO  # HD — annual prescribed-zone deduction (TD1 / TD1-IN)
    authorised: Decimal = ZERO  # F1 — annual deductions authorised by a tax services office
    other_credits: Decimal = ZERO  # K3 base — annual other credits authorised (federal)
    lsvcc: Decimal = ZERO  # LSVCC share acquisitions withheld this pay (federal LCF base)
    extra: Mapping[str, Decimal] = field(default_factory=_frozen)  # jurisdiction-specific


@dataclass(frozen=True)
class ClaimInput:
    """One jurisdiction's TD1 claim on the pay date (M-04 ``td1.claim_for``)."""

    jurisdiction: str = ""
    code: str = "1"  # "0" … "10", "E" (exempt) or "X" (the amount itself)
    tc: Decimal = ZERO  # TC / TCP — the claim amount the formula uses
    total: Decimal = ZERO  # the form's total claim amount
    defaulted: bool = False  # no form on file: the basic personal amount is used
    exempt: bool = False


@dataclass(frozen=True)
class TD1Input:
    federal: ClaimInput = field(default_factory=ClaimInput)
    provincial: ClaimInput = field(default_factory=ClaimInput)
    additional_tax: Decimal = ZERO  # L — extra tax per pay asked on the TD1
    prescribed_zone: bool = False


#: Why a worker doesn't contribute to CPP / QPP on the pay date.
EXEMPT_UNDER_AGE = "under_age"
EXEMPT_OVER_AGE = "over_age"
EXEMPT_ELECTION = "election"  # CPT30 election to stop (65 – 70)
EXEMPT_DISABILITY = "disability"  # receives a CPP / QPP disability pension
EXEMPT_NOT_WITHHELD = "not_withheld"  # N-11 classification: no withholding (contractor)


@dataclass(frozen=True)
class Exemptions:
    """Who withholds what on the pay date (N-11 ``payroll_treatment`` + the worker's status)."""

    withhold_pension: bool = True
    withhold_ei: bool = True
    withhold_tax: bool = True
    pension_exempt_reason: str = ""  # "" = contributes on the pay date
    pensionable_months: int = MONTHS_IN_YEAR  # PM — months pensionable in the tax year
    ei_exempt: bool = False  # e.g. owner with more than 40 % of the voting shares
    tax_exempt_income: Decimal = ZERO  # e.g. Indian Act exempt income (already out of I)

    @property
    def contributes_to_pension(self) -> bool:
        return self.withhold_pension and not self.pension_exempt_reason

    @property
    def pays_ei(self) -> bool:
        return self.withhold_ei and not self.ei_exempt


@dataclass(frozen=True)
class YTD:
    """Year-to-date amounts before this line, per worker, employer and tax year (``ytd``)."""

    tax_year: int = 0
    employer: int | None = None  # the organisation (one employer, one BN)
    payroll_account: str = ""  # the RP account in force on the pay date, for the record
    pensionable: Decimal = ZERO  # PIYTD
    insurable: Decimal = ZERO
    qpip_insurable: Decimal = ZERO
    taxable_federal: Decimal = ZERO
    taxable_provincial: Decimal = ZERO
    cpp: Decimal = ZERO  # D
    cpp2: Decimal = ZERO  # D2
    qpp: Decimal = ZERO
    qpp2: Decimal = ZERO
    ei: Decimal = ZERO  # D1
    qpip: Decimal = ZERO
    cpp_employer: Decimal = ZERO
    cpp2_employer: Decimal = ZERO
    qpp_employer: Decimal = ZERO
    qpp2_employer: Decimal = ZERO
    ei_employer: Decimal = ZERO
    qpip_employer: Decimal = ZERO
    federal_tax: Decimal = ZERO
    provincial_tax: Decimal = ZERO
    non_periodic: Decimal = ZERO  # B1 — non-periodic payments earlier in the year (bonus method)
    f5b: Decimal = ZERO  # F5B YTD — CPP / QPP enhancement deductions on those payments
    lines: int = 0  # how many earlier lines were summed
    pending_lines: int = 0  # … of which on runs not yet posted


@dataclass(frozen=True)
class CalcInput:
    """Everything the formulas of one line read (ADR-0016)."""

    pay_date: dt.date
    province: str
    periods: int  # P
    worker_id: int | None = None
    line_id: int | None = None
    quebec: bool = False
    flags: RunFlags = field(default_factory=RunFlags)
    gross: GrossBases = field(default_factory=GrossBases)
    deductions: Deductions = field(default_factory=Deductions)
    td1: TD1Input = field(default_factory=TD1Input)
    exemptions: Exemptions = field(default_factory=Exemptions)
    ytd: YTD = field(default_factory=YTD)
    ei_employer_multiplier: Decimal | None = None  # None = the edition's; else a reduced rate
    warnings: tuple[str, ...] = ()
    # Bonus method (T17): annual non-periodic amount added to the annual taxable income — federal
    # A (and so the provincial A) and the Quebec I. Set by ``bonus`` only; 0 for a periodic pay.
    non_periodic_annual: Decimal = ZERO
    non_periodic_annual_provincial: Decimal = ZERO

    @property
    def tax_year(self) -> int:
        """The pay date's year — never the work period's (N-01)."""
        return self.pay_date.year

    def as_dict(self) -> dict[str, Any]:
        """JSON-ready (decimals and dates as text)."""
        out: dict[str, Any] = dump(self)
        return out

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CalcInput:
        """The inverse of ``as_dict`` (CRA fixture files, N-04-T21)."""
        return load(cls, data)


# ---- output (N-04-T04) ----------------------------------------------------------------------

#: Item kinds the engine writes (``PayItemKind`` values; kept as text so the DTOs stay pure).
STATUTORY = "statutory"
EMPLOYER = "employer"
FEDERAL_TAX = "federal_tax"
PROVINCIAL_TAX = "provincial_tax"
QUEBEC_TAX = "quebec_tax"


@dataclass(frozen=True)
class Contributions:
    """CPP / CPP2 (or QPP / QPP2), EI and QPIP of the period — employee and employer."""

    plan: str = "CPP"  # "CPP" or "QPP"
    pension: Decimal = ZERO  # C (QC for Quebec)
    pension2: Decimal = ZERO  # C2
    ei: Decimal = ZERO  # EI
    qpip: Decimal = ZERO  # PPIP
    pension_employer: Decimal = ZERO
    pension2_employer: Decimal = ZERO
    ei_employer: Decimal = ZERO
    qpip_employer: Decimal = ZERO
    maxima_reached: tuple[str, ...] = ()  # "cpp", "cpp2", "qpp", "qpp2", "ei", "qpip"

    @property
    def codes(self) -> tuple[str, str]:
        """The item codes of the pension plan: ``("cpp", "cpp2")`` or ``("qpp", "qpp2")``."""
        first = self.plan.lower()
        return first, f"{first}2"


@dataclass(frozen=True)
class FederalTax:
    """The federal income tax of the period (T4127 Option 1, steps 1–5)."""

    a: Decimal = ZERO  # A — annual taxable income
    ni: Decimal = ZERO  # NI — net income for the BPAF (A + HD)
    r: Decimal = ZERO  # R — federal rate of A's bracket
    k: Decimal = ZERO  # K — federal constant of A's bracket
    tc: Decimal = ZERO  # TC — federal claim amount used
    k1: Decimal = ZERO  # K1 — personal credits
    k2: Decimal = ZERO  # K2 — CPP / QPP, EI, QPIP credits
    k3: Decimal = ZERO  # K3 — other authorised credits
    k4: Decimal = ZERO  # K4 — Canada employment credit
    f5a: Decimal = ZERO  # F5A — CPP / QPP enhancement deduction of the period
    f5b: Decimal = ZERO  # F5B — CPP / QPP enhancement deduction on the non-periodic payment
    t3: Decimal = ZERO  # T3 — annual basic federal tax
    lcf: Decimal = ZERO  # LCF — labour-sponsored funds credit
    abatement: Decimal = ZERO  # Quebec abatement (16.5 % of T3)
    t1: Decimal = ZERO  # T1 — annual federal tax payable
    per_period: Decimal = ZERO  # T1 ÷ P, rounded
    additional: Decimal = ZERO  # L — additional tax per pay (TD1)
    bonus_tax: Decimal = ZERO  # bonus method: the part of per_period that is tax on the payment

    @property
    def total(self) -> Decimal:
        """The federal tax item of the period: T1 ÷ P + L."""
        return self.per_period + self.additional


@dataclass(frozen=True)
class ProvincialTax:
    """The provincial / territorial (or Quebec) income tax of the period (T12–T16)."""

    jurisdiction: str = ""
    code: str = PROVINCIAL_TAX  # "provincial_tax", or "quebec_tax" (Revenu Québec)
    t2: Decimal = ZERO  # T2 — annual provincial tax payable (Quebec: annual QC tax)
    per_period: Decimal = ZERO  # T2 ÷ P, rounded
    additional: Decimal = ZERO  # additional provincial tax per pay (TP-1015.3)
    bonus_tax: Decimal = ZERO  # bonus method: the part of per_period that is tax on the payment
    details: Mapping[str, Decimal] = field(default_factory=_frozen)  # T4, V1, V2, S, KP …
    warnings: tuple[str, ...] = ()

    @property
    def total(self) -> Decimal:
        return self.per_period + self.additional


@dataclass(frozen=True)
class CalcResult:
    """The result of one line (``engine.calculate_line``)."""

    inputs: CalcInput
    contributions: Contributions = field(default_factory=Contributions)
    federal: FederalTax = field(default_factory=FederalTax)
    provincial: ProvincialTax = field(default_factory=ProvincialTax)
    trace: Any = None  # trace.Trace
    edition_id: int | None = None
    edition_name: str = ""
    warnings: tuple[str, ...] = ()

    def items(self) -> list[tuple[str, str, Decimal]]:
        """``(kind, code, amount)`` rows the pay-run calculator writes — zero amounts left out.
        Codes are the ones the GL mapping knows (``glmap.STATUTORY_CODES`` / ``EMPLOYER_CODES``)."""
        c = self.contributions
        first, second = c.codes
        rows: list[tuple[str, str, Decimal]] = [
            (STATUTORY, first, c.pension),
            (STATUTORY, second, c.pension2),
            (STATUTORY, "ei", c.ei),
            (STATUTORY, "qpip", c.qpip),
            (STATUTORY, FEDERAL_TAX, self.federal.total),
            (STATUTORY, self.provincial.code, self.provincial.total),
            (EMPLOYER, f"{first}_employer", c.pension_employer),
            (EMPLOYER, f"{second}_employer", c.pension2_employer),
            (EMPLOYER, "ei_employer", c.ei_employer),
            (EMPLOYER, "qpip_employer", c.qpip_employer),
        ]
        return [row for row in rows if row[2] != 0]

    @property
    def employee_total(self) -> Decimal:
        return sum((a for kind, _c, a in self.items() if kind == STATUTORY), ZERO)

    @property
    def employer_total(self) -> Decimal:
        return sum((a for kind, _c, a in self.items() if kind == EMPLOYER), ZERO)

    def as_dict(self) -> dict[str, Any]:
        """JSON-ready: what ``PayRunLine.trace`` stores (the Explain API reads it)."""
        return {
            "edition": {"id": self.edition_id, "name": self.edition_name},
            "inputs": dump(self.inputs),
            "contributions": dump(self.contributions),
            "federal": dump(self.federal),
            "provincial": dump(self.provincial),
            "items": [[kind, code, format(amount, "f")] for kind, code, amount in self.items()],
            "warnings": list(self.warnings),
            "trace": self.trace.to_json() if self.trace is not None else None,
        }


# ---- JSON helpers --------------------------------------------------------------------------------


def dump(value: Any) -> Any:
    """A DTO (or value) as plain JSON values: ``Decimal`` → text, ``date`` → ISO text."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: dump(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): dump(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [dump(v) for v in value]
    return value


def _convert(hint: Any, raw: Any) -> Any:
    if raw is None:
        return None
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        options = [a for a in typing.get_args(hint) if a is not type(None)]
        return _convert(options[0], raw)
    if dataclasses.is_dataclass(hint) and isinstance(hint, type):
        return load(hint, raw)
    if hint is Decimal:
        return Decimal(str(raw))
    if hint is dt.date:
        return raw if isinstance(raw, dt.date) else dt.date.fromisoformat(str(raw))
    if origin is tuple:
        return tuple(raw)
    if origin in (Mapping, dict) or hint is Mapping:
        args = typing.get_args(hint)
        value_hint = args[1] if len(args) == 2 else Any
        return _frozen({str(k): _convert(value_hint, v) for k, v in dict(raw).items()})
    if hint in (int, str, bool):
        return hint(raw)
    return raw


def load[T](cls: type[T], data: Mapping[str, Any]) -> T:
    """Build the dataclass ``cls`` from ``dump`` output; missing keys take the defaults."""
    hints = typing.get_type_hints(cls)
    kwargs: dict[str, Any] = {}
    for f in dataclasses.fields(cls):  # type: ignore[arg-type]
        if f.name in data:
            kwargs[f.name] = _convert(hints[f.name], data[f.name])
    return cls(**kwargs)
