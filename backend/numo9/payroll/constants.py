"""Statutory constants of one pay date and jurisdiction (N-01, ADR-0015).

``PayrollConstants`` (N-01-T01) is a frozen value object — every figure a ``Decimal`` — built from
the rows of one payroll edition (N-12) for one province or territory of employment:

- the edition (id, name, tax year, effective date) the figures come from, for the run snapshot
  (N-01-T04) and the "computed with edition X" stamp;
- federal brackets (R, K) and named federal figures (basic personal amount and its phase-out,
  Canada employment amount, Quebec abatement);
- the province's brackets (V, KP), basic personal amount and its other named figures;
- the pension plan — **QPP / QPP2 for Quebec employment, CPP / CPP2 elsewhere** — and EI (the
  Quebec rate and maximum for Quebec employment), QPIP for Quebec only;
- the TD1 claim codes of the federal government and of the province.

Calculations (N-04, N-08, N-13) read these fields, never literals.
"""

from __future__ import annotations

import datetime as dt
import functools
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from types import MappingProxyType
from typing import Any

from django.utils.translation import gettext as _

from .jurisdictions import FEDERAL, PROVINCES, QUEBEC
from .models import (
    ClaimCode,
    FederalBracket,
    MiscConstant,
    PayrollEdition,
    PayrollError,
    ProvincialBracket,
    ProvincialConstant,
    StatutoryConstant,
)
from .parser import canonical


@dataclass(frozen=True)
class Bracket:
    lower: Decimal
    upper: Decimal | None
    rate: Decimal
    constant: Decimal

    def as_dict(self) -> dict[str, str | None]:
        return {
            "lower": _s(self.lower),
            "upper": _s(self.upper),
            "rate": _s(self.rate),
            "constant": _s(self.constant),
        }


@dataclass(frozen=True)
class ClaimCodeRange:
    code: int
    claim_from: Decimal
    claim_to: Decimal | None
    tc: Decimal


@dataclass(frozen=True)
class PensionPlan:
    """CPP + CPP2, or QPP + QPP2."""

    plan: str  # "CPP" or "QPP"
    rate: Decimal
    base_rate: Decimal | None
    ympe: Decimal
    basic_exemption: Decimal
    max_contribution: Decimal
    second_rate: Decimal
    yampe: Decimal
    second_max_contribution: Decimal


@dataclass(frozen=True)
class EmploymentInsurance:
    rate: Decimal
    mie: Decimal
    max_premium: Decimal
    employer_multiplier: Decimal


@dataclass(frozen=True)
class ParentalInsurance:
    """QPIP (Quebec employment only)."""

    employee_rate: Decimal
    employer_rate: Decimal
    max_insurable: Decimal
    max_employee: Decimal
    max_employer: Decimal


def _frozen(values: Mapping[str, Decimal]) -> Mapping[str, Decimal]:
    return MappingProxyType(dict(values))


