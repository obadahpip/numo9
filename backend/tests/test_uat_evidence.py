"""T-02-T28 — automated evidence pull: CI results attached to the UAT rows they prove.

Acceptance: rows show a linked green test run. With the JUnit fixtures (pytest and Playwright
reports as CI writes them): a row whose script names a test file gets that file's results
(matched by file), a row whose ref a test is tagged with gets it (``uat_ref`` property from
``@pytest.mark.gap`` / ``@pytest.mark.uat``, or ``@gap-27`` in a Playwright title); a newer run
replaces the result; signed runs are untouched; the API shows the results and a green summary;
the conftest writes the marker refs into the JUnit report.
"""

from __future__ import annotations

import datetime as dt
import io
from pathlib import Path

import pytest
from django.core.management import CommandError, call_command
from django.utils import timezone

from numo9.audit.models import AuditEvent
from numo9.uat.evidence import attach, parse_junit
from numo9.uat.models import UATRow, UATRun, UATTestResult
from tests.workspace_helpers import user

FIXTURES = Path(__file__).parent / "fixtures" / "uat"
PYTEST_XML = FIXTURES / "junit_pytest.xml"
PLAYWRIGHT_XML = FIXTURES / "junit_playwright.xml"
RUN_URL = "https://github.com/obadahpip/numo9/actions/runs/4242"


def _run(name: str = "Phase 5 UAT", **fields: object) -> UATRun:
    run = UATRun.objects.create(name=name, phase=5, **fields)
    specs = [
        ("A-05-AC1", "A", "Automated: `backend/tests/test_orgsettings_lock_hooks.py`"),
        ("D-03b-AC1", "D", "Automated: `backend/tests/test_invoice_revision_golden.py`"),
        ("D-03b-AC2", "D", ""),
        ("F-01-AC1", "F", "Automated: `frontend/e2e/gap-27.spec.ts`"),
        ("gap-27", "GAP", ""),
    ]
    for n, (ref, component, data) in enumerate(specs):
        UATRow.objects.create(
            run=run,
            ref=ref,
            component=component,
            deliverable="" if component == "GAP" else ref.rsplit("-AC", 1)[0],
            kind="gap" if component == "GAP" else "criterion",
            criterion=f"criterion {ref}",
            test_data=data,
            position=n,
        )
    return run


def test_parse_junit_files_outcomes_and_tags() -> None:
    with PYTEST_XML.open("rb") as stream:
        cases = {case.test_id: case for case in parse_junit(stream, "pytest")}
    lock = cases["tests.test_orgsettings_lock_hooks::test_posting_before_the_lock_is_refused"]
    assert (lock.file, lock.outcome) == ("backend/tests/test_orgsettings_lock_hooks.py", "passed")
    golden = cases["tests.test_invoice_revision_golden.TestGolden::test_golden_101_to_101_1"]
    assert golden.file == "backend/tests/test_invoice_revision_golden.py"
    assert golden.outcome == "failed"
    assert cases["tests.test_banking_cash_teardown::test_teardown_journals_blocked"].refs == {
        "gap-27",
        "gap-33",
    }
    skipped = cases["tests.test_unrelated::test_something[D-03b-AC2]"]
    assert skipped.outcome == "skipped" and skipped.refs == {"D-03b-AC2"}
    with PLAYWRIGHT_XML.open("rb") as stream:
        browser = parse_junit(stream, "playwright")
    assert browser[0].file == "frontend/e2e/gap-27.spec.ts" and browser[0].refs == {"gap-27"}
    with pytest.raises(ValueError):
        parse_junit(io.BytesIO(b"<testsuite/>"), "jest")
    entity = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><testsuite>&a;</testsuite>'
    with pytest.raises(Exception, match="(?i)entit"):
        parse_junit(io.BytesIO(entity), "pytest")


