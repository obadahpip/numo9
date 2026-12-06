"""N-08-T05 — T4 box aggregator: the boxes of every employee from the posted payroll lines and
the N-03 box mapping, one slip per worker per province of employment.

Acceptance: fixture employee boxes correct. The runs are posted through the N-02 services with
fixed statutory items (no edition is active while they are posted, so the N-04 engine leaves them
as they are); the 2026 editions are loaded afterwards for the caps. Hand-computed expectations:

- **Maya Chen (ON)** — four pays of 20,000.00 salary, each with 75.00 group term life (N-03 type:
  box 14 + code 40, pensionable, not insurable) and 50.00 union dues (box 44); CPP 1,100.00 ×3 +
  930.45 = 4,230.45 (box 16), CPP2 416.00 (16A), EI 400.00 + 400.00 + 323.07 = 1,123.07 (18),
  federal 3,000.00 + Ontario 900.00 per pay = 15,600.00 (22). Box 14 = 80,000.00 + 300.00 =
  80,300.00; code 40 = 300.00; box 24 = insurable 80,000.00 capped at the MIE 68,900.00; box 26 =
  pensionable 80,300.00 capped at the YMPE 74,600.00; box 44 = 200.00. A 2025 pay, a draft run
  and a reversed run are left out.
- **Ravi Singh (ON → BC)** — 10,000.00 in Ontario, 12,000.00 in British Columbia → two slips.
- **Luc Tremblay (QC)** — 30,000.00 salary and a 400.00 Québec private health plan (RL-1 only:
  not on the T4, but pensionable and QPIP-insurable): QPP 1,700.00 (17), EI 390.00 (18), QPIP
  129.00 (55), federal tax 2,500.00 (22 — the 3,000.00 Québec tax is not on the T4); box 24 =
  30,000.00, box 26 = 30,400.00, box 56 = 30,400.00.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.payroll import constants as constants_module
from numo9.tenancy.context import org_context
from numo9.yearend.models import Slip, SlipType, SlipYearStatus, YearendError
from tests.payroll_item_helpers import system_types
from tests.payroll_run_helpers import payroll_team, schedule, worker_pay
from tests.people_helpers import worker
from tests.yearend_helpers import payroll_org, posted_pay, slip_year

pytestmark = pytest.mark.django_db

D = Decimal
E, B, DED, S, X = "earning", "benefit", "deduction", "statutory", "employer"
PAYS = (dt.date(2026, 3, 13), dt.date(2026, 6, 12), dt.date(2026, 9, 11), dt.date(2026, 12, 11))


def load_editions() -> None:
    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


def maya_pay(n: int) -> list[tuple[str, str, str]]:
    cpp = ("1100.00", "1100.00", "1100.00", "930.45")[n]
    ei = ("400.00", "400.00", "323.07", "0")[n]
    ei_er = ("560.00", "560.00", "452.30", "0")[n]
    rows = [
        (E, "salary", "20000.00"),
        (B, "group_term_life", "75.00"),
        (DED, "union_dues", "50.00"),
        (S, "cpp", cpp),
        (S, "ei", ei),
        (S, "federal_tax", "3000.00"),
        (S, "provincial_tax", "900.00"),
        (X, "cpp_employer", cpp),
        (X, "ei_employer", ei_er),
    ]
    if n == 3:
        rows += [(S, "cpp2", "416.00"), (X, "cpp2_employer", "416.00")]
    return [r for r in rows if D(r[2])]


@pytest.fixture
def year_end() -> dict[str, Any]:
    from numo9.payroll.reversal import reverse
    from tests.payroll_run_helpers import run

    org = payroll_org()
    team = payroll_team(org)
    system_types(org)
    maya = worker(org, sin="046454286", date_of_birth=dt.date(1990, 3, 15))
    ravi = worker(
        org,
        legal_first_name="Ravi",
        legal_last_name="Singh",
        email="ravi.singh@mapleandpine.ca",
        date_of_birth=dt.date(1985, 7, 1),
    )
    luc = worker(
        org,
        legal_first_name="Luc",
        legal_last_name="Tremblay",
        email="luc.tremblay@mapleandpine.ca",
        province_of_employment="QC",
        date_of_birth=dt.date(1992, 11, 2),
    )
    for n, day in enumerate(PAYS):
        posted_pay(org, team, maya, maya_pay(n), day)
    posted_pay(org, team, maya, [(E, "salary", "5000.00")], dt.date(2025, 12, 19))
    run(
        org,
        None,
        run_type="bonus",
        pay_date=dt.date(2026, 12, 18),
        period_start=dt.date(2026, 12, 18),
        period_end=dt.date(2026, 12, 18),
    )
    posted_pay(
        org,
        team,
        ravi,
        [
            (E, "salary", "10000.00"),
            (S, "cpp", "500.00"),
            (S, "ei", "163.00"),
            (S, "federal_tax", "1000.00"),
            (S, "provincial_tax", "400.00"),
        ],
        dt.date(2026, 3, 13),
    )
    posted_pay(
        org,
        team,
        ravi,
        [
            (E, "salary", "12000.00"),
            (S, "cpp", "600.00"),
            (S, "ei", "195.60"),
            (S, "federal_tax", "1200.00"),
            (S, "provincial_tax", "500.00"),
        ],
        dt.date(2026, 9, 11),
        province="BC",
    )
    wrong = posted_pay(org, team, ravi, [(E, "salary", "3000.00")], dt.date(2026, 10, 9))
    reverse(wrong, team["dana"], "Paid to the wrong employee")
    posted_pay(
        org,
        team,
        luc,
        [
            (E, "salary", "30000.00"),
            (B, "qc_private_health", "400.00"),
            (S, "qpp", "1700.00"),
            (S, "ei", "390.00"),
            (S, "qpip", "129.00"),
            (S, "federal_tax", "2500.00"),
            (S, "quebec_tax", "3000.00"),
            (X, "qpp_employer", "1700.00"),
            (X, "ei_employer", "546.00"),
            (X, "qpip_employer", "180.60"),
        ],
        dt.date(2026, 6, 12),
    )
    load_editions()
    return {"org": org, "team": team, "maya": maya, "ravi": ravi, "luc": luc}


def boxes_of(org: Any, year: Any) -> dict[tuple[str, str], dict[str, str]]:
    with org_context(org):
        return {
            (s.worker.legal_first_name, s.province): s.boxes
            for s in Slip.objects.filter(
                slip_year=year, slip_type=SlipType.T4, is_current=True, deleted_at__isnull=True
            ).select_related("worker")
        }


MAYA = {
    "14": "80300.00",
    "16": "4230.45",
    "16A": "416.00",
    "18": "1123.07",
    "22": "15600.00",
    "24": "68900.00",
    "26": "74600.00",
    "44": "200.00",
    "40": "300.00",
}
RAVI_ON = {
    "14": "10000.00",
    "16": "500.00",
    "18": "163.00",
    "22": "1400.00",
    "24": "10000.00",
    "26": "10000.00",
}
RAVI_BC = {
    "14": "12000.00",
    "16": "600.00",
    "18": "195.60",
    "22": "1700.00",
    "24": "12000.00",
    "26": "12000.00",
}
LUC = {
    "14": "30000.00",
    "17": "1700.00",
    "18": "390.00",
    "22": "2500.00",
    "24": "30000.00",
    "26": "30400.00",
    "55": "129.00",
    "56": "30400.00",
}


def test_fixture_employee_boxes(year_end: dict[str, Any]) -> None:
    from numo9.yearend.t4 import build_t4_slips

    org = year_end["org"]
    year = slip_year(org)
    result = build_t4_slips(year)
    assert (result.created, result.updated, result.removed) == (4, 0, 0)
    assert boxes_of(org, year) == {
        ("Maya", "ON"): MAYA,
        ("Ravi", "ON"): RAVI_ON,
        ("Ravi", "BC"): RAVI_BC,
        ("Luc", "QC"): LUC,
    }
    with org_context(org):
        maya = Slip.objects.get(slip_year=year, worker=year_end["maya"])
        assert maya.details == {"exempt_cpp_qpp": False, "exempt_ei": False, "exempt_ppip": False}
        assert [s["pay_date"] for s in maya.sources] == [d.isoformat() for d in PAYS]
        assert maya.sources[0]["boxes"] == {
            "14": "20075.00",
            "16": "1100.00",
            "18": "400.00",
            "22": "3900.00",
            "40": "75.00",
            "44": "50.00",
        }


def test_drafts_keep_uncapped_bases_and_employer_shares(year_end: dict[str, Any]) -> None:
    from numo9.yearend.t4 import collect, employer_contributions

    drafts = {(d.worker.legal_first_name, d.province): d for d in collect(year_end["org"], 2026)}
    maya = drafts[("Maya", "ON")]
    assert maya.bases["pensionable"] == D("80300.00") and maya.bases["insurable"] == D("80000.00")
    assert maya.caps == {"24": D("68900.00"), "26": D("74600.00")}
    assert maya.employer["employer_cpp"] == D("4230.45")
    assert drafts[("Luc", "QC")].caps["56"] == D("103000.00")
    assert drafts[("Luc", "QC")].employer["employer_qpip"] == D("180.60")
    assert employer_contributions(year_end["org"], 2026) == {
        "employer_cpp": D("4230.45"),
        "employer_cpp2": D("416.00"),
        "employer_ei": D("2118.30"),
    }


def test_rebuild_is_idempotent_keeps_entered_fields_and_follows_new_pay(
    year_end: dict[str, Any],
) -> None:
    from numo9.yearend.hub import BUILDERS
    from numo9.yearend.t4 import build_t4_slips

    assert BUILDERS[SlipType.T4] is build_t4_slips
    org = year_end["org"]
    year = slip_year(org)
    build_t4_slips(year)
    with org_context(org):
        luc = Slip.objects.get(slip_year=year, worker=year_end["luc"])
        luc.details = {**luc.details, "dental_benefit_code": "3", "employment_code": "11"}
        luc.save()
    again = build_t4_slips(year)
    assert (again.created, again.updated, again.removed) == (0, 0, 0)
    # a later pay is calculated by the engine (editions active): it needs a pay schedule
    worker_pay(org, year_end["luc"], schedule(org))
    posted_pay(
        org, year_end["team"], year_end["luc"], [(E, "salary", "1000.00")], dt.date(2026, 12, 18)
    )
    third = build_t4_slips(year)
    assert (third.created, third.updated, third.removed) == (0, 1, 0)
    with org_context(org):
        luc.refresh_from_db()
        assert luc.boxes["14"] == "31000.00"
        assert luc.details["dental_benefit_code"] == "3" and luc.details["employment_code"] == "11"


def test_exempt_ei_leaves_box_24_and_years_without_pay_issue_nothing(
    year_end: dict[str, Any],
) -> None:
    from numo9.payroll.statutory import inputs
    from numo9.yearend.t4 import build_t4_slips, collect

    ravi = year_end["ravi"]

    def exempt(worker: Any, day: dt.date) -> Any:
        return inputs.StatutoryRecord(ei_exempt=True) if worker.pk == ravi.pk else None

    inputs.register_record_source(exempt)
    try:
        drafts = [d for d in collect(year_end["org"], 2026) if d.worker.pk == ravi.pk]
        assert all(d.details["exempt_ei"] and "24" not in d.boxes for d in drafts)
    finally:
        inputs.unregister_record_source(exempt)
    assert collect(year_end["org"], 2024) == []
    empty = build_t4_slips(slip_year(year_end["org"], 2024))
    assert (empty.created, empty.updated, empty.removed) == (0, 0, 0)


def test_without_an_edition_boxes_are_uncapped_with_a_warning() -> None:
    from numo9.yearend.t4 import collect

    org = payroll_org()
    team = payroll_team(org)
    maya = worker(org)
    for day in PAYS:
        posted_pay(org, team, maya, [(E, "salary", "20000.00")], day)
    constants_module.clear_cache()
    (draft,) = collect(org, 2026)
    assert draft.boxes["24"] == D("80000.00") and draft.boxes["26"] == D("80000.00")
    assert any("not capped" in w for w in draft.warnings)


def test_rebuild_refused_once_the_year_is_reviewed(year_end: dict[str, Any]) -> None:
    from numo9.yearend.t4 import build_t4_slips

    year = slip_year(year_end["org"])
    year.transition(SlipYearStatus.REVIEWED)
    with pytest.raises(YearendError) as raised:
        build_t4_slips(year)
    assert raised.value.error_dict["status"][0].code == "yearend.slip_year.locked"