@dataclass(frozen=True)
class PayrollConstants:
    edition_id: int
    edition_public_id: str
    edition_name: str
    tax_year: int
    effective_from: dt.date
    jurisdiction: str
    quebec: bool
    federal_brackets: tuple[Bracket, ...]
    bpaf_max: Decimal
    bpaf_min: Decimal
    bpaf_phaseout_start: Decimal | None
    bpaf_phaseout_end: Decimal | None
    canada_employment_amount: Decimal
    quebec_abatement: Decimal
    provincial_brackets: tuple[Bracket, ...]
    provincial_bpa: Decimal
    pension: PensionPlan
    ei: EmploymentInsurance
    qpip: ParentalInsurance | None
    provincial: Mapping[str, Decimal] = field(default_factory=lambda: _frozen({}))
    federal_misc: Mapping[str, Decimal] = field(default_factory=lambda: _frozen({}))
    federal_claim_codes: tuple[ClaimCodeRange, ...] = ()
    provincial_claim_codes: tuple[ClaimCodeRange, ...] = ()
    #: The other pension plan of the edition (CPP for Quebec employment, QPP elsewhere): its
    #: rates convert the contributions of a worker who moved into or out of Quebec in the year
    #: (N-04-T20). None when the edition lacks its figures.
    other_pension: PensionPlan | None = None

    @classmethod
    def from_edition(
        cls, edition: PayrollEdition, jurisdiction: str, *, quebec: bool | None = None
    ) -> PayrollConstants:
        """Build the constants of ``jurisdiction`` from the edition's rows."""
        if jurisdiction not in PROVINCES:
            raise PayrollError.on(
                "province",
                _("Choose the province or territory of employment (AB … YT), not %(code)s.")
                % {"code": jurisdiction},
                "payroll.constants.province",
            )
        in_quebec = jurisdiction == QUEBEC if quebec is None else quebec
        stat = {
            (r.plan, r.code): r.value for r in StatutoryConstant.objects.filter(edition=edition)
        }
        misc = {r.code: r.value for r in MiscConstant.objects.filter(edition=edition)}
        provincial = {
            r.code: r.value
            for r in ProvincialConstant.objects.filter(edition=edition, jurisdiction=jurisdiction)
        }

        def need(source: Mapping[Any, Decimal], key: Any, label: str) -> Decimal:
            if key not in source:
                raise PayrollError.on(
                    "edition",
                    _("%(edition)s has no %(figure)s.")
                    % {"edition": edition.name, "figure": label},
                    "payroll.constants.missing",
                )
            return source[key]

        def s(plan: str, code: str) -> Decimal:
            return need(stat, (plan, code), f"{plan} {code}")

        pension_plan, second_plan = ("QPP", "QPP2") if in_quebec else ("CPP", "CPP2")
        pension = PensionPlan(
            plan=pension_plan,
            rate=s(pension_plan, "rate"),
            base_rate=stat.get((pension_plan, "base_rate")),
            ympe=s(pension_plan, "ympe"),
            basic_exemption=s(pension_plan, "basic_exemption"),
            max_contribution=s(pension_plan, "max_contribution"),
            second_rate=s(second_plan, "rate"),
            yampe=s(second_plan, "yampe"),
            second_max_contribution=s(second_plan, "max_contribution"),
        )
        other_plan, other_second = ("CPP", "CPP2") if in_quebec else ("QPP", "QPP2")
        try:
            other_pension: PensionPlan | None = PensionPlan(
                plan=other_plan,
                rate=s(other_plan, "rate"),
                base_rate=stat.get((other_plan, "base_rate")),
                ympe=s(other_plan, "ympe"),
                basic_exemption=s(other_plan, "basic_exemption"),
                max_contribution=s(other_plan, "max_contribution"),
                second_rate=s(other_second, "rate"),
                yampe=s(other_second, "yampe"),
                second_max_contribution=s(other_second, "max_contribution"),
            )
        except PayrollError:
            other_pension = None
        ei_plan = "EI_QC" if in_quebec else "EI"
        ei = EmploymentInsurance(
            rate=s(ei_plan, "rate"),
            mie=s("EI", "mie"),
            max_premium=s(ei_plan, "max_premium"),
            employer_multiplier=s("EI", "employer_multiplier"),
        )
        qpip = (
            ParentalInsurance(
                employee_rate=s("QPIP", "employee_rate"),
                employer_rate=s("QPIP", "employer_rate"),
                max_insurable=s("QPIP", "max_insurable"),
                max_employee=s("QPIP", "max_employee"),
                max_employer=s("QPIP", "max_employer"),
            )
            if in_quebec
            else None
        )
        claims = list(
            ClaimCode.objects.filter(
                edition=edition, jurisdiction__in=(FEDERAL, jurisdiction)
            ).order_by("code")
        )
        return cls(
            edition_id=int(edition.pk),
            edition_public_id=str(edition.public_id),
            edition_name=edition.name,
            tax_year=edition.tax_year,
            effective_from=edition.effective_from,
            jurisdiction=jurisdiction,
            quebec=in_quebec,
            federal_brackets=tuple(
                Bracket(r.lower, r.upper, r.rate, r.constant)
                for r in FederalBracket.objects.filter(edition=edition).order_by("lower")
            ),
            bpaf_max=need(misc, "bpaf_max", "bpaf_max"),
            bpaf_min=need(misc, "bpaf_min", "bpaf_min"),
            bpaf_phaseout_start=misc.get("bpaf_phaseout_start"),
            bpaf_phaseout_end=misc.get("bpaf_phaseout_end"),
            canada_employment_amount=need(misc, "cea", "cea"),
            quebec_abatement=need(misc, "quebec_abatement", "quebec_abatement"),
            provincial_brackets=tuple(
                Bracket(r.lower, r.upper, r.rate, r.constant)
                for r in ProvincialBracket.objects.filter(
                    edition=edition, jurisdiction=jurisdiction
                ).order_by("lower")
            ),
            provincial_bpa=need(provincial, "bpa", f"{jurisdiction} bpa"),
            pension=pension,
            ei=ei,
            qpip=qpip,
            provincial=_frozen(provincial),
            federal_misc=_frozen(misc),
            federal_claim_codes=tuple(
                ClaimCodeRange(c.code, c.claim_from, c.claim_to, c.tc)
                for c in claims
                if c.jurisdiction == FEDERAL
            ),
            provincial_claim_codes=tuple(
                ClaimCodeRange(c.code, c.claim_from, c.claim_to, c.tc)
                for c in claims
                if c.jurisdiction == jurisdiction
            ),
            other_pension=other_pension,
        )

    def as_dict(self) -> dict[str, Any]:
        """JSON-ready form (decimals as text): the API (N-01-T06) and run snapshots (N-01-T04)."""

        def codes(rows: tuple[ClaimCodeRange, ...]) -> list[dict[str, Any]]:
            return [
                {
                    "code": c.code,
                    "claim_from": _s(c.claim_from),
                    "claim_to": _s(c.claim_to),
                    "tc": _s(c.tc),
                }
                for c in rows
            ]

        pension = self.pension
        return {
            "edition": {
                "id": self.edition_public_id,
                "name": self.edition_name,
                "tax_year": self.tax_year,
                "effective_from": self.effective_from.isoformat(),
            },
            "jurisdiction": self.jurisdiction,
            "quebec": self.quebec,
            "federal": {
                "brackets": [b.as_dict() for b in self.federal_brackets],
                "bpaf_max": _s(self.bpaf_max),
                "bpaf_min": _s(self.bpaf_min),
                "bpaf_phaseout_start": _s(self.bpaf_phaseout_start),
                "bpaf_phaseout_end": _s(self.bpaf_phaseout_end),
                "canada_employment_amount": _s(self.canada_employment_amount),
                "quebec_abatement": _s(self.quebec_abatement),
                "claim_codes": codes(self.federal_claim_codes),
            },
            "provincial": {
                "brackets": [b.as_dict() for b in self.provincial_brackets],
                "bpa": _s(self.provincial_bpa),
                "constants": {k: _s(v) for k, v in sorted(self.provincial.items())},
                "claim_codes": codes(self.provincial_claim_codes),
            },
            "pension": {
                "plan": pension.plan,
                "rate": _s(pension.rate),
                "base_rate": _s(pension.base_rate),
                "ympe": _s(pension.ympe),
                "basic_exemption": _s(pension.basic_exemption),
                "max_contribution": _s(pension.max_contribution),
                "second_rate": _s(pension.second_rate),
                "yampe": _s(pension.yampe),
                "second_max_contribution": _s(pension.second_max_contribution),
            },
            "other_pension": None
            if self.other_pension is None
            else {
                "plan": self.other_pension.plan,
                "rate": _s(self.other_pension.rate),
                "second_rate": _s(self.other_pension.second_rate),
            },
            "ei": {
                "rate": _s(self.ei.rate),
                "mie": _s(self.ei.mie),
                "max_premium": _s(self.ei.max_premium),
                "employer_multiplier": _s(self.ei.employer_multiplier),
            },
            "qpip": None
            if self.qpip is None
            else {
                "employee_rate": _s(self.qpip.employee_rate),
                "employer_rate": _s(self.qpip.employer_rate),
                "max_insurable": _s(self.qpip.max_insurable),
                "max_employee": _s(self.qpip.max_employee),
                "max_employer": _s(self.qpip.max_employer),
            },
        }


