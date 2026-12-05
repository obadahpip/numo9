"""An Excel working paper for the L-04 import / export tests, built with openpyxl.

openpyxl writes formulas without the values Excel caches, so ``cached(data, {...})`` puts cached
values into the package's sheet XML (``<c r="G2"><f>…</f><v>…</v></c>``) — what a file saved by
Excel carries.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import zipfile
from typing import Any

import openpyxl
from openpyxl.comments import Comment


def cached(data: bytes, values: dict[str, dict[str, Any]]) -> bytes:
    """``data`` with cached formula values: ``{"xl/worksheets/sheet1.xml": {"G2": 1234.5}}``."""
    source = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename in values:
                text = content.decode("utf-8")
                for where, value in values[item.filename].items():
                    pattern = re.compile(rf'<c r="{where}"([^>]*)>(<f>.*?</f>)<v ?/>')
                    kind = ' t="str"' if isinstance(value, str) else ""
                    text = pattern.sub(rf'<c r="{where}"\1{kind}>\2<v>{value}</v>', text)
                content = text.encode("utf-8")
            target.writestr(item, content)
    return out.getvalue()


def working_paper() -> bytes:
    """A two-sheet lead schedule as an accountant would bring it from Excel."""
    book = openpyxl.Workbook()
    lead = book.active
    lead.title = "Lead schedule"
    lead["A1"] = "Account"
    lead["B1"] = "Balance"
    lead["A2"] = "Cash"
    lead["B2"] = 1234.5
    lead["B2"].number_format = "#,##0.00"
    lead["A3"] = "Receivables"
    lead["B3"] = 2000
    lead["B3"].number_format = '"$"#,##0.00'
    lead["A4"] = "Total"
    lead["B4"] = "=SUM(B2:B3)"
    lead["B4"].number_format = "#,##0.00"
    lead["C2"] = dt.date(2026, 12, 31)
    lead["C2"].number_format = "yyyy-mm-dd"
    lead["D2"] = 0.13
    lead["D2"].number_format = "0%"
    lead["E2"] = True
    lead["F2"] = "='Rates 2026'!A1*B2"
    lead["G2"] = "=INDEX(B2:B3,1)"  # Numo9 has no INDEX
    lead["H2"] = "=SUM(B:B)"  # whole-column reference: not in the language
    lead["A5"] = "Agreed to bank"
    lead["A5"].comment = Comment("Checked against the December statement", "Sam Patel")
    lead["A7"] = "Merged title"
    lead.merge_cells("A7:C7")
    lead["B8"] = '=IF(B4>3000,"Over","Under")'
    lead["B9"] = "=ROUND(B2*D2,2)"
    lead.freeze_panes = "B2"
    lead.column_dimensions["A"].width = 30
    rates = book.create_sheet("Rates 2026")
    rates["A1"] = 0.05
    rates["A2"] = "=A1*2"
    out = io.BytesIO()
    book.save(out)
    return cached(
        out.getvalue(),
        {
            "xl/worksheets/sheet1.xml": {
                "B4": 3234.5,
                "F2": 61.725,
                "G2": 1234.5,
                "H2": 3234.5,
                "B8": "Over",
                "B9": 160.49,
            },
            "xl/worksheets/sheet2.xml": {"A2": 0.1},
        },
    )


def clean_scan(monkeypatch: Any) -> None:
    """The virus scan (L-04-T06) answers "clean" without a ClamAV daemon."""
    from numo9.files.clamav import ScanResult
    from numo9.sheets import uploads

    monkeypatch.setattr(uploads, "SCAN_HOOKS", [lambda data: ScanResult(clean=True)])
