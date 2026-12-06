"""N-02-T06 — pre-flight checks of a pay run: each check returns a code, a message and a fix URL.

TD1 missing (behind the M-04-T04 seam), SIN missing / invalid / temporary expired, terminated
with hours, negative net, missing GL mapping (numo9.payroll.glmap.problems), bank missing for a
direct-deposit employee, province change during the period, no payroll tables in force (N-04-T19,
tests/test_payroll_calc_orchestrator.py); passes listed for the clean rules.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest

from numo9.payroll import preflight
from numo9.payroll.models import PayItemKind, PayRunType
from numo9.payroll.population import create_regular_run
from numo9.payroll.runs import add_item
from numo9.people import pii
from numo9.people.provinces import change_province
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.payroll_run_helpers import PERIOD, chart_org, employee, line, run, schedule
from tests.people_helpers import SIN_A, SIN_B, SIN_TEMP, worker

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def editions(db: Any) -> None:
    """The 2026 payroll tables are in force (the tables_missing rule passes — N-04-T19)."""
    import io

    from django.core.management import call_command

    from numo9.payroll import constants as constants_module

    constants_module.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())


@pytest.fixture
def td1_for_all() -> Iterator[None]:
    """Everyone has a TD1 (what M-04-T04's lookup will say once TD1s are entered)."""
    saved = list(preflight.TD1_LOOKUP)
    preflight.register_td1_lookup(lambda worker, day: True)
    yield
    preflight.TD1_LOOKUP[:] = saved


def _with_sin(org: Organisation, person: Any, sin: str, expiry: dt.date | None = None) -> Any:
    with org_context(org):
        pii.set_sin(person, sin)
        person.sin_expiry = expiry
        person.save()
    return person


def _clean_run(org: Organisation) -> Any:
    sched = schedule(org)
    maya = employee(org, sched, "Maya", "Chen")
    omar = employee(org, sched, "Omar", "Haddad", annual_salary=Decimal("92500.00"))
    _with_sin(org, maya, SIN_A)
    _with_sin(org, omar, SIN_B)
    return create_regular_run(sched, *PERIOD)


def _line_of(pay_run: Any, first: str) -> Any:
    with org_context(pay_run.organisation):
        return pay_run.lines.select_related("worker").get(worker__legal_first_name=first)


def _by_code(result: preflight.Preflight, code: str) -> list[preflight.Check]:
    return [c for c in result.checks if c.code == code]


def test_a_clean_run_passes_every_rule(td1_for_all: None) -> None:
    org = chart_org()
    result = preflight.run_preflight(_clean_run(org))
    assert result.ok and result.blocking == [] and result.warnings == []
    assert [c.severity for c in result.checks] == ["passed"] * len(preflight.RULES)
    assert result.codes() == [f"payroll.preflight.{rule}" for rule in preflight.RULES]
    assert _by_code(result, "payroll.preflight.sin_invalid")[0].message == (
        "SINs pass the CRA check digit (2 employees)."
    )
    body = result.as_dict()
    assert body["ok"] is True and body["blocking"] == 0 and len(body["checks"]) == 10


def test_td1_missing_without_td1_records_is_a_warning() -> None:
    org = chart_org()
    pay_run = _clean_run(org)
    result = preflight.run_preflight(pay_run)
    td1 = _by_code(result, "payroll.preflight.td1_missing")
    assert [c.worker["name"] for c in td1 if c.worker] == ["Maya Chen", "Omar Haddad"]
    first = td1[0]
    assert first.severity == "check"  # the default claim applies (M-04-T06): never a block
    assert first.message.startswith("Maya Chen has no TD1 on file.")
    assert first.fix_url is not None and first.fix_url.startswith(
        f"/o/{org.public_id}/people/employees/{first.worker['id']}?tab=tax&return="  # type: ignore[index]
    )
    assert f"%2Fpayroll%2Fruns%2F{pay_run.public_id}" in first.fix_url


def test_td1_seam_asks_the_registered_lookup() -> None:
    saved = list(preflight.TD1_LOOKUP)
    try:
        preflight.register_td1_lookup(lambda worker, day: worker.legal_first_name == "Maya")
        org = chart_org()
        result = preflight.run_preflight(_clean_run(org))
        td1 = _by_code(result, "payroll.preflight.td1_missing")
        assert [c.worker["name"] for c in td1 if c.worker] == ["Omar Haddad"]
    finally:
        preflight.TD1_LOOKUP[:] = saved


def test_sin_missing_invalid_and_expired_temporary(td1_for_all: None) -> None:
    org = chart_org()
    sched = schedule(org)
    employee(org, sched, "Ryan", "OConnor")  # no SIN
    bad = employee(org, sched, "Lena", "Park")
    _with_sin(org, bad, "046454287")  # check digit fails
    temp = employee(org, sched, "Ivan", "Petrov")
    _with_sin(org, temp, SIN_TEMP, expiry=dt.date(2026, 12, 1))  # expires before Dec 11
    result = preflight.run_preflight(create_regular_run(sched, *PERIOD))
    missing = _by_code(result, "payroll.preflight.sin_missing")
    assert [c.worker["name"] for c in missing if c.worker] == ["Ryan OConnor"]
    assert missing[0].severity == "fix" and "?tab=overview" in (missing[0].fix_url or "")
    invalid = _by_code(result, "payroll.preflight.sin_invalid")
    assert [c.worker["name"] for c in invalid if c.worker] == ["Lena Park", "Ivan Petrov"]
    assert "CRA check digit" in invalid[0].message
    assert "expired on 2026-12-01" in invalid[1].message
    assert invalid[1].params == {"expiry": "2026-12-01"}


def test_terminated_before_the_period_with_hours(td1_for_all: None) -> None:
    org = chart_org()
    sched = schedule(org)
    gone = worker(
        org,
        legal_first_name="Tom",
        legal_last_name="Gray",
        email="tom@mapleandpine.ca",
        status="terminated",
        termination_date=dt.date(2026, 11, 13),
    )
    _with_sin(org, gone, SIN_A)
    pay_run = run(org, sched)
    line(pay_run, gone, [(PayItemKind.EARNING, "hourly", "450.00")], hours=Decimal("18"))
    result = preflight.run_preflight(pay_run)
    check = _by_code(result, "payroll.preflight.terminated_with_hours")
    assert len(check) == 1 and check[0].severity == "fix"
    assert "terminated on 2026-11-13" in check[0].message
    assert check[0].fix_url == (
        f"/o/{org.public_id}/payroll/runs/{pay_run.public_id}?step=2&worker={gone.public_id}"
    )
    # A termination run may pay them: not a problem there.
    final = run(org, None, run_type=PayRunType.TERMINATION)
    line(final, gone, [(PayItemKind.EARNING, "hourly", "450.00")], hours=Decimal("18"))
    assert _by_code(preflight.run_preflight(final), "payroll.preflight.terminated_with_hours")[
        0
    ].severity == ("passed")


def test_negative_net_blocks_except_in_a_correction_run(td1_for_all: None) -> None:
    org = chart_org()
    pay_run = _clean_run(org)
    maya = _line_of(pay_run, "Maya")
    add_item(maya, kind=PayItemKind.DEDUCTION, code="advance", amount=Decimal("5000.00"))
    result = preflight.run_preflight(pay_run)
    negative = _by_code(result, "payroll.preflight.negative_net")
    assert len(negative) == 1 and negative[0].severity == "fix"
    assert negative[0].params["net"] == "-2384.62"
    assert "Maya Chen's net pay is negative (-2384.62)" in negative[0].message
    correction = run(org, None, run_type=PayRunType.CORRECTION, note="Overpayment")
    line(correction, maya.worker, [(PayItemKind.EARNING, "salary", "-100.00")])
    found = _by_code(preflight.run_preflight(correction), "payroll.preflight.negative_net")
    assert found[0].severity == "passed"


def test_missing_gl_mapping_from_glmap_problems(td1_for_all: None) -> None:
    org = Organisation.objects.create(name="No chart Ltd.")  # nothing mapped, no chart
    pay_run = _clean_run(org)
    gl = _by_code(preflight.run_preflight(pay_run), "payroll.preflight.gl_mapping")
    assert gl and all(c.severity == "fix" for c in gl)
    assert gl[0].message == (
        "No account is mapped for “Gross wages expense”. Map it in Payroll settings › GL mapping."
    )
    assert gl[0].params == {"reason": "payroll.glmap.missing"}
    assert gl[0].fix_url == (
        f"/o/{org.public_id}/payroll/settings?return="
        f"%2Fo%2F{org.public_id}%2Fpayroll%2Fruns%2F{pay_run.public_id}#gl-mapping"
    )


def test_bank_missing_for_direct_deposit_is_a_check(td1_for_all: None) -> None:
    org = chart_org()
    pay_run = _clean_run(org)
    maya = _line_of(pay_run, "Maya").worker
    with org_context(org):
        maya.pay_method = "direct_deposit"
        maya.save()
    result = preflight.run_preflight(pay_run)
    bank = _by_code(result, "payroll.preflight.bank_missing")
    assert len(bank) == 1 and bank[0].severity == "check" and result.ok
    assert bank[0].message == "Maya Chen is paid by direct deposit but has no bank details."
    assert "?tab=bank&return=" in (bank[0].fix_url or "")
    with org_context(org):
        pii.set_bank(maya, "004", "12345", "1234567")
        maya.save()
    assert _by_code(preflight.run_preflight(pay_run), "payroll.preflight.bank_missing")[
        0
    ].severity == ("passed")


def test_province_change_during_the_period_is_a_check(td1_for_all: None) -> None:
    org = chart_org()
    pay_run = _clean_run(org)
    julien = _line_of(pay_run, "Omar").worker
    with org_context(org):
        change_province(julien, "QC", dt.date(2026, 11, 30))
    result = preflight.run_preflight(pay_run)
    moved = _by_code(result, "payroll.preflight.province_change")
    assert len(moved) == 1 and moved[0].severity == "check"
    assert "changed on 2026-11-30 (ON → QC)" in moved[0].message
    assert moved[0].params == {"date": "2026-11-30", "before": "ON", "after": "QC"}
    # Problems come before passes, blocking ones first.
    severities = [c.severity for c in result.checks]
    assert severities == sorted(severities, key=["fix", "check", "passed"].index)


def test_every_check_has_code_message_and_fix_url() -> None:
    org = Organisation.objects.create(name="Everything wrong Ltd.")
    sched = schedule(org)
    person = employee(org, sched, "Ryan", "OConnor")
    with org_context(org):
        person.pay_method = "direct_deposit"
        person.save()
    result = preflight.run_preflight(create_regular_run(sched, *PERIOD))
    problems = [c for c in result.checks if c.severity != "passed"]
    assert {c.code for c in problems} >= {
        "payroll.preflight.td1_missing",
        "payroll.preflight.sin_missing",
        "payroll.preflight.gl_mapping",
        "payroll.preflight.bank_missing",
    }
    for check in problems:
        assert check.code.startswith("payroll.preflight.")
        assert check.message and check.fix_url and check.fix_url.startswith("/o/")
