"""N-04-T04 — calculation trace object (variable, value, formula ref, edition) and output DTOs.

Acceptance (unit): the trace is serialisable to JSON. Also: exact round trip of every value type,
look-ups, the result's items (codes the GL mapping knows, zeros left out, CPP vs QPP codes,
Quebec tax code), ``CalcResult.as_dict`` JSON-ready, and the provincial seam (its signature, as
filled by N-04-T12 … T16).
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from typing import Any, cast

from numo9.payroll.glmap import EMPLOYER_CODES, STATUTORY_CODES
from numo9.payroll.statutory import provincial
from numo9.payroll.statutory.dto import (
    CalcInput,
    CalcResult,
    Contributions,
    Exemptions,
    FederalTax,
    ProvincialTax,
)
from numo9.payroll.statutory.trace import CPP, FEDERAL, Trace, TraceEntry, money, number

D = Decimal
EDITION = "T4127 July 2026"


def sample() -> Trace:
    trace = Trace(7, EDITION)
    trace.add(CPP, "PI", D("2615.38"), "T4127 Option 1 — PI (pensionable earnings)")
    trace.add(
        CPP,
        "C",
        D("147.29"),
        "T4127 Option 1 — C (CPP contribution)",
        working="0.0595 × (2,615.38 − 134.62)",
    )
    trace.add(CPP, "PM", 12, "T4127 Option 1 — PM (pensionable months)")
    trace.add(CPP, "exempt", False, "CPP exemption")
    trace.add(FEDERAL, "claim_code", "1", "TD1 claim code")
    trace.add(FEDERAL, "LCF", None, "T4127 Option 1 — LCF", note="payroll.calc.no_lsvcc")
    return trace


def test_trace_is_serialisable_to_json_and_round_trips() -> None:
    trace = sample()
    text = json.dumps(trace.to_json())  # plain JSON: no Decimal, no float
    data = json.loads(text)
    assert data["edition"] == {"id": 7, "name": EDITION}
    first = data["entries"][1]
    assert first == {
        "step": "cpp",
        "variable": "C",
        "value": "147.29",
        "type": "decimal",
        "formula": "T4127 Option 1 — C (CPP contribution)",
        "edition": EDITION,
        "working": "0.0595 × (2,615.38 − 134.62)",
        "note": "",
    }
    back = Trace.from_json(data)
    assert back == trace
    assert [type(e.value) for e in back] == [Decimal, Decimal, int, bool, str, type(None)]


def test_lookups() -> None:
    trace = sample()
    assert trace.value("C") == D("147.29") and trace.value("C", FEDERAL) is None
    assert isinstance(trace.get("PI"), TraceEntry) and trace.get("nope") is None
    assert [e.variable for e in trace.step(CPP)] == ["PI", "C", "PM", "exempt"]
    assert trace.notes() == ["payroll.calc.no_lsvcc"] and len(trace) == 6
    assert trace.add(CPP, "X", D("1.5"), "x") == D("1.5")


def test_working_helpers() -> None:
    assert money(D("2615.384")) == "2,615.38"
    assert (number(D("0.059500")), number(D("74600.00")), number(D("26"))) == (
        "0.0595",
        "74600",
        "26",
    )


def inputs(**fields: Any) -> CalcInput:
    values: dict[str, Any] = {"pay_date": dt.date(2026, 12, 11), "province": "ON", "periods": 26}
    return CalcInput(**{**values, **fields})


def test_items_use_the_gl_codes_and_skip_zeros() -> None:
    result = CalcResult(
        inputs=inputs(),
        contributions=Contributions(
            pension=D("147.29"),
            ei=D("42.63"),
            pension_employer=D("147.29"),
            ei_employer=D("59.68"),
            maxima_reached=("cpp2",),
        ),
        federal=FederalTax(per_period=D("250.10"), additional=D("25.00")),
        provincial=ProvincialTax(jurisdiction="ON", per_period=D("120.40")),
        trace=sample(),
        edition_id=7,
        edition_name=EDITION,
    )
    assert result.items() == [
        ("statutory", "cpp", D("147.29")),
        ("statutory", "ei", D("42.63")),
        ("statutory", "federal_tax", D("275.10")),
        ("statutory", "provincial_tax", D("120.40")),
        ("employer", "cpp_employer", D("147.29")),
        ("employer", "ei_employer", D("59.68")),
    ]
    for kind, code, _amount in result.items():
        assert code in (STATUTORY_CODES if kind == "statutory" else EMPLOYER_CODES)
    assert result.employee_total == D("585.42") and result.employer_total == D("206.97")
    data = json.loads(json.dumps(result.as_dict()))
    assert data["federal"]["per_period"] == "250.10"
    assert data["contributions"]["maxima_reached"] == ["cpp2"]
    assert data["items"][0] == ["statutory", "cpp", "147.29"]
    assert Trace.from_json(data["trace"]) == result.trace
    assert CalcInput.from_dict(data["inputs"]) == result.inputs


def test_quebec_codes() -> None:
    result = CalcResult(
        inputs=inputs(province="QC", quebec=True),
        contributions=Contributions(
            plan="QPP", pension=D("150"), pension2=D("4"), qpip=D("9"), pension_employer=D("150")
        ),
        provincial=ProvincialTax(jurisdiction="QC", code="quebec_tax", per_period=D("200")),
    )
    codes = [code for _k, code, _a in result.items()]
    assert codes == ["qpp", "qpp2", "qpip", "quebec_tax", "qpp_employer"]
    for kind, code, _amount in result.items():
        assert code in (STATUTORY_CODES if kind == "statutory" else EMPLOYER_CODES)


def test_provincial_seam_dispatches_quebec_and_provinces() -> None:
    """The seam keeps its signature (N-04-T12 … T16 filled it): a worker paid without withholding
    gets no tax under the right code — Quebec tax for Quebec, provincial tax elsewhere — with
    the reason in the trace and no constant read."""
    nothing = cast(Any, None)  # the no-withholding path reads no constant
    for province, quebec, code, variable in (
        ("QC", True, "quebec_tax", "Y"),
        ("ON", False, "provincial_tax", "T2"),
    ):
        trace = Trace(1, EDITION)
        found = provincial.provincial_tax(
            inputs(province=province, quebec=quebec, exemptions=Exemptions(withhold_tax=False)),
            nothing,
            Contributions(),
            FederalTax(),
            trace,
        )
        assert (found.jurisdiction, found.code, found.total) == (province, code, D("0"))
        assert found.warnings == ()
        entry = trace.get(variable, "provincial")
        assert entry is not None and entry.note == "payroll.calc.tax_not_withheld"
