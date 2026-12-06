"""N-08-T07 — PIER-style review: expected vs deducted CPP / CPP2 (QPP) and EI per employee, and
the shortfall report.

Acceptance: shortfall fixture detected. Pays posted through the N-02 services with fixed
deductions, then the 2026 editions loaded (CPP 5.95 %, exemption 3,500.00, YMPE 74,600.00, YAMPE
85,000.00, CPP2 4 %; EI 1.63 % to 68,900.00, employer × 1.4; QPP 6.30 %; Québec EI 1.30 %).
Hand-computed expectations:

- **Maya (ON, 12 months)** — 80,000.00: CPP min(5.95 % × 76,500.00, 4,230.45) = 4,230.45; CPP2
  4 % × (80,000.00 − 74,600.00) = 216.00; EI 1.63 % × 68,900.00 = 1,123.07 — all deducted: ok;
- **Ravi (ON)** — 40,000.00: CPP 5.95 % × 36,500.00 = 2,171.75, only 1,000.00 deducted →
  **shortfall 1,171.75** (+ employer 1,171.75); EI 652.00 deducted: ok;
- **Luc (QC)** — 30,000.00: QPP 6.30 % × 26,500.00 = 1,669.50, 1,700.00 deducted → over 30.50;
  EI 1.30 % × 30,000.00 = 390.00, 300.00 deducted → **shortfall 90.00** (+ employer × 1.4 =
  126.00);
- **Zoe (ON, born 20 May 2008)** — 18 in May: pensionable from June, PM = 7; 14,000.00 → CPP
  5.95 % × (14,000.00 − 3,500.00 × 7 ÷ 12) = 711.52 and EI 228.20 deducted: ok.

Report: 2 shortfalls, employee 1,261.75 + employer 1,297.75 = 2,559.50 owed.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.test import Client

from numo9.payroll import constants as constants_module
from numo9.tenancy.context import org_context
from tests.journal_helpers import people
from tests.payroll_run_helpers import payroll_team
from tests.people_helpers import worker
from tests.yearend_helpers import payroll_org, posted_pay

pytestmark = pytest.mark.django_db

D = Decimal
E, S = "earning", "statutory"


def person(org: Any, first: str, born: dt.date, province: str = "ON") -> Any:
    return worker(
        org,
        legal_first_name=first,
        legal_last_name="Test",
        email=f"{first.lower()}@mapleandpine.ca",
        province_of_employment=province,
        date_of_birth=born,
    )


@pytest.fixture
def fixture() -> dict[str, Any]:
    org = payroll_org()
    team = payroll_team(org)
    maya = person(org, "Maya", dt.date(1990, 3, 15))
    ravi = person(org, "Ravi", dt.date(1985, 7, 1))
    luc = person(org, "Luc", dt.date(1992, 11, 2), "QC")
    zoe = person(org, "Zoe", dt.date(2008, 5, 20))
    maya_pays = [
        ("1100.00", "0", "400.00"),
        ("1100.00", "0", "400.00"),
        ("1100.00", "0", "323.07"),
        ("930.45", "216.00", "0"),
    ]
    for day, (cpp, cpp2, ei) in zip(
        (dt.date(2026, 3, 13), dt.date(2026, 6, 12), dt.date(2026, 9, 11), dt.date(2026, 12, 11)),
        maya_pays,
        strict=True,
    ):
        rows = [(E, "salary", "20000.00"), (S, "cpp", cpp), (S, "cpp2", cpp2), (S, "ei", ei)]
        posted_pay(org, team, maya, [r for r in rows if D(r[2])], day)
    for day, cpp, ei in (
        (dt.date(2026, 4, 10), "500.00", "326.00"),
        (dt.date(2026, 10, 9), "500.00", "326.00"),
    ):
        posted_pay(
            org, team, ravi, [(E, "salary", "20000.00"), (S, "cpp", cpp), (S, "ei", ei)], day
        )
    posted_pay(
        org,
        team,
        luc,
        [(E, "salary", "30000.00"), (S, "qpp", "1700.00"), (S, "ei", "300.00")],
        dt.date(2026, 6, 12),
    )
    posted_pay(
        org,
        team,
        zoe,
        [(E, "salary", "14000.00"), (S, "cpp", "711.52"), (S, "ei", "228.20")],
        dt.date(2026, 12, 11),
    )
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    return {"org": org, "team": team}


def rows_by_name(report: Any) -> dict[str, Any]:
    return {row.worker.legal_first_name: row for row in report.rows}


def test_shortfall_fixture_detected(fixture: dict[str, Any]) -> None:
    from numo9.yearend.pier import review

    report = review(fixture["org"], 2026)
    rows = rows_by_name(report)
    summary = {
        name: (
            row.status,
            row.months,
            [
                (line.plan, f"{line.expected}", f"{line.deducted}", line.status)
                for line in row.lines
            ],
        )
        for name, row in rows.items()
    }
    assert summary == {
        "Maya": (
            "ok",
            12,
            [
                ("CPP", "4230.45", "4230.45", "ok"),
                ("CPP2", "216.00", "216.00", "ok"),
                ("EI", "1123.07", "1123.07", "ok"),
            ],
        ),
        "Ravi": (
            "shortfall",
            12,
            [
                ("CPP", "2171.75", "1000.00", "shortfall"),
                ("CPP2", "0.00", "0.00", "ok"),
                ("EI", "652.00", "652.00", "ok"),
            ],
        ),
        "Luc": (
            "shortfall",
            12,
            [
                ("QPP", "1669.50", "1700.00", "over"),
                ("QPP2", "0.00", "0.00", "ok"),
                ("EI", "390.00", "300.00", "shortfall"),
            ],
        ),
        "Zoe": (
            "ok",
            7,
            [
                ("CPP", "711.52", "711.52", "ok"),
                ("CPP2", "0.00", "0.00", "ok"),
                ("EI", "228.20", "228.20", "ok"),
            ],
        ),
    }


def test_shortfall_report_totals_hub_card_and_api(fixture: dict[str, Any]) -> None:
    from numo9.yearend.hub import overview
    from numo9.yearend.pier import review

    data = review(fixture["org"], 2026).as_dict()
    assert (data["shortfall_count"], data["over_count"], data["not_checked"]) == (2, 0, 0)
    assert (data["total_shortfall"], data["total_employer_shortfall"], data["total_owed"]) == (
        "1261.75",
        "1297.75",
        "2559.50",
    )
    luc = next(r for r in data["rows"] if r["worker"]["name"].startswith("Luc"))
    assert luc["lines"][2]["difference"] == "90.00"
    assert luc["lines"][2]["employer_shortfall"] == "126.00"
    assert luc["lines"][0]["difference"] == "-30.50"
    cards = {c["key"]: c for c in overview(fixture["org"], 2026)["readiness"]}
    assert (cards["pier"]["status"], cards["pier"]["count"]) == ("attention", 2)
    assert "2,559.50 is owed" in cards["pier"]["message"]

    org = fixture["org"]
    client = Client()
    client.force_login(people(org)["owner"])
    base = f"/api/v1/o/{org.public_id}/payroll/year-end/2026"
    answer = client.get(f"{base}/t4/review")
    assert answer.status_code == 200
    body = answer.json()
    assert body["total_owed"] == "2559.50" and body["checks"] == []
    from numo9.yearend.t4 import build_t4_slips
    from tests.yearend_helpers import slip_year

    year = slip_year(org)
    build_t4_slips(year)
    with org_context(org):
        luc_slip = next(s for s in year.slips.all() if s.province == "QC")
        assert luc_slip.boxes["17"] == "1700.00"
    body = client.get(f"{base}/t4/review").json()
    assert body["checks"] == []


def test_without_an_edition_rows_are_not_checked() -> None:
    from numo9.yearend.pier import review

    org = payroll_org()
    team = payroll_team(org)
    maya = person(org, "Maya", dt.date(1990, 3, 15))
    posted_pay(org, team, maya, [(E, "salary", "1000.00")], dt.date(2026, 6, 12))
    constants_module.clear_cache()
    report = review(org, 2026)
    assert [row.status for row in report.rows] == ["not_checked"]
    assert report.as_dict()["not_checked"] == 1 and report.shortfalls == []