@pytest.mark.django_db
def test_rows_show_a_linked_green_run() -> None:
    run = _run()
    with PYTEST_XML.open("rb") as stream:
        cases = parse_junit(stream, "pytest")
    with PLAYWRIGHT_XML.open("rb") as stream:
        cases += parse_junit(stream, "playwright")
    result = attach(cases, [run], run_url=RUN_URL, commit="abc1234")
    assert result.rows == 5
    lock_row = run.rows.get(ref="A-05-AC1")
    assert [(r.outcome, r.matched_by) for r in lock_row.test_results.all()] == [
        ("passed", "file"),
        ("passed", "file"),
    ]
    golden = run.rows.get(ref="D-03b-AC1").test_results.get()
    assert golden.outcome == "failed" and golden.run_url == RUN_URL and golden.commit == "abc1234"
    assert run.rows.get(ref="D-03b-AC2").test_results.get().matched_by == "tag"
    gap = run.rows.get(ref="gap-27")
    assert {(r.source, r.matched_by) for r in gap.test_results.all()} == {
        ("pytest", "tag"),
        ("playwright", "tag"),
    }
    assert run.rows.get(ref="F-01-AC1").test_results.get().source == "playwright"
    # results never change the tester's status
    assert set(run.rows.values_list("status", flat=True)) == {"not_started"}
    event = AuditEvent.platform_events.get(action="uat.results.attached")
    assert event.meta["rows"] == 5 and event.meta["run_url"] == RUN_URL

    # a newer CI run replaces the result (the golden test now passes)
    fixed = PYTEST_XML.read_bytes().replace(
        b'<failure message="AR changed by -112.99">assert ...</failure>', b""
    )
    attach(parse_junit(io.BytesIO(fixed), "pytest"), [run], run_url=RUN_URL + "1")
    golden = run.rows.get(ref="D-03b-AC1").test_results.get()
    assert golden.outcome == "passed" and golden.run_url.endswith("42421")
    assert UATTestResult.objects.filter(row__run=run).count() == 7


@pytest.mark.django_db
def test_signed_runs_are_untouched_and_the_command() -> None:
    signer = user("owner@profitex.ca")
    signed = _run(
        "Phase 4 UAT", status="signed", signed_by=signer, signed_at=timezone.now(), signed_name="O"
    )
    open_run = _run()
    out = io.StringIO()
    call_command(
        "uat_attach_results",
        "--junit",
        str(PYTEST_XML),
        "--source",
        "pytest",
        "--run-url",
        RUN_URL,
        "--commit",
        "abc1234",
        stdout=out,
    )
    assert "5 test results" in out.getvalue() and "Phase 5 UAT" in out.getvalue()
    assert not UATTestResult.objects.filter(row__run=signed).exists()
    assert UATTestResult.objects.filter(row__run=open_run).exists()
    with pytest.raises(CommandError, match="No UAT run named"):
        call_command(
            "uat_attach_results", "--junit", str(PYTEST_XML), "--source", "pytest", "--run", "x"
        )
    with pytest.raises(CommandError, match="Can't read"):
        call_command("uat_attach_results", "--junit", "/nonexistent.xml", "--source", "pytest")


@pytest.mark.django_db(transaction=True)
def test_api_shows_the_results_and_a_green_summary() -> None:
    from tests.test_platform_lists import staff

    run = _run()
    with PLAYWRIGHT_XML.open("rb") as stream:
        attach(parse_junit(stream, "playwright"), [run], run_url=RUN_URL, commit="abc1234")
    body = staff("uat_tester").get(f"/api/v1/platform/uat/runs/{run.public_id}").json()
    rows = {row["ref"]: row for row in body["rows"]}
    assert rows["gap-27"]["automated"][0]["runner"] == "playwright"
    assert rows["gap-27"]["automated_summary"]["green"] is True
    assert rows["gap-27"]["automated_summary"]["run_url"] == RUN_URL
    assert rows["A-05-AC1"]["automated"] == []
    assert rows["A-05-AC1"]["automated_summary"]["green"] is False
    recorded = dt.datetime.fromisoformat(rows["gap-27"]["automated_summary"]["recorded_at"])
    assert recorded <= timezone.now()


def test_conftest_writes_marker_refs_to_junit() -> None:
    from tests.conftest import pytest_collection_modifyitems

    class Item:
        def __init__(self) -> None:
            self.user_properties: list[tuple[str, object]] = []
            self.marks = {
                "gap": [pytest.mark.gap("gap-27").mark],
                "uat": [pytest.mark.uat("F-01-AC1").mark],
            }

        def iter_markers(self, name: str) -> list[pytest.Mark]:
            return self.marks.get(name, [])

    item = Item()
    pytest_collection_modifyitems([item])  # type: ignore[list-item]
    assert item.user_properties == [("uat_ref", "gap-27"), ("uat_ref", "F-01-AC1")]
    # pytest writes user_properties as <property> elements: the parser reads them back
    report = (
        b'<testsuite><testcase classname="tests.test_x" name="test_tagged"><properties>'
        b'<property name="uat_ref" value="gap-27"/><property name="uat_ref" value="F-01-AC1"/>'
        b"</properties></testcase></testsuite>"
    )
    assert parse_junit(io.BytesIO(report), "pytest")[0].refs == {"gap-27", "F-01-AC1"}
