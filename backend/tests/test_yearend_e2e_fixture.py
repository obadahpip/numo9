"""N-08-T23 — the end-to-end year-end fixture (``tests/yearend_fixture.py``): 10 employees
(ON / QC / BC, benefits, maximum crossings), 3 contractors, 3 T5 recipients — posted runs through
the real engine → slips → Summaries → XML.

Acceptance: fixtures committed (and they run end to end). Expected values (2026 editions: YMPE
74,600.00, YAMPE 85,000.00, MIE 68,900.00, CPP max 4,230.45 / CPP2 max 416.00, EI max 1,123.07 —
Québec 895.70, QPP max 4,479.30 / QPP2 max 416.00, QPIP 0.430 % to 103,000.00):

- **T4 boxes 14 / 24 / 26 / 56 and other information** — hand-computed from the salaries and
  pay items (monthly, 12 pays; Ben 6): ``EARNINGS`` below. Non-cash benefits (group term life,
  automobile, Québec private health plan) are pensionable, not EI-insurable; the allowance and
  commission are cash (insurable). Boxes 24 / 26 are capped at the MIE / YMPE.
- **maximum crossings** — Maya, Aiden: CPP 4,230.45, CPP2 416.00 (pensionable above the YAMPE),
  EI 1,123.07; Noah: CPP 4,230.45, CPP2 4 % × (84,600.00 − 74,600.00) = 400.00, EI 1,123.07;
  Sofia: CPP 4,230.45, CPP2 4 % × (78,000.00 − 74,600.00) = 136.00, EI 1,123.07; Luc (QC): QPP
  4,479.30, QPP2 416.00, EI 895.70, QPIP 0.430 % × 96,000.00 = 412.80.
- **income tax (box 22)** — the engine's: Σ federal + provincial tax items of the employee's posted
  lines (federal only in Québec: the Québec tax is on the RL-1), never re-derived here.
- **PIER review** — no shortfall; only Ben (hired 1 July: the per-pay exemption is pro-rated by
  pay periods, the review's by months) shows an over-deduction.
- **T4 Summary** — 88 = 10, totals = Σ slips, line 80 = Σ the twelve CRA remittances of 2026
  (the source deductions the runs credited); nothing paid → 82 0.00 / 86 = line 80; every
  remittance paid through ``mark_paid`` → difference 0.00.
- **Revenu Québec** — twelve RQ remittances; the HSF items (1.65 % of each Québec pay, rounded
  per pay): Luc 12 × 132.00, Chloé 12 × 83.00 (5,030.00 × 1.65 % = 82.995), Marc 12 × 61.88 →
  3,322.56; Σ RQ = Σ (QPP + QPP2 + QPIP) × 2 sides + Québec tax + HSF.
- **T4A** — Lakeview Design 048 6,000.00 (HST excluded), Kai Nakamura (worker, SIN) 3,500.00,
  Northwind 1,000.00 (the January 2027 half is next year); Summary 088 = 3, 048 = 10,500.00.
- **T5** — Ada Okafor 24 5,000.00 / 25 6,900.00 / 26 1,036.37; Northern Holdings 13 500.00; the
  Nairs 10 250.00 / 11 287.50 / 12 25.96; Summary 21 = 3.
- **XML** — review → generate: one original filing per slip type with 10 T4Slip / 3 T4ASlip /
  3 T5Slip elements and the Summary totals (employment income 705,600.00, employer CPP / EI from
  the posted pay).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from typing import Any

import pytest
from lxml import etree

from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType
from tests.yearend_fixture import year_end_2026

pytestmark = pytest.mark.django_db

D = Decimal

#: name → expected boxes 14, 24, 26 (and 56 in Québec) and other-information codes.
EARNINGS: dict[str, dict[str, str]] = {
    "Maya": {"14": "120600.00", "24": "68900.00", "26": "74600.00", "40": "600.00"},
    "Noah": {"14": "84600.00", "24": "68900.00", "26": "74600.00", "34": "3600.00"},
    "Priya": {"14": "54000.00", "24": "54000.00", "26": "54000.00", "44": "480.00"},
    "Ben": {"14": "15000.00", "24": "15000.00", "26": "15000.00"},
    "Luc": {"14": "96000.00", "24": "68900.00", "26": "74600.00", "56": "96000.00"},
    "Chloé": {"14": "60000.00", "24": "60000.00", "26": "60360.00", "56": "60360.00"},
    "Marc": {"14": "45000.00", "24": "45000.00", "26": "45000.00", "56": "45000.00"},
    "Aiden": {"14": "110400.00", "24": "68900.00", "26": "74600.00", "40": "2400.00"},
    "Sofia": {"14": "78000.00", "24": "68900.00", "26": "74600.00", "42": "6000.00"},
    "Ravi": {"14": "42000.00", "24": "42000.00", "26": "42000.00"},
}
MAXIMA: dict[str, dict[str, str]] = {
    "Maya": {"16": "4230.45", "16A": "416.00", "18": "1123.07"},
    "Aiden": {"16": "4230.45", "16A": "416.00", "18": "1123.07"},
    "Noah": {"16": "4230.45", "16A": "400.00", "18": "1123.07"},
    "Sofia": {"16": "4230.45", "16A": "136.00", "18": "1123.07"},
    "Luc": {"17": "4479.30", "17A": "416.00", "18": "895.70", "55": "412.80"},
}


@pytest.fixture(scope="module")
def built(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """The fixture, built once for the module in a transaction rolled back at the end."""
    from django.db import transaction

    from numo9.payroll import constants as constants_module
    from numo9.remittances.aggregation import refresh_all  # noqa: F401 (import check)
    from numo9.yearend.hub import BUILDERS

    with django_db_blocker.unblock(), transaction.atomic():
        data = year_end_2026()
        for builder in (BUILDERS[SlipType.T4], BUILDERS[SlipType.T4A], BUILDERS[SlipType.T5]):
            builder(data["year"], None)
        yield data
        transaction.set_rollback(True)
    constants_module.clear_cache()


def current(data: dict[str, Any], slip_type: str) -> list[Any]:
    with org_context(data["org"]):
        return list(
            Slip.objects.filter(
                slip_year=data["year"], slip_type=slip_type, is_current=True
            ).select_related("worker", "contact", "recipient")
        )


def by_first_name(data: dict[str, Any]) -> dict[str, dict[str, str]]:
    return {s.worker.legal_first_name: s.boxes for s in current(data, SlipType.T4)}


def tax_items(data: dict[str, Any]) -> dict[str, Decimal]:
    from numo9.payroll.models import PayRunItem

    totals: dict[str, Decimal] = defaultdict(lambda: D("0"))
    with org_context(data["org"]):
        for first, amount in PayRunItem.objects.filter(
            line__run__in=data["runs"],
            kind="statutory",
            code__in=("federal_tax", "provincial_tax"),
        ).values_list("line__worker__legal_first_name", "amount"):
            totals[first] += amount
    return totals


def test_twelve_posted_runs_and_ten_t4_slips(built: dict[str, Any]) -> None:
    assert [r.status for r in built["runs"]] == ["posted"] * 12
    slips = current(built, SlipType.T4)
    assert len(slips) == 10
    assert {s.worker.legal_first_name: s.province for s in slips} == {
        "Maya": "ON", "Noah": "ON", "Priya": "ON", "Ben": "ON", "Luc": "QC", "Chloé": "QC",
        "Marc": "QC", "Aiden": "BC", "Sofia": "BC", "Ravi": "BC",
    }  # fmt: skip


def test_earnings_boxes_and_other_information(built: dict[str, Any]) -> None:
    boxes = by_first_name(built)
    picked = {
        name: {code: boxes[name][code] for code in expected if code in boxes[name]}
        for name, expected in EARNINGS.items()
    }
    assert picked == EARNINGS


def test_maximum_crossings(built: dict[str, Any]) -> None:
    boxes = by_first_name(built)
    picked = {
        name: {code: boxes[name].get(code) for code in expected}
        for name, expected in MAXIMA.items()
    }
    assert picked == MAXIMA
    assert "16" not in boxes["Luc"] and "17" not in boxes["Maya"]


def test_income_tax_is_the_engines(built: dict[str, Any]) -> None:
    boxes = by_first_name(built)
    taxes = tax_items(built)
    assert {name: D(b["22"]) for name, b in boxes.items()} == dict(taxes)
    assert all(amount > 0 for amount in taxes.values())


def test_caps_checks_and_pier_review(built: dict[str, Any]) -> None:
    from numo9.yearend.pier import review
    from numo9.yearend.t4_checks import check_year

    assert [v.as_dict() for v in check_year(built["year"])] == []
    report = review(built["org"], 2026)
    assert report.shortfalls == []
    assert {r.worker.legal_first_name: r.status for r in report.rows if r.status != "ok"} == {
        "Ben": "over"
    }


def test_t4_summary_ties_to_the_remittances(built: dict[str, Any]) -> None:
    from numo9.remittances.models import Remittance
    from numo9.remittances.payments import mark_paid
    from numo9.yearend.summaries import compute_summary
    from tests.loan_posting_helpers import chequing

    summary = compute_summary(built["year"], SlipType.T4)
    sums: dict[str, Decimal] = defaultdict(lambda: D("0"))
    for s in current(built, SlipType.T4):
        for code, value in s.amounts().items():
            sums[code] += value
    assert summary.totals == dict(sums) and summary.lines["88"] == 10
    assert summary.lines["14"] == D("705600.00")
    with org_context(built["org"]):
        cra = list(Remittance.objects.filter(agency="cra").order_by("period_start"))
    assert len(cra) == 12
    owed = sum((r.amount for r in cra), D("0"))
    assert summary.lines["80"] == owed
    assert (summary.lines["82"], summary.lines["86"]) == (D("0.00"), owed)
    bank = chequing(built["org"])
    for n, remittance in enumerate(cra):
        mark_paid(remittance, f"CRA-{n:02d}", bank, paid_on=remittance.due_date)
    assert compute_summary(built["year"], SlipType.T4).difference == D("0.00")


def test_revenu_quebec_remittances_with_the_hsf(built: dict[str, Any]) -> None:
    from numo9.payroll.models import PayRunItem
    from numo9.remittances.models import Remittance

    with org_context(built["org"]):
        rq = list(Remittance.objects.filter(agency="rq").order_by("period_start"))
        hsf = PayRunItem.objects.filter(line__run__in=built["runs"], code="hsf")
        per_person = defaultdict(set)
        for first, amount in hsf.values_list("line__worker__legal_first_name", "amount"):
            per_person[first].add(amount)
        quebec = PayRunItem.objects.filter(
            line__run__in=built["runs"],
            code__in=(
                "qpp", "qpp2", "qpip", "quebec_tax", "qpp_employer", "qpp2_employer",
                "qpip_employer", "hsf",
            ),
        )  # fmt: skip
        quebec_total = sum(quebec.values_list("amount", flat=True), D("0"))
    assert len(rq) == 12
    assert dict(per_person) == {"Luc": {D("132.00")}, "Chloé": {D("83.00")}, "Marc": {D("61.88")}}
    assert sum((r.hsf for r in rq), D("0")) == D("3322.56")
    assert sum((r.amount for r in rq), D("0")) == quebec_total


def test_t4a_slips_and_summary(built: dict[str, Any]) -> None:
    from numo9.yearend.summaries import compute_summary

    slips = current(built, SlipType.T4A)
    named = {
        (s.worker.legal_last_name if s.worker else s.contact.display_name): s.boxes for s in slips
    }
    assert named == {
        "Lakeview Design": {"048": "6000.00"},
        "Nakamura": {"048": "3500.00"},
        "Northwind Consulting": {"048": "1000.00"},
    }
    summary = compute_summary(built["year"], SlipType.T4A)
    assert summary.lines["088"] == 3 and summary.lines["048"] == D("10500.00")


def test_t5_slips_and_summary(built: dict[str, Any]) -> None:
    from numo9.yearend.summaries import compute_summary

    named = {
        (s.recipient.last_name or s.recipient.business_name): s.boxes
        for s in current(built, SlipType.T5)
    }
    assert named == {
        "Okafor": {"24": "5000.00", "25": "6900.00", "26": "1036.37"},
        "Northern Holdings Inc.": {"13": "500.00"},
        "Nair": {"10": "250.00", "11": "287.50", "12": "25.96"},
    }
    assert compute_summary(built["year"], SlipType.T5).lines["21"] == 3


def test_xml_returns_for_the_three_slip_types(built: dict[str, Any]) -> None:
    from numo9.yearend.summaries import compute_summary
    from numo9.yearend.workflow import generate, review

    review(built["year"])
    filings = {f.slip_type: f for f in generate(built["year"])}
    assert set(filings) == {"t4", "t4a", "t5"}
    counts = {}
    for slip_type, filing in filings.items():
        root = etree.fromstring(filing.xml.encode("utf-8"))
        element = {"t4": "T4Slip", "t4a": "T4ASlip", "t5": "T5Slip"}[slip_type]
        counts[slip_type] = len(root.findall(f".//{element}"))
        assert filing.slip_count == counts[slip_type]
    assert counts == {"t4": 10, "t4a": 3, "t5": 3}
    t4 = etree.fromstring(filings["t4"].xml.encode("utf-8"))
    totals = t4.find(".//T4Summary/T4_TAMT")
    assert totals is not None
    employer = compute_summary(built["year"], SlipType.T4).employer
    assert totals.findtext("tot_empt_incamt") == "705600.00"
    assert totals.findtext("tot_empr_cpp_amt") == f"{employer['employer_cpp']:.2f}"
    assert totals.findtext("tot_empr_eip_amt") == f"{employer['employer_ei']:.2f}"
    assert t4.findtext(".//T4Summary/slp_cnt") == "10"
