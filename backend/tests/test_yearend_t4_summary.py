"""N-08-T08 — T4 Summary: totals = Σ current T4 slips, employer CPP / CPP2 / EI from the posted
pay, deductions reported (line 80), remittances made from N-07 (line 82) and the difference
(86 balance due / 84 overpayment).

Acceptance: Summary = Σ slips (unit + property). Fixture (posted through the N-02 services, regular
remitter, hand-computed):

- Maya (ON) — two pays (12 Jun, 11 Dec) of 20,000.00 salary, CPP 1,100.00, EI 326.00, federal
  3,000.00 + Ontario 900.00; employer CPP 1,100.00 and EI 456.40 each;
- Luc (QC) — 12 Jun: 10,000.00, QPP 567.00, EI 130.00, QPIP 43.00, federal 800.00, Québec tax
  1,000.00; employer QPP 567.00, EI 182.00, QPIP 60.20.

Slips: Maya 14 40,000.00 / 16 2,200.00 / 18 652.00 / 22 7,800.00; Luc 14 10,000.00 / 17 567.00 /
18 130.00 / 22 800.00 / 55 43.00. Summary: 88 = 2, 14 50,000.00, 16 2,200.00, 18 782.00, 22
8,600.00; employer CPP 2,200.00, CPP2 0.00, EI 1,094.80; line 80 = 14,876.80 = the CRA remittances
of June (7,994.40) + December (6,882.40). Québec amounts (17, 55) are on the slips, not on the
Summary's deductions.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from hypothesis import given, settings
from hypothesis import strategies as st

from numo9.payroll import constants as constants_module
from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType
from numo9.yearend.summaries import (
    REMITTANCE_PROVIDERS,
    compute_summary,
    save_summary,
    summary_lines,
)
from tests.payroll_run_helpers import payroll_team
from tests.people_helpers import worker
from tests.remittance_helpers import profile
from tests.yearend_helpers import payroll_org, posted_pay, slip_year

D = Decimal
E, S, X = "earning", "statutory", "employer"
JUNE, DECEMBER = dt.date(2026, 6, 12), dt.date(2026, 12, 11)
MAYA_PAY = [
    (E, "salary", "20000.00"),
    (S, "cpp", "1100.00"),
    (S, "ei", "326.00"),
    (S, "federal_tax", "3000.00"),
    (S, "provincial_tax", "900.00"),
    (X, "cpp_employer", "1100.00"),
    (X, "ei_employer", "456.40"),
]
LUC_PAY = [
    (E, "salary", "10000.00"),
    (S, "qpp", "567.00"),
    (S, "ei", "130.00"),
    (S, "qpip", "43.00"),
    (S, "federal_tax", "800.00"),
    (S, "quebec_tax", "1000.00"),
    (X, "qpp_employer", "567.00"),
    (X, "ei_employer", "182.00"),
    (X, "qpip_employer", "60.20"),
]


@pytest.fixture
def ctx(db: Any) -> dict[str, Any]:
    from numo9.remittances.aggregation import refresh_all
    from numo9.yearend.t4 import build_t4_slips

    org = payroll_org()
    team = payroll_team(org)
    profile(org, "regular")
    maya = worker(org, date_of_birth=dt.date(1990, 3, 15))
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc.tremblay@mapleandpine.ca",
        province_of_employment="QC",
        date_of_birth=dt.date(1992, 11, 2),
    )
    posted_pay(org, team, maya, MAYA_PAY, JUNE)
    posted_pay(org, team, maya, MAYA_PAY, DECEMBER)
    posted_pay(org, team, luc, LUC_PAY, JUNE)
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    refresh_all(org)
    year = slip_year(org)
    build_t4_slips(year)
    return {"org": org, "team": team, "year": year}


def remittances(org: Any) -> list[Any]:
    from numo9.remittances.models import Remittance

    with org_context(org):
        return list(Remittance.objects.filter(agency="cra").order_by("period_start"))


@pytest.mark.django_db
def test_summary_equals_the_slips_with_employer_contributions(ctx: dict[str, Any]) -> None:
    year = ctx["year"]
    summary = compute_summary(year, SlipType.T4)
    with org_context(ctx["org"]):
        slips = list(Slip.objects.filter(slip_year=year, slip_type="t4", is_current=True))
    sums: dict[str, Decimal] = {}
    for s in slips:
        for code, value in s.amounts().items():
            sums[code] = sums.get(code, D("0")) + value
    assert summary.totals == sums and summary.slip_count == 2
    assert {k: f"{v}" for k, v in summary.lines.items()} == {
        "14": "50000.00",
        "16": "2200.00",
        "18": "782.00",
        "22": "8600.00",
        "88": "2",
        "employer_cpp": "2200.00",
        "employer_cpp2": "0.00",
        "employer_ei": "1094.80",
        "80": "14876.80",
        "82": "0.00",
        "86": "14876.80",
    }
    assert [r.amount for r in remittances(ctx["org"])] == [D("7994.40"), D("6882.40")]
    assert summary.remittances == D("0.00") and summary.difference == D("14876.80")


@pytest.mark.django_db
def test_remittances_made_come_from_the_payments(ctx: dict[str, Any]) -> None:
    from numo9.remittances.payments import mark_paid
    from tests.loan_posting_helpers import chequing

    june, december = remittances(ctx["org"])
    bank = chequing(ctx["org"])
    mark_paid(june, "4418-0153", bank, paid_on=dt.date(2026, 7, 10))
    summary = compute_summary(ctx["year"], SlipType.T4)
    assert (summary.lines["82"], summary.lines["86"]) == (D("7994.40"), D("6882.40"))
    mark_paid(december, "4418-0154", bank, paid_on=dt.date(2027, 1, 12))
    summary = compute_summary(ctx["year"], SlipType.T4)
    assert summary.difference == D("0.00") and summary.lines["86"] == D("0.00")


@pytest.mark.django_db
def test_overpayment_no_remittances_and_the_stored_summary(
    ctx: dict[str, Any], monkeypatch: Any
) -> None:
    from numo9.yearend.xmlwriter import summary_totals

    monkeypatch.setitem(REMITTANCE_PROVIDERS, "t4", lambda org, year: D("15000.00"))
    summary = compute_summary(ctx["year"], SlipType.T4)
    assert summary.lines["84"] == D("123.20") and "86" not in summary.lines
    assert summary.difference == D("-123.20")
    monkeypatch.setitem(REMITTANCE_PROVIDERS, "t4", lambda org, year: None)
    none = compute_summary(ctx["year"], SlipType.T4)
    assert none.remittances is None and none.difference is None and "82" not in none.lines
    stored = save_summary(ctx["year"], SlipType.T4)
    assert stored.totals["employer_ei"] == "1094.80" and stored.totals["14"] == "50000.00"
    with org_context(ctx["org"]):
        count, totals = summary_totals(ctx["year"], SlipType.T4)
    assert count == 2 and totals["employer_cpp"] == D("2200.00")


@pytest.mark.django_db
def test_a_year_without_cra_remittances_has_none() -> None:
    from numo9.remittances.summary import remitted_for_year
    from tests.yearend_helpers import employer

    assert REMITTANCE_PROVIDERS["t4"] is remitted_for_year
    assert remitted_for_year(employer(), 2026) is None


amounts = st.decimals(min_value=0, max_value=100000, places=2)


@settings(max_examples=200, deadline=None)
@given(
    totals=st.dictionaries(st.sampled_from(["14", "16", "16A", "17", "18", "22", "55"]), amounts),
    employer=st.dictionaries(
        st.sampled_from(["employer_cpp", "employer_cpp2", "employer_ei"]), amounts
    ),
    remitted=st.one_of(st.none(), amounts),
)
def test_property_line_80_and_the_difference(
    totals: dict[str, Decimal], employer: dict[str, Decimal], remitted: Decimal | None
) -> None:
    lines = summary_lines(SlipType.T4, totals, 3, remitted, employer)
    expected = sum(
        (
            v
            for k, v in {**totals, **employer}.items()
            if k in ("16", "16A", "18", "22", "employer_cpp", "employer_cpp2", "employer_ei")
        ),
        D("0"),
    )
    assert lines["80"] == expected and lines["88"] == 3
    assert "17" not in lines and "55" not in lines
    if remitted is None:
        assert not {"82", "84", "86"} & set(lines)
    else:
        assert ("84" in lines) != ("86" in lines)
        assert D(lines.get("86", 0)) - D(lines.get("84", 0)) == expected - remitted
