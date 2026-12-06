"""N-08-T19 — amendment flow: a change after generation → an amended slip, a new XML with the
amendment code, history.

Acceptance (amended XML validates): the amended return is validated against the CRA schema when
the official bundle is installed (N-08-T02 — not here: the CRA check skips); its structure is
validated against the TEST-ONLY schema of N-08-T15. Also: in-place correction while open, the
reviewed lock, reason required, nothing-changed / zero refusals, cancel (filed → C slip, open →
removed), the year moved to amended, amended Summary, history with the filings that carried
each slip, only unfiled A / C slips in the next amended return.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import xmlschema
from django.core.exceptions import ValidationError
from lxml import etree

from numo9.tenancy.context import org_context
from numo9.yearend import xsd
from numo9.yearend.amendments import cancel_slip, change_slip, file_amendments, history
from numo9.yearend.filings import generate_filing
from numo9.yearend.models import ReportType, Slip, SlipSummary, SlipType, SlipYearStatus
from numo9.yearend.validation import validate_filing
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db
TEST_SCHEMA = Path(__file__).parent / "fixtures" / "yearend" / "t4_test_schema.xsd"


@pytest.fixture
def ctx() -> dict[str, Any]:
    data = filing_org()
    year = data["year"]
    data["t4_maya"] = slip(
        year,
        slip_type=SlipType.T4,
        worker=data["maya"],
        province="ON",
        boxes=MAYA_T4,
        details=T4_DETAILS,
    )
    data["t4_luc"] = slip(
        year,
        slip_type=SlipType.T4,
        worker=data["luc"],
        province="QC",
        boxes=LUC_T4,
        details=T4_DETAILS,
    )
    return data


def generated(ctx: dict[str, Any]) -> Any:
    year = ctx["year"]
    filing = generate_filing(year, SlipType.T4)
    with org_context(ctx["org"]):
        year.transition(SlipYearStatus.REVIEWED)
        year.transition(SlipYearStatus.GENERATED)
    return filing


def test_open_year_corrects_in_place(ctx: dict[str, Any]) -> None:
    fixed = change_slip(ctx["t4_maya"], boxes={**MAYA_T4, "14": "68100.00"})
    assert fixed.pk == ctx["t4_maya"].pk and fixed.report_type == ReportType.ORIGINAL
    assert fixed.boxes["14"] == "68100.00"
    with org_context(ctx["org"]):
        summary = SlipSummary.objects.get(slip_type=SlipType.T4, is_current=True)
    assert summary.totals["14"] == "120100.00" and summary.report_type == ReportType.ORIGINAL
    assert cancel_slip(ctx["t4_luc"]) is None
    with org_context(ctx["org"]):
        assert not Slip.objects.filter(pk=ctx["t4_luc"].pk, deleted_at__isnull=True).exists()


def test_reviewed_year_is_locked(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        ctx["year"].transition(SlipYearStatus.REVIEWED)
    with pytest.raises(ValidationError) as refused:
        change_slip(ctx["t4_maya"], boxes={**MAYA_T4, "14": "1.00"})
    assert refused.value.error_dict["status"][0].code == "yearend.slip_year.reviewed"


def test_change_after_generation_amends_and_files(ctx: dict[str, Any]) -> None:
    original = generated(ctx)
    with pytest.raises(ValidationError) as no_reason:
        change_slip(ctx["t4_maya"], boxes={**MAYA_T4, "14": "68500.00"})
    assert no_reason.value.error_dict["reason"][0].code == "yearend.slip.reason"
    with pytest.raises(ValidationError) as same:
        change_slip(ctx["t4_maya"], boxes=dict(MAYA_T4), reason="Check")
    assert same.value.error_dict["boxes"][0].code == "yearend.slip.unchanged"
    with pytest.raises(ValidationError) as zero:
        change_slip(ctx["t4_maya"], boxes={}, reason="Wrong")
    assert zero.value.error_dict["boxes"][0].code == "yearend.slip.zero"
    amended = change_slip(
        ctx["t4_maya"], boxes={**MAYA_T4, "14": "68500.00"}, reason="Bonus missed in December"
    )
    assert amended.report_type == ReportType.AMENDED and amended.replaces_id == ctx["t4_maya"].pk
    assert amended.is_current and amended.reason == "Bonus missed in December"
    with org_context(ctx["org"]):
        ctx["t4_maya"].refresh_from_db()
        ctx["year"].refresh_from_db()
        summary = SlipSummary.objects.get(slip_type=SlipType.T4, is_current=True)
    assert not ctx["t4_maya"].is_current
    assert ctx["year"].status == SlipYearStatus.AMENDED
    assert summary.report_type == ReportType.AMENDED and summary.totals["14"] == "120500.00"
    with pytest.raises(ValidationError) as replaced:
        change_slip(ctx["t4_maya"], boxes={**MAYA_T4, "14": "1.00"}, reason="x")
    assert replaced.value.error_dict["slip"][0].code == "yearend.slip.not_current"
    cancelled = cancel_slip(ctx["t4_luc"], reason="Issued in error")
    assert cancelled is not None and cancelled.report_type == ReportType.CANCELLED

    filing = file_amendments(ctx["year"], SlipType.T4, note="Bonus; slip issued in error")
    root = etree.fromstring(filing.xml.encode())
    assert root.findtext("T619/rpt_tcd") == "A"
    assert [s.findtext("rpt_tcd") for s in root.findall("Return/T4/T4Slip")] == ["A", "C"]
    assert root.findtext("Return/T4/T4Summary/rpt_tcd") == "A"
    if not xsd.read_manifest(2026).installed:
        assert filing.valid is None  # not validated: the CRA bundle is not installed
    # the amended XML is well-formed for the return structure (TEST-ONLY schema, not the CRA's)
    report = validate_filing(filing, schema=xmlschema.XMLSchema(str(TEST_SCHEMA)), version="test")
    assert report.valid, [i.message for i in report.issues]

    chain = history(amended)
    assert [(e.slip.report_type, [f.reference for f in e.filings]) for e in chain] == [
        (ReportType.ORIGINAL, [original.reference]),
        (ReportType.AMENDED, [filing.reference]),
    ]
    # a second change → a second amended slip, alone in the next amended return
    again = change_slip(amended, boxes={**MAYA_T4, "14": "68600.00"}, reason="Rounding")
    second = file_amendments(ctx["year"], SlipType.T4)
    assert [s["id"] for s in second.slips] == [str(again.public_id)]
    assert [e.slip.report_type for e in history(ctx["t4_maya"])] == [
        ReportType.ORIGINAL,
        ReportType.AMENDED,
        ReportType.AMENDED,
    ]


def test_amended_xml_validates_against_the_official_cra_schema(ctx: dict[str, Any]) -> None:
    """The acceptance of N-08-T19 — runs once the official package is installed (N-08-T02)."""
    if not xsd.read_manifest(2026).installed:
        pytest.skip("official CRA package xmlschm1-27-1.zip not installed yet (xsd/2026/README.md)")
    generated(ctx)
    change_slip(ctx["t4_maya"], boxes={**MAYA_T4, "14": "68500.00"}, reason="Bonus")
    filing = file_amendments(ctx["year"], SlipType.T4)
    assert filing.valid is True, filing.validation
