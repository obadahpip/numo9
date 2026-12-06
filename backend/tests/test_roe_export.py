"""N-09-T06 — export (ROE Web bulk XML layout as data) + printable summary PDF.

Acceptance: export produced. A complete ROE exports as XML following the data layout (root
ROEHEADER, one ROE element per ROE with blocks B2 … B20 in layout order, 15C pay periods, 17A /
17B / 17C / 19 lines, contact split, dates, money and whole hours); optional blocks without a
value and disabled elements are left out; the layout drives the file (a changed layout changes
the output without code); several ROEs make one bulk file; an incomplete ROE is refused
(roe.incomplete); the export is audited without block values or the SIN. The summary PDF is a
Letter page with the blocks, the masked SIN and the validation state, in English or French.
"""

from __future__ import annotations

import copy
import datetime as dt
import io
from decimal import Decimal
from typing import Any
from xml.etree import ElementTree as ET  # noqa: S405 — parsing our own output in tests

import pdfplumber
import pytest

from numo9.audit.models import AuditEvent
from numo9.roe import export
from numo9.roe.export import build_xml, file_name, format_value, split_name, split_phone
from numo9.roe.models import RoeError
from numo9.roe.pdf import summary_pdf
from numo9.tenancy.context import org_context
from tests.people_helpers import SIN_A
from tests.roe_helpers import add_payment, make_roe, roe_org, roe_worker

pytestmark = pytest.mark.django_db

D = dt.date


def parse(data: bytes) -> ET.Element:
    assert data.startswith(b'<?xml version="1.0" encoding="UTF-8"?>')
    return ET.fromstring(data)  # noqa: S314 — our own output


def text(node: ET.Element, path: str) -> str | None:
    found = node.find(path)
    return None if found is None else found.text


def full_roe(org: Any) -> Any:
    roe = make_roe(org, payroll_reference="EMP-0042", recall_code="Y", recall_date=D(2027, 3, 1))
    add_payment(roe, "17A", "1234.56", code="2")
    add_payment(roe, "17B", "160.00", start_date=D(2026, 12, 25))
    add_payment(roe, "17C", "4000.00", code="Y00")
    add_payment(roe, "19", "300.00", code="PSL01", period="week", start_date=D(2026, 11, 16))
    return roe


def test_export_follows_the_layout() -> None:
    """Acceptance: export produced, in the ROE Web layout described as data."""
    org = roe_org()
    roe = full_roe(org)
    data = build_xml([roe])
    root = parse(data)
    assert root.tag == "ROEHEADER"
    assert root.attrib == {"FileVersion": "W-2.0", "ProductName": "Numo9"}
    [record] = list(root)
    assert record.tag == "ROE" and record.attrib == {"Issue": "D", "PrintingLanguage": "E"}
    assert [child.tag for child in record] == [
        "B3", "B5", "B6", "B8", "B9", "B10", "B11", "B12", "B13", "B14", "B15A", "B15C",
        "B16", "B17A", "B17B", "B17C", "B19", "B20",
    ]  # fmt: skip
    assert text(record, "B3") == "EMP-0042"
    assert text(record, "B5") == "123456782RP0001"
    assert text(record, "B6") == "B"
    assert text(record, "B8") == SIN_A
    assert [(c.tag, c.text) for c in record.find("B9")] == [  # type: ignore[union-attr]
        ("FN", "Maya"),
        ("LN", "Chen"),
        ("A1", "45 Queen Street East"),
        ("A2", "Toronto ON"),
        ("PC", "M5C1R6"),
    ]
    assert (text(record, "B10"), text(record, "B11"), text(record, "B12")) == (
        "2026-05-11",
        "2026-11-13",
        "2026-11-20",
    )
    assert text(record, "B13") == "Warehouse associate"
    assert (text(record, "B14/CD"), text(record, "B14/DT")) == ("Y", "2027-03-01")
    assert text(record, "B15A") == "1050"
    periods = record.findall("B15C/PP")
    assert [p.attrib["nbr"] for p in periods] == [str(n) for n in range(1, 15)]
    assert {text(p, "AMT") for p in periods} == {"2000.00"}
    assert [(c.tag, c.text) for c in record.find("B16")] == [  # type: ignore[union-attr]
        ("CD", "A00"),
        ("FN", "Dana"),
        ("LN", "Roy"),
        ("AC", "416"),
        ("TEL", "5550142"),
    ]
    assert (text(record, "B17A/VP/CD"), text(record, "B17A/VP/AMT")) == ("2", "1234.56")
    assert record.find("B17A/VP/SDT") is None
    assert (text(record, "B17B/SH/DT"), text(record, "B17B/SH/AMT")) == ("2026-12-25", "160.00")
    assert (text(record, "B17C/OM/CD"), text(record, "B17C/OM/AMT")) == ("Y00", "4000.00")
    sp = record.find("B19/SP")
    assert sp is not None and sp.find("PRD") is not None
    assert [(c.tag, c.text) for c in sp] == [
        ("CD", "PSL01"),
        ("SDT", "2026-11-16"),
        ("AMT", "300.00"),
        ("PRD", "W"),
    ]
    assert text(record, "B20") == "E"
    assert record.find("B15B") is None  # disabled in the layout data
    assert record.find("B2") is None and record.find("B18") is None  # optional, empty


