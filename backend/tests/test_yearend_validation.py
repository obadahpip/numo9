"""N-08-T15 — XSD validation service + ``validate_slips <year>``; errors mapped to slip / box with a
human message.

Acceptance (T4, T4A, T5 XML validate against the CRA schema) needs the official CRA package, which
is not installed here (N-08-T02): ``test_returns_validate_against_the_official_cra_schema`` skips
until it is. The mapping is tested with a small TEST-ONLY schema (tests/fixtures/yearend/
t4_test_schema.xsd — not a CRA schema): a valid T4 return validates; an amount, a SIN, a missing
field, a Summary line and the T619 reference are mapped to their slip / holder / box with a plain
message; the result is stored on the filing; the command validates every organisation's latest
filing, says so clearly and exits non-zero when the CRA bundle is missing or a return is invalid.
"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pytest
import xmlschema
from django.core.management import call_command
from django.core.management.base import CommandError
from lxml import etree

from numo9.tenancy.context import org_context
from numo9.yearend import xsd
from numo9.yearend.filings import generate_filing
from numo9.yearend.models import SlipFiling, SlipType
from numo9.yearend.validation import validate_filing, validate_xml
from numo9.yearend.xmlwriter import build_return
from tests.yearend_helpers import LUC_T4, MAYA_T4, T4_DETAILS, filing_org, slip

pytestmark = pytest.mark.django_db
TEST_SCHEMA = Path(__file__).parent / "fixtures" / "yearend" / "t4_test_schema.xsd"


@pytest.fixture(scope="module")
def schema() -> Any:
    return xmlschema.XMLSchema(str(TEST_SCHEMA))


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


def edited(xml: bytes | str, *changes: tuple[str, str | None]) -> bytes:
    """``xml`` with ``(xpath, text)`` changes; ``None`` removes the element."""
    root = etree.fromstring(xml.encode() if isinstance(xml, str) else xml)
    for path, text in changes:
        node = root.xpath(path)[0]
        if text is None:
            node.getparent().remove(node)
        else:
            node.text = text
    return bytes(etree.tostring(root, xml_declaration=True, encoding="UTF-8"))


def test_a_written_t4_return_validates(ctx: dict[str, Any], schema: Any) -> None:
    filing = generate_filing(ctx["year"], SlipType.T4)
    report = validate_filing(filing, schema=schema, version="test")
    assert report.valid and report.issues == []
    with org_context(ctx["org"]):
        filing.refresh_from_db()
    assert filing.valid is True and filing.validation == [] and filing.schema_version == "test"
    assert filing.validated_at is not None


def test_errors_are_mapped_to_slip_box_and_holder(ctx: dict[str, Any], schema: Any) -> None:
    filing = generate_filing(ctx["year"], SlipType.T4)
    xml = edited(
        filing.xml,
        ("//T4Slip[2]/T4_AMT/empt_incamt", "52,000.00"),
        ("//T4Slip[1]/sin", "04645428"),
        ("//T4Slip[1]/empr_dntl_ben_rpt_cd", None),
        ("//T4Slip[2]/EMPE_ADDR/pstl_cd", "H2X-1Z4"),
        ("//T4Summary/T4_TAMT/tot_empt_incamt", "-1.00"),
        ("//T619/sbmt_ref_id", "N9-1"),
    )
    with org_context(ctx["org"]):
        filing.xml = xml.decode()
        filing.save(update_fields=["xml"])
    report = validate_filing(filing, schema=schema, version="test")
    assert not report.valid
    by_path = {i.path.split("/Submission")[-1]: i for i in report.issues}
    amount = by_path["/Return/T4/T4Slip[2]/T4_AMT/empt_incamt"]
    assert amount.slip == str(ctx["t4_luc"].public_id) and amount.holder == "Luc Tremblay"
    assert amount.box == "14" and amount.slip_type == SlipType.T4
    assert amount.message == (
        "T4 slip of Luc Tremblay — box 14 (Employment income): '52,000.00' is not a valid amount."
    )
    sin = by_path["/Return/T4/T4Slip[1]/sin"]
    assert sin.slip == str(ctx["t4_maya"].public_id) and sin.box == ""
    assert sin.message == (
        "T4 slip of Maya Chen — SIN: '04645428' is not in the format the CRA expects."
    )
    missing = by_path["/Return/T4/T4Slip[1]"]
    assert (
        missing.message == "T4 slip of Maya Chen — T4Slip: box 45 dental benefits code is missing."
    )
    postal = by_path["/Return/T4/T4Slip[2]/EMPE_ADDR/pstl_cd"]
    assert postal.message.startswith("T4 slip of Luc Tremblay — postal code: 'H2X-1Z4'")
    total = by_path["/Return/T4/T4Summary/T4_TAMT/tot_empt_incamt"]
    assert total.part == "summary" and total.box == "14"
    assert total.message.startswith("T4 Summary — line 14: ")
    reference = by_path["/T619/sbmt_ref_id"]
    assert reference.part == "transmittal"
    assert reference.message == (
        "Transmittal (T619) — submission reference: 'N9-1' is not in the format the CRA expects."
    )
    with org_context(ctx["org"]):
        stored = SlipFiling.objects.get(pk=filing.pk)
    assert stored.valid is False and len(stored.validation) == len(report.issues)
    assert {i["box"] for i in stored.validation} >= {"14"}


def test_too_long_and_unexpected_field(ctx: dict[str, Any], schema: Any) -> None:
    built = build_return(ctx["year"], SlipType.T4)
    root = etree.fromstring(built.xml)
    root.xpath("//T4Slip[1]/empe_nbr")[0].text = "E" * 25
    etree.SubElement(root.xpath("//T4Slip[1]/T4_AMT")[0], "bogus_amt").text = "1.00"
    slips = [{"id": str(s.public_id)} for s in built.slips]
    names = {str(ctx["t4_maya"].public_id): "Maya Chen"}
    report = validate_xml(etree.tostring(root), 2026, slips=slips, names=names, schema=schema)
    messages = sorted(i.message for i in report.issues)
    assert messages == [
        "T4 slip of Maya Chen — T4_AMT: bogus_amt is not allowed here.",
        "T4 slip of Maya Chen — employee number: is longer than 20 characters.",
    ]


def test_without_the_bundle_the_service_says_where_to_get_it(ctx: dict[str, Any]) -> None:
    if xsd.read_manifest(2026).installed:
        pytest.skip("the official 2026 package is installed")
    built = build_return(ctx["year"], SlipType.T4)
    with pytest.raises(xsd.SchemaBundleMissing, match="xmlschm1-27-1.zip"):
        validate_xml(built.xml, 2026)


def test_command_says_clearly_when_the_bundle_is_missing(ctx: dict[str, Any]) -> None:
    if xsd.read_manifest(2026).installed:
        pytest.skip("the official 2026 package is installed")
    with pytest.raises(CommandError) as error:
        call_command("validate_slips", "2026", stdout=io.StringIO())
    message = str(error.value)
    assert "official CRA schema bundle is not installed" in message
    assert "yearend_xsd 2026 --install" in message


def test_command_validates_and_reports(ctx: dict[str, Any]) -> None:
    out = io.StringIO()
    call_command("validate_slips", "2026", "--type", "t4", "--schema", str(TEST_SCHEMA), stdout=out)
    assert "Maple & Pine Supply Co. — T4 2026: valid" in out.getvalue()  # written on the fly
    with org_context(ctx["org"]):
        assert not SlipFiling.objects.exists()
    filing = generate_filing(ctx["year"], SlipType.T4)
    with org_context(ctx["org"]):
        filing.xml = edited(filing.xml, ("//T4Slip[1]/T4_AMT/empt_incamt", "abc")).decode()
        filing.save(update_fields=["xml"])
    out = io.StringIO()
    with pytest.raises(CommandError, match="1 return"):
        call_command(
            "validate_slips",
            "2026",
            "--org",
            str(ctx["org"].public_id),
            "--type",
            "t4",
            "--schema",
            str(TEST_SCHEMA),
            stdout=out,
        )
    assert (
        "  - T4 slip of Maya Chen — box 14 (Employment income): 'abc' is not a valid amount."
        in out.getvalue()
    )
    with org_context(ctx["org"]):
        filing.refresh_from_db()
    assert filing.valid is False


def test_returns_validate_against_the_official_cra_schema(ctx: dict[str, Any]) -> None:
    """The acceptance of N-08-T15 — runs once the official package is installed (N-08-T02)."""
    if not xsd.read_manifest(2026).installed:
        pytest.skip("official CRA package xmlschm1-27-1.zip not installed yet (xsd/2026/README.md)")
    year = ctx["year"]
    slip(year, slip_type=SlipType.T4A, contact=ctx["supplier"], boxes={"048": "4500.00"})
    slip(
        year,
        slip_type=SlipType.T5,
        recipient=ctx["investor"],
        boxes={"13": "500.00"},
        details={"recipient_type": "1", "currency": "CAD"},
    )
    for slip_type in (SlipType.T4, SlipType.T4A, SlipType.T5):
        report = validate_filing(generate_filing(year, slip_type))
        assert report.valid, [i.message for i in report.issues]
