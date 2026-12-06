"""Blocks 4, 5, 7 (employer) and 8, 9 (employee) of an ROE, read from the organisation and worker
records when they are needed (validation N-09-T05, export N-09-T06) — never copied onto the ROE,
so a corrected address is used by the next export (docs/payroll/roe.md).

- ``employer(roe)`` — legal name, address lines, province, postal code (organisation settings,
  mailing address, the physical one when the mailing address is empty) and the RP program account
  (block 5) in force on the final pay period end: the remitter profile's account (N-07) when
  there is one, else the organisation's active RP registration;
- ``employee(roe)`` — legal first / last name, address, postal code, whether a SIN is on file and
  its masked form. The clear SIN is only read by the XML export (``numo9.people.pii.plain_sin``).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from numo9.people import pii

from .models import ROE


@dataclass(frozen=True)
class Employer:
    name: str
    line1: str
    line2: str
    city: str
    province: str
    postal_code: str
    rp_number: str  # canonical, e.g. 123456789RP0001 — "" when none is registered
    rp_display: str


@dataclass(frozen=True)
class Employee:
    first_name: str
    last_name: str
    line1: str
    line2: str
    city: str
    province: str
    postal_code: str
    has_sin: bool
    sin_masked: str


def rp_account(organisation: Any, day: dt.date) -> Any:
    """The RP registration for ``day`` (remitter profile first, then any active RP account)."""
    from numo9.orgsettings.models import RegistrationStatus, RegistrationType, TaxRegistration
    from numo9.remittances.profiles import profile_on

    profile = profile_on(organisation, day)
    if profile is not None:
        return profile.registration
    return (
        TaxRegistration._base_manager.filter(
            organisation=organisation,
            type=RegistrationType.RP,
            status=RegistrationStatus.ACTIVE,
            deleted_at__isnull=True,
        )
        .exclude(effective_from__gt=day)
        .exclude(effective_to__lt=day)
        .order_by("number")
        .first()
    )


def employer(roe: ROE) -> Employer:
    from numo9.orgsettings.service import get_settings

    organisation = roe.organisation
    settings = get_settings(organisation)
    prefix = "mailing" if (settings.mailing_line1 or "").strip() else "physical"

    def part(name: str) -> str:
        return str(getattr(settings, f"{prefix}_{name}", "") or "").strip()

    registration = rp_account(organisation, roe.final_pay_period_end)
    return Employer(
        name=(settings.legal_name or settings.display_name or organisation.name or "").strip(),
        line1=part("line1"),
        line2=part("line2"),
        city=part("city"),
        province=part("province"),
        postal_code=part("postal_code").upper(),
        rp_number=registration.number if registration is not None else "",
        rp_display=registration.display_number if registration is not None else "",
    )


def employee(roe: ROE) -> Employee:
    worker = roe.worker
    return Employee(
        first_name=worker.legal_first_name.strip(),
        last_name=worker.legal_last_name.strip(),
        line1=(worker.address_line1 or "").strip(),
        line2=(worker.address_line2 or "").strip(),
        city=(worker.city or "").strip(),
        province=worker.province or "",
        postal_code=(worker.postal_code or "").strip().upper(),
        has_sin=pii.has_sin(worker),
        sin_masked=pii.sin_masked(worker),
    )