def _s(value: Decimal | None) -> str | None:
    """Plain decimal text without padding zeros: ``74600.000000`` → ``74600``, ``0.0595``."""
    return None if value is None else format(canonical(value), "f")


# ---- constants for a pay date (N-01-T02) -------------------------------------------------------

#: Built constants per (edition id, jurisdiction, Quebec plan). The figures of an edition in force
#: never change (ADR-0015), so an entry never goes stale; which edition a pay date uses is the
#: resolver's versioned cache (N-12-T09), cleared on every activation.
CACHE_SIZE = 512


@functools.lru_cache(maxsize=CACHE_SIZE)
def _constants_of(edition_id: int, jurisdiction: str, quebec: bool) -> PayrollConstants:
    edition = PayrollEdition.objects.get(pk=edition_id)
    return PayrollConstants.from_edition(edition, jurisdiction, quebec=quebec)


def clear_cache() -> None:
    _constants_of.cache_clear()


def constants_for(
    pay_date: dt.date, jurisdiction: str, *, quebec: bool | None = None
) -> PayrollConstants:
    """The constants of ``jurisdiction`` for a pay date.

    The **tax year is the pay date's year** — never the work period's: pay on 2 January 2026 for
    December 2025 work uses 2026 figures (and 2026 year-to-date maxima). The edition is the one
    in force on the pay date (``edition_for``); if it belongs to another tax year (the new year's
    tables aren't loaded yet), the call is refused rather than pay with last year's figures.
    """
    from .resolver import edition_for

    if jurisdiction not in PROVINCES:
        raise PayrollError.on(
            "province",
            _("Choose the province or territory of employment (AB … YT), not %(code)s.")
            % {"code": jurisdiction},
            "payroll.constants.province",
        )
    edition = edition_for(jurisdiction, pay_date)
    if edition.tax_year != pay_date.year:
        raise PayrollError.on(
            "pay_date",
            _(
                "The pay date %(date)s is in tax year %(year)s, but the tables in force are "
                "%(edition)s (%(edition_year)s). Load and activate the %(year)s edition first."
            )
            % {
                "date": pay_date.isoformat(),
                "year": pay_date.year,
                "edition": edition.name,
                "edition_year": edition.tax_year,
            },
            "payroll.constants.tax_year",
        )
    in_quebec = jurisdiction == QUEBEC if quebec is None else quebec
    return _constants_of(int(edition.pk), jurisdiction, in_quebec)


def on_edition_activated(sender: Any, **kwargs: Any) -> None:
    """N-01-T05: an activation changes which edition pay dates use. The resolver's versioned
    cache is bumped by the edition saves themselves (N-12-T09); this drops the built constants
    of the editions just superseded, so nothing of theirs lingers for new look-ups."""
    clear_cache()
