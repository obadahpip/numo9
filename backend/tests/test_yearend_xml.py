"""N-08-T14 — XML writer (lxml) for the T619 + T4 / T4A / T5 returns with their Summaries;
amended / cancelled report type codes.

Acceptance: XML generated. The T4 return is written from T4 slips created directly in the database
(the T4 aggregator, N-08-T05, is another deliverable): T619 transmittal, one slip per worker and
province with its amounts / other information / codes, Summary totals = Σ slips; T4A (worker and
business holders) and T5 (eligible dividends + interest); an amended return carries only the A / C
slips with an amended Summary; blocking problems refuse the filing; a missing SIN is written as
zeros with a warning; the stored filing keeps the document, its checksum and the slips in order.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from django.core.exceptions import ValidationError
from lxml import etree

from numo9.tenancy.context import org_context
from numo9.yearend.filings import generate_filing, next_reference
from numo9.yearend.models import (
    ReportType,
    Slip,
    SlipFiling,
    SlipType,
    SlipYearStatus,
    TransmitterSettings,
)
from numo9.yearend.xmlwriter import build_return
from tests.people_helpers import worker
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db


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
        details={**T4_DETAILS, "exempt_ei": False, "exempt_ppip": False},
    )
    return data


def tree(xml: bytes) -> Any:
    return etree.fromstring(xml)


def texts(node: Any, path: str) -> list[str]:
    return [n.text for n in node.findall(path)]


def test_t4_return_from_slips(ctx: dict[str, Any]) -> None:
    built = build_return(ctx["year"], SlipType.T4, reference="N9000001")
    assert built.blocking == []
    root = tree(built.xml)
    assert built.xml.startswith(b"<?xml version='1.0' encoding='UTF-8'?>")
    assert root.tag == "Submission"
    assert root.get("{http://www.w3.org/2001/XMLSchema-instance}noNamespaceSchemaLocation") == (
        "layout-topologie.xsd"
    )
    t619 = root.find("T619")
    assert [c.tag for c in t619] == [
        "sbmt_ref_id",
        "rpt_tcd",
        "trnmtr_nbr",
        "trnmtr_tcd",
        "summ_cnt",
        "lang_cd",
        "TRNMTR_NM",
        "TRNMTR_ADDR",
        "CNTC",
    ]
    assert t619.findtext("sbmt_ref_id") == "N9000001"
    assert t619.findtext("rpt_tcd") == "O" and t619.findtext("trnmtr_nbr") == "MM123456"
    assert t619.findtext("trnmtr_tcd") == "1" and t619.findtext("lang_cd") == "E"
    assert t619.findtext("CNTC/cntc_area_cd") == "416"
    assert t619.findtext("CNTC/cntc_phn_nbr") == "555-0100"
    assert t619.findtext("CNTC/cntc_extn_nbr") == "12"
    assert t619.findtext("CNTC/cntc_email_area") == "payroll@mapleandpine.ca"
    assert t619.findtext("TRNMTR_ADDR/pstl_cd") == "M5J2J5"
    slips = root.findall("Return/T4/T4Slip")
    assert [s.findtext("EMPE_NM/snm") for s in slips] == ["Chen", "Tremblay"]
    maya, luc = slips
    assert maya.findtext("sin") == "046454286" and maya.findtext("empe_nbr") == "E-0001"
    assert maya.findtext("bn") == "123456782RP0001"
    assert maya.findtext("rpt_tcd") == "O" and maya.findtext("empt_prov_cd") == "ON"
    assert maya.findtext("empr_dntl_ben_rpt_cd") == "1"
    assert maya.findtext("EMPE_ADDR/cntry_cd") == "CAN"
    amounts = {c.tag: c.text for c in maya.find("T4_AMT")}
    assert amounts == {
        "empt_incamt": "68000.00",
        "cpp_cntrb_amt": "4034.10",
        "cppe_cntrb_amt": "396.00",
        "empe_eip_amt": "1077.48",
        "itx_ddct_amt": "11250.40",
        "ei_insu_ern_amt": "65700.00",
        "cpp_qpp_ern_amt": "68000.00",
        "unn_dues_amt": "650.00",
    }
    assert {c.tag: c.text for c in maya.find("OTH_INFO")} == {"oth_tx_ben_amt": "1200.00"}
    assert luc.findtext("empt_prov_cd") == "QC"
    assert luc.findtext("T4_AMT/qpp_cntrb_amt") == "3302.00"
    assert luc.findtext("T4_AMT/qppe_cntrb_amt") == "120.00"
    assert luc.findtext("T4_AMT/prov_pip_amt") == "256.88"
    assert luc.find("OTH_INFO") is None
    summary = root.find("Return/T4/T4Summary")
    assert summary.findtext("bn") == "123456782RP0001"
    assert summary.findtext("EMPR_NM/l1_nm") == "Maple & Pine Supply Co. Ltd."
    assert summary.findtext("tx_yr") == "2026" and summary.findtext("slp_cnt") == "2"
    assert summary.findtext("rpt_tcd") == "O"
    totals = {c.tag: c.text for c in summary.find("T4_TAMT")}
    assert totals == {
        "tot_empt_incamt": "120000.00",
        "tot_empe_cpp_amt": "4034.10",
        "tot_empe_cppe_amt": "396.00",
        "tot_empe_eip_amt": "1763.88",
        "tot_itx_ddct_amt": "15450.40",
    }
    assert built.totals["14"] == sum((s.amounts()["14"] for s in built.slips), start=0)


def test_employer_contributions_come_from_the_stored_summary(ctx: dict[str, Any]) -> None:
    from numo9.yearend.summaries import save_summary

    summary = save_summary(ctx["year"], SlipType.T4)
    with org_context(ctx["org"]):
        summary.totals = {**summary.totals, "employer_cpp": "4034.10", "employer_ei": "2469.43"}
        summary.save()
    root = tree(build_return(ctx["year"], SlipType.T4).xml)
    assert root.findtext("Return/T4/T4Summary/T4_TAMT/tot_empr_cpp_amt") == "4034.10"
    assert root.findtext("Return/T4/T4Summary/T4_TAMT/tot_empr_eip_amt") == "2469.43"


def test_t4a_return_worker_and_business(ctx: dict[str, Any]) -> None:
    year = ctx["year"]
    contractor = worker(
        ctx["org"],
        legal_first_name="Ravi",
        legal_last_name="Singh",
        email="ravi@example.ca",
        sin="527000301",
    )
    slip(year, slip_type=SlipType.T4A, worker=contractor, boxes={"048": "9500.00"})
    slip(year, slip_type=SlipType.T4A, contact=ctx["supplier"], boxes={"048": "4500", "028": "120"})
    root = tree(build_return(year, SlipType.T4A).xml)
    slips = root.findall("Return/T4A/T4ASlip")
    by_kind = {("sin" if s.find("sin") is not None else "bn"): s for s in slips}
    person, business = by_kind["sin"], by_kind["bn"]
    assert person.findtext("RCPNT_NM/snm") == "Singh" and person.findtext("sin") == "527000301"
    assert person.findtext("payr_bn") == "123456782RP0001"
    assert person.findtext("T4A_AMT/fee_or_oth_srvc_amt") == "9500.00"
    assert business.findtext("RCPNT_CORP_NM/l1_nm") == "Lakeview Design Inc."
    assert business.findtext("rcpnt_bn") == "123456782RT0001"
    assert business.findtext("RCPNT_ADDR/cty_nm") == "Kingston"
    assert business.findtext("OTH_INFO/oth_incamt") == "120.00"
    summary = root.find("Return/T4A/T4ASummary")
    assert summary.findtext("payr_bn") == "123456782RP0001" and summary.findtext("slp_cnt") == "2"
    assert summary.findtext("T4A_TAMT/tot_fee_amt") == "14000.00"
    assert summary.findtext("T4A_TAMT/tot_oth_info_amt") == "120.00"


def test_t5_return(ctx: dict[str, Any]) -> None:
    year = ctx["year"]
    slip(
        year,
        slip_type=SlipType.T5,
        recipient=ctx["investor"],
        boxes={"24": "5000.00", "25": "6900.00", "26": "1036.37", "13": "500.00"},
        details={"recipient_type": "1", "currency": "CAD"},
    )
    root = tree(build_return(year, SlipType.T5).xml)
    t5 = root.find("Return/T5/T5Slip")
    assert t5.findtext("RCPNT_NM/snm") == "Okafor" and t5.findtext("sin") == "193456787"
    assert t5.findtext("rcpnt_tcd") == "1" and t5.findtext("crcy_cd") == "CAD"
    assert [c.tag for c in t5.find("T5_AMT")] == [
        "actl_elg_dvamt",
        "tx_elg_dvamt",
        "enhn_dvtc_amt",
        "cdn_int_amt",
    ]
    summary = root.find("Return/T5/T5Summary")
    assert summary.findtext("bn") == "123456782RZ0001"
    assert summary.findtext("T5_TAMT/tot_cdn_int_amt") == "500.00"


def test_amended_return_carries_a_and_c_slips(ctx: dict[str, Any]) -> None:
    year, org = ctx["year"], ctx["org"]
    original = generate_filing(year, SlipType.T4)
    assert original.reference == "N9000001" and original.report_type == ReportType.ORIGINAL
    assert [s["report_type"] for s in original.slips] == ["O", "O"]
    with org_context(org):
        year.transition(SlipYearStatus.REVIEWED)
        year.transition(SlipYearStatus.GENERATED)
        for old in (ctx["t4_maya"], ctx["t4_luc"]):
            old.is_current = False
            old.save(update_fields=["is_current", "updated_at"])
    slip(
        year,
        slip_type=SlipType.T4,
        worker=ctx["maya"],
        province="ON",
        boxes={**MAYA_T4, "14": "68500.00"},
        details=T4_DETAILS,
        report_type=ReportType.AMENDED,
        replaces=ctx["t4_maya"],
        reason="Bonus missed in December",
    )
    slip(
        year,
        slip_type=SlipType.T4,
        worker=ctx["luc"],
        province="QC",
        boxes={},
        report_type=ReportType.CANCELLED,
        replaces=ctx["t4_luc"],
        reason="Issued in error",
    )
    amended = generate_filing(year, SlipType.T4, ReportType.AMENDED, note="Bonus and error")
    assert amended.reference == "N9000002"
    root = tree(amended.xml.encode())
    assert root.findtext("T619/rpt_tcd") == "A"
    slips = root.findall("Return/T4/T4Slip")
    assert [(s.findtext("EMPE_NM/snm"), s.findtext("rpt_tcd")) for s in slips] == [
        ("Chen", "A"),
        ("Tremblay", "C"),
    ]
    assert slips[0].findtext("T4_AMT/empt_incamt") == "68500.00"
    # the cancelled slip carries the amounts it cancels
    assert slips[1].findtext("T4_AMT/empt_incamt") == "52000.00"
    summary = root.find("Return/T4/T4Summary")
    assert summary.findtext("rpt_tcd") == "A" and summary.findtext("slp_cnt") == "1"
    assert summary.findtext("fileamendmentnote") == "Bonus and error"
    assert summary.findtext("T4_TAMT/tot_empt_incamt") == "68500.00"
    with org_context(org):
        assert amended.summary is not None
        assert amended.summary.report_type == ReportType.AMENDED
    # nothing left to amend: a second amended return is refused
    with pytest.raises(ValidationError) as refused:
        generate_filing(year, SlipType.T4, ReportType.AMENDED)
    assert "There are no T4 slips to file." in str(refused.value)


def test_blocking_problems_refuse_the_filing(ctx: dict[str, Any]) -> None:
    org, year = ctx["org"], ctx["year"]
    with org_context(org):
        TransmitterSettings.objects.update(contact_email="")
        year.rz_account = ""
        year.save()
    built = build_return(year, SlipType.T4)
    assert [p.code for p in built.blocking] == ["yearend.xml.transmitter"]
    assert "contact_email" in built.blocking[0].message
    with pytest.raises(ValidationError) as refused:
        generate_filing(year, SlipType.T4)
    assert refused.value.error_dict["filing"][0].code == "yearend.filing.blocked"
    t5 = build_return(year, SlipType.T5)
    assert {p.code for p in t5.blocking} == {
        "yearend.xml.transmitter",
        "yearend.xml.account",
        "yearend.xml.no_slips",
    }
    with org_context(org):
        assert not SlipFiling.objects.exists()


def test_unmapped_box_blocks_and_missing_sin_warns(ctx: dict[str, Any]) -> None:
    org, year = ctx["org"], ctx["year"]
    with org_context(org):
        ctx["maya"].sin = ""
        ctx["maya"].save()
        Slip.objects.filter(pk=ctx["t4_maya"].pk).update(boxes={**MAYA_T4, "89": "10.00"})
    built = build_return(year, SlipType.T4)
    assert [(p.code, p.box) for p in built.blocking] == [("yearend.xml.unmapped_box", "89")]
    warnings = [p for p in built.problems if not p.blocking]
    assert [p.code for p in warnings] == ["yearend.xml.no_sin"]
    assert "Maya Chen" in warnings[0].message
    assert tree(built.xml).findtext("Return/T4/T4Slip/sin") == "000000000"


def test_stored_filing_and_text_limits(ctx: dict[str, Any]) -> None:
    org, year = ctx["org"], ctx["year"]
    with org_context(org):
        ctx["maya"].legal_last_name = "Chen-Montgomery-Wolfeschlegel"
        ctx["maya"].save()
        TransmitterSettings.objects.update(transmitter_number="123456782RP0001", language="F")
    filing = generate_filing(year, SlipType.T4)
    assert filing.sha256 == hashlib.sha256(filing.xml.encode()).hexdigest()
    assert filing.slip_count == 2 and filing.layout_version == 1
    assert [s["holder"] for s in filing.slips] == [
        f"worker:{ctx['maya'].pk}",
        f"worker:{ctx['luc'].pk}",
    ]
    assert filing.file_name == "T4-2026-O-N9000001.xml"
    assert [p["code"] for p in filing.problems] == ["yearend.xml.truncated"]
    root = tree(filing.xml.encode())
    assert root.findtext("Return/T4/T4Slip/EMPE_NM/snm") == "Chen-Montgomery-Wolf"
    assert root.find("T619/trnmtr_nbr") is None
    assert root.findtext("T619/TransmitterAccountNumber/bn15") == "123456782RP0001"
    assert root.findtext("T619/lang_cd") == "F"
    assert next_reference(org) == "N9000002"
