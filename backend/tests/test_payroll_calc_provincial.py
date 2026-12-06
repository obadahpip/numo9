"""N-04-T12 — provincial engine, generic part: T4 = V × A − KP − K1P − K2P − K3P − K4P.

Acceptance (unit, fixtures): the generic provinces and territories (AB, SK, MB, NB, NL, PE, NS,
NT, NU, YT) match hand-worked CRA T4127 Option 1 examples with the figures of the seeded
"T4127 January 2026" edition. Also: the trace (every variable, step ``provincial``, JSON round
trip), K2P capped (and pro-rated by PM), K3P, K4P (Yukon), negative T4 → 0, no tax when the worker
isn't withheld or the provincial TD1 is exempt, a missing figure named, January / July editions.

The common scenario — bi-weekly (P = 26), A = 58,000.00 (from the federal step), C = 129.30 and
EI = 37.62 per pay (from the CPP / EI step), TD1 of the province at its basic personal amount:

    pension part of K2P = P × C × 0.0495 ÷ 0.0595 = 26 × 129.30 × 0.0495 ÷ 0.0595 = 2,796.7916
                          (cap 0.0495 × (74,600 − 3,500) = 3,519.45 — not reached)
    EI part of K2P      = P × EI = 26 × 37.62 = 978.12 (cap 1,123.07 — not reached)
    credit base         = 2,796.7916 + 978.12 = 3,774.9116
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

import pytest

from numo9.payroll.constants import PensionPlan
from numo9.payroll.models import PayrollError
from numo9.payroll.statutory.dto import cents
from numo9.payroll.statutory.trace import Trace
from tests.payroll_provincial_helpers import (
    JANUARY,
    JULY,
    Constants,
    calc_input,
    contributions,
    entry,
    run,
    seeded,
)

__all__ = ["seeded"]
pytestmark = pytest.mark.django_db  # the test database for the module-scoped ``seeded`` fixture

D = Decimal
CREDIT_BASE = D(26) * D("129.30") * D("0.0495") / D("0.0595") + D("978.12")

# province, V, KP, lowest rate, TCP, K4P, T4 (to the cent), T2 ÷ 26 — every figure from the
# seeded January 2026 edition; T4 = V × 58,000 − KP − lowest × TCP − lowest × 3,774.9116 − K4P
GENERIC = [
    # 0.08 × 58,000 − 0 − 0.08 × 22,769 − 0.08 × 3,774.9116 = 4,640 − 1,821.52 − 301.99
    ("AB", "0.08", "0", "0.08", "22769", "0", "2516.49", "96.79"),
    # 0.125 × 58,000 − 1,069 − 0.105 × 19,491 − 0.105 × 3,774.9116 = 7,250 − 1,069 − 2,046.555
    #   − 396.3657
    ("SK", "0.125", "1069", "0.105", "19491", "0", "3738.08", "143.77"),
    # 0.1275 × 58,000 − 917 − 0.108 × 15,780 − 0.108 × 3,774.9116 = 7,395 − 917 − 1,704.24
    #   − 407.6905
    ("MB", "0.1275", "917", "0.108", "15780", "0", "4366.07", "167.93"),
    # 0.14 × 58,000 − 2,360 − 0.094 × 13,396 − 0.094 × 3,774.9116 = 8,120 − 2,360 − 1,259.224
    #   − 354.8417
    ("NB", "0.14", "2360", "0.094", "13396", "0", "4145.93", "159.46"),
    # 0.145 × 58,000 − 2,563 − 0.087 × 11,067 − 0.087 × 3,774.9116 = 8,410 − 2,563 − 962.829
    #   − 328.4173
    ("NL", "0.145", "2563", "0.087", "11067", "0", "4555.75", "175.22"),
    # 0.1347 × 58,000 − 1,323 − 0.095 × 14,250 − 0.095 × 3,774.9116 = 7,812.60 − 1,323
    #   − 1,353.75 − 358.6166
    ("PE", "0.1347", "1323", "0.095", "14250", "0", "4777.23", "183.74"),
    # 0.1495 × 58,000 − 1,879 − 0.0879 × 11,744 − 0.0879 × 3,774.9116 = 8,671 − 1,879
    #   − 1,032.2976 − 331.8147
    ("NS", "0.1495", "1879", "0.0879", "11744", "0", "5427.89", "208.76"),
    # 0.086 × 58,000 − 1,403 − 0.059 × 17,842 − 0.059 × 3,774.9116 = 4,988 − 1,403 − 1,052.678
    #   − 222.7198
    ("NT", "0.086", "1403", "0.059", "17842", "0", "2309.60", "88.83"),
    # 0.07 × 58,000 − 1,641 − 0.04 × 19,274 − 0.04 × 3,774.9116 = 4,060 − 1,641 − 770.96
    #   − 150.9965
    ("NU", "0.07", "1641", "0.04", "19274", "0", "1497.04", "57.58"),
    # 0.064 × 58,000 − 0 − 0.064 × 16,452 − 0.064 × 3,774.9116 − K4P (0.064 × min(58,000, 1,501)
    #   = 96.064) = 3,712 − 1,052.928 − 241.5943 − 96.064
    ("YT", "0.064", "0", "0.064", "16452", "96.064", "2321.41", "89.29"),
]


@pytest.mark.compliance
@pytest.mark.parametrize(("province", "v", "kp", "lowest", "tcp", "k4p", "t4", "per"), GENERIC)
def test_generic_provinces_match_hand_worked_t4127_examples(
    seeded: Constants,
    province: str,
    v: str,
    kp: str,
    lowest: str,
    tcp: str,
    k4p: str,
    t4: str,
    per: str,
) -> None:
    constants = seeded[(province, JANUARY)]
    assert constants.provincial_bpa == D(tcp)  # the edition's basic personal amount
    result, trace = run(constants, calc_input(province, tcp=constants.provincial_bpa))
    d = result.details
    assert (d["V"], d["KP"]) == (D(v), D(kp))
    assert d["K1P"] == D(lowest) * D(tcp)
    assert d["K2P"] == D(lowest) * CREDIT_BASE
    assert d.get("K4P", D(0)) == D(k4p)
    expected_t4 = D(v) * D(58000) - D(kp) - D(lowest) * D(tcp) - D(lowest) * CREDIT_BASE - D(k4p)
    assert d["T4"] == expected_t4 and cents(d["T4"]) == D(t4)
    assert result.t2 == d["T4"]  # no surtax / premium / reduction in a generic province
    # T4 keeps full precision; only T2 ÷ P is rounded (YT: 2,321.4137 ÷ 26 = 89.285 → 89.29)
    assert result.per_period == D(per) == cents(expected_t4 / 26)
    assert result.code == "provincial_tax" and result.jurisdiction == province
    assert result.total == D(per) and result.warnings == ()
    assert trace.value("T2/P", "provincial") == D(per)


def test_trace_lists_every_variable_and_round_trips(seeded: Constants) -> None:
    constants = seeded[("AB", JANUARY)]
    result, trace = run(constants, calc_input("AB", tcp=D("22769")))
    names = [e.variable for e in trace.step("provincial")]
    # K5P: Alberta's supplemental credit (N-04-T15) — 0 here
    assert names == ["A", "V", "KP", "TCP", "K1P", "K2P", "K5P", "T4", "T2", "T2/P"]
    k2p = trace.get("K2P", "provincial")
    assert k2p is not None and k2p.edition == "T4127 January 2026"
    assert k2p.working == (
        "0.08 × min(26 × 129.30 × 0.0495 ÷ 0.0595, 3,519.45) + 0.08 × min(26 × 37.62, 1,123.07)"
    )
    assert entry(trace, "T4").formula == "T4127 Option 1 — T4 (basic provincial tax)"
    assert Trace.from_json(json.loads(json.dumps(trace.to_json()))) == trace
    assert set(result.details) == set(names)


def test_k2p_maxima_and_pensionable_months(seeded: Constants) -> None:
    constants = seeded[("SK", JANUARY)]
    # High earner, monthly: 12 × 400.00 × 0.0495 ÷ 0.0595 = 3,993.28 → cap 3,519.45;
    # 12 × 120.00 = 1,440.00 → cap 1,123.07. K2P = 0.105 × (3,519.45 + 1,123.07) = 487.4646
    result, _trace = run(
        constants,
        calc_input("SK", periods=12, tcp=D("19491")),
        contributions("400.00", "120.00"),
        a="150000",
    )
    assert result.details["K2P"] == D("0.105") * (D("3519.45") + D("1123.07"))
    # 150,000 is in SK's second bracket (53,463 – 152,750): V 0.125, KP 1,069
    # T4 = 0.125 × 150,000 − 1,069 − 0.105 × 19,491 − 487.4646 = 15,146.9804 → ÷ 12 = 1,262.25
    assert result.details["T4"] == D("15146.9804")
    assert result.per_period == D("1262.25")
    # PM = 6 (pensionable half the year): the base maximum is pro-rated, 3,519.45 × 6 ÷ 12
    # = 1,759.73 (rounded to the cent when derived, ADR-0016)
    half, _trace = run(
        constants,
        calc_input("SK", periods=12, tcp=D("19491"), pensionable_months=6),
        contributions("400.00", "120.00"),
        a="150000",
    )
    assert half.details["K2P"] == D("0.105") * (D("1759.73") + D("1123.07"))


def test_k3p_other_credits_reduce_t4(seeded: Constants) -> None:
    constants = seeded[("NU", JANUARY)]
    base, _t = run(constants, calc_input("NU", tcp=D("19274")))
    more, _t = run(
        constants,
        calc_input("NU", tcp=D("19274"), extra={"provincial_other_credits": D("260.00")}),
    )
    assert more.details["K3P"] == D("260.00")
    assert more.details["T4"] == base.details["T4"] - D("260.00")
    # (1,497.0435 − 260) ÷ 26 = 47.578… → 47.58
    assert more.per_period == D("47.58")


def test_negative_t4_is_zero(seeded: Constants) -> None:
    constants = seeded[("AB", JANUARY)]
    # A 20,000: 0.08 × 20,000 = 1,600 < K1P 1,821.52 → T4 = 0 (T4127: "if negative, T4 = 0")
    result, _t = run(constants, calc_input("AB", tcp=D("22769")), a="20000")
    assert result.details["T4"] == D(0) and result.t2 == D(0) and result.per_period == D(0)
    zero_a, _t = run(constants, calc_input("AB", tcp=D("22769")), a="-500")
    assert zero_a.details["A"] == D(0) and zero_a.total == D(0)


def test_no_provincial_tax_when_not_withheld_or_td1_exempt(seeded: Constants) -> None:
    constants = seeded[("NB", JANUARY)]
    contractor, trace = run(constants, calc_input("NB", tcp=D("13396"), withhold_tax=False))
    assert contractor.total == D(0)
    assert entry(trace, "T2").note == "payroll.calc.tax_not_withheld"
    exempt, trace = run(constants, calc_input("NB", tcp=D("13396"), exempt=True))
    assert exempt.total == D(0)
    assert entry(trace, "T2").note == "payroll.calc.provincial_td1_exempt"


def test_defaulted_claim_is_flagged_in_the_trace(seeded: Constants) -> None:
    constants = seeded[("NT", JANUARY)]
    _r, trace = run(constants, calc_input("NT", tcp=D("17842"), defaulted=True))
    assert entry(trace, "TCP").note == "people.td1.missing"


def test_july_edition_is_used_for_a_july_pay_date(seeded: Constants) -> None:
    constants = seeded[("AB", JULY)]
    result, trace = run(constants, calc_input("AB", tcp=D("22769"), pay_date=JULY))
    assert result.per_period == D("96.79")
    assert entry(trace, "T4").edition == "T4127 July 2026"


def test_a_missing_base_rate_is_named(seeded: Constants) -> None:
    constants = seeded[("AB", JANUARY)]
    plan: PensionPlan = replace(constants.pension, base_rate=None)
    with pytest.raises(PayrollError) as raised:
        run(replace(constants, pension=plan), calc_input("AB", tcp=D("22769")))
    assert "CPP base_rate" in str(raised.value)
    assert raised.value.error_dict["edition"][0].code == "payroll.constants.missing"