def test_export_is_audited_without_values() -> None:
    org = roe_org()
    roe = make_roe(org)
    build_xml([roe])
    with org_context(org):
        event = AuditEvent.objects.filter(action="roe.roe.exported").get()
    assert event.object_id == str(roe.public_id) or event.object_id == str(roe.pk)
    assert event.meta["format"] == "roe_web_xml" and event.meta["count"] == 1
    assert SIN_A not in str(event.meta) and SIN_A not in str(event.changes)


def test_incomplete_roe_is_refused() -> None:
    org = roe_org()
    roe = make_roe(org, periods=None, insurable_earnings=None)
    with pytest.raises(RoeError) as caught:
        build_xml([roe])
    assert caught.value.error_dict["__all__"][0].code == "roe.incomplete"


def test_bulk_file_and_names() -> None:
    org = roe_org()
    first = make_roe(org)
    second = make_roe(
        org,
        worker=roe_worker(org, legal_first_name="Omar", legal_last_name="Haddad"),
        reason_code="E00",
        comments="Left to take another job",
        language="F",
    )
    root = parse(build_xml([first, second]))
    records = root.findall("ROE")
    assert len(records) == 2
    assert text(records[1], "B9/FN") == "Omar" and text(records[1], "B18") == (
        "Left to take another job"
    )
    assert records[1].attrib["PrintingLanguage"] == "F"
    assert file_name([first], D(2026, 12, 6)) == "ROE_chen-maya_2026-12-06.xml"
    assert file_name([first, second], D(2026, 12, 6)) == "ROE_bulk_2_2026-12-06.xml"


def test_amended_roe_carries_block_2() -> None:
    org = roe_org()
    original = make_roe(org)
    with org_context(org):
        original.transition("ready")
        original.save()
        original.serial_number = "W12345678"
        original.transition("submitted")
        original.save()
    amendment = make_roe(org, worker=original.worker, amends=original)
    record = parse(build_xml([amendment])).find("ROE")
    assert record is not None and text(record, "B2") == "W12345678"
    assert record[0].tag == "B2"


def test_layout_is_data(monkeypatch: pytest.MonkeyPatch) -> None:
    """A changed layout changes the file without code (enable 15B, rename the root)."""
    org = roe_org()
    roe = make_roe(org)
    changed = copy.deepcopy(export.layout())
    changed["root"]["tag"] = "ROEFILE"
    for element in changed["elements"]:
        if element["tag"] == "B15B":
            element["enabled"] = True
    monkeypatch.setattr(export, "layout", lambda: changed)
    root = parse(build_xml([roe]))
    assert root.tag == "ROEFILE"
    assert text(root, "ROE/B15B") == "28000.00"


def test_helpers() -> None:
    assert split_name("Dana Roy") == ("Dana", "Roy")
    assert split_name("Marie Anne Tremblay") == ("Marie Anne", "Tremblay")
    assert split_name("Cher") == ("Cher", "Cher")
    assert split_phone("1 (416) 555-0142 x 21") == ("416", "5550142", "21")
    assert format_value(Decimal("1050.5"), "hours") == "1051"
    assert format_value(Decimal("12.345"), "money") == "12.35"
    assert format_value("  Long   text  ", None, 4) == "Long"
    assert format_value(None, "date") == ""


def test_summary_pdf() -> None:
    """The printable summary: a Letter page with the blocks, masked SIN and validation state."""
    org = roe_org()
    roe = full_roe(org)
    data = summary_pdf(roe)
    assert data.startswith(b"%PDF")
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        page = pdf.pages[0]
        assert (round(page.width), round(page.height)) == (612, 792)
        content = "\n".join(p.extract_text() or "" for p in pdf.pages)
    assert "Record of Employment — summary" in content
    assert "Ready for ROE Web" in content
    assert "*** *** 286" in content and SIN_A not in content
    assert "123456782 RP 0001" in content
    assert "Warehouse associate" in content
    assert "A00" in content and "Y00" in content
    assert "not the Record of Employment" in content


def test_summary_pdf_lists_problems_in_french() -> None:
    org = roe_org()
    roe = make_roe(org, periods=None, insurable_earnings=None, language="F")
    with pdfplumber.open(io.BytesIO(summary_pdf(roe))) as pdf:
        content = "\n".join(p.extract_text() or "" for p in pdf.pages)
    assert "Relevé d’emploi — sommaire" in content
    assert "Case 15C" in content
