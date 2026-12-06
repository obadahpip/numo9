"""Shared fixtures of the provincial tax tests (N-04-T12 … T16).

``seeded`` loads the two seeded 2026 editions once per test module (in a transaction rolled back
afterwards) and builds the ``PayrollConstants`` of every province for a January and a July pay
date — plain frozen values, so the formula tests themselves need no database (ADR-0016).
``calc_input`` / ``contributions`` / ``federal`` build the DTOs by hand, as the federal and CPP /
EI parts (built in parallel) will hand them over.
"""

from __future__ import annotations

import datetime as dt
import io
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.db import transaction

from numo9.payroll import constants as constants_module
from numo9.payroll.constants import PayrollConstants, constants_for
from numo9.payroll.jurisdictions import PROVINCES, QUEBEC
from numo9.payroll.statutory.dto import (
    CalcInput,
    ClaimInput,
    Contributions,
    Deductions,
    Exemptions,
    FederalTax,
    GrossBases,
    TD1Input,
)
from numo9.payroll.statutory.provincial import provincial_tax
from numo9.payroll.statutory.trace import Trace, TraceEntry

D = Decimal
ZERO = D("0")
JANUARY = dt.date(2026, 3, 13)
JULY = dt.date(2026, 9, 4)

Constants = dict[tuple[str, dt.date], PayrollConstants]


@pytest.fixture(scope="module")
def seeded(django_db_setup: Any, django_db_blocker: Any) -> Iterator[Constants]:
    found: Constants = {}
    with django_db_blocker.unblock(), transaction.atomic():
        constants_module.clear_cache()
        call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
        for province in PROVINCES:
            for day in (JANUARY, JULY):
                found[(province, day)] = constants_for(day, province)
        transaction.set_rollback(True)
    constants_module.clear_cache()
    yield found


def calc_input(
    province: str,
    *,
    periods: int = 26,
    tcp: Decimal = ZERO,
    defaulted: bool = False,
    exempt: bool = False,
    withhold_tax: bool = True,
    pensionable_months: int = 12,
    taxable: Decimal = ZERO,
    rpp: Decimal = ZERO,
    extra: dict[str, Decimal] | None = None,
    pay_date: dt.date = JANUARY,
) -> CalcInput:
    return CalcInput(
        pay_date=pay_date,
        province=province,
        periods=periods,
        quebec=province == QUEBEC,
        gross=GrossBases(taxable_federal=taxable, taxable_provincial=taxable),
        deductions=Deductions(rpp_rrsp=rpp, rpp_rrsp_provincial=rpp, extra=extra or {}),
        td1=TD1Input(
            provincial=ClaimInput(
                jurisdiction=province,
                code="1",
                tc=tcp,
                defaulted=defaulted,
                exempt=exempt,
            )
        ),
        exemptions=Exemptions(withhold_tax=withhold_tax, pensionable_months=pensionable_months),
    )


def contributions(c: str = "129.30", ei: str = "37.62", **kwargs: Any) -> Contributions:
    return Contributions(pension=D(c), ei=D(ei), **kwargs)


def federal(a: str) -> FederalTax:
    return FederalTax(a=D(a), ni=D(a))


def run(
    constants: PayrollConstants,
    inputs: CalcInput,
    contribs: Contributions | None = None,
    a: str = "58000",
) -> tuple[Any, Trace]:
    trace = Trace(constants.edition_id, constants.edition_name)
    result = provincial_tax(inputs, constants, contribs or contributions(), federal(a), trace)
    return result, trace


def entry(trace: Trace, variable: str) -> TraceEntry:
    """The trace entry of ``variable`` in step ``provincial`` (it must be there)."""
    found = trace.get(variable, "provincial")
    assert found is not None, variable
    return found
