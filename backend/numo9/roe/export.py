"""ROE export (N-09-T06): the ROE Web bulk-upload XML, built from a layout kept as data.

``data/roe_web_xml.json`` describes the file — the root and record elements and their
attributes, then each block's element in order: a value (``source`` + ``format`` + ``max``),
a group (``children``) or a repeated line (``repeat`` over a list: 15C pay periods, 17A vacation
pay, 17B statutory holidays, 17C other monies, 19 special payments). ``optional`` elements without
a value are left out; ``enabled: false`` keeps an element in the data without writing it. This
module only interprets the layout, so a change of ROE Web layout is a data change (the N-09
risk "layout changes → data-driven layout").

``export_values(roe)`` gathers what the layout may name: ``roe.*`` (the ROE's own blocks, the
contact split into first / last name, area code, number and extension), ``employer.*`` and
``employee.*`` (``numo9.roe.identity`` — read from the organisation and worker when exporting;
the clear SIN is read here only, through ``numo9.people.pii``, and never logged or audited), and
the lists.

``build_xml(roes, actor=None)`` — every ROE must pass validation (``require_valid``:
``roe.incomplete`` otherwise); returns the UTF-8 XML (one ``ROE`` element per ROE, the bulk
file) and records ``roe.roe.exported`` on each ROE (format, file name — never block values).
``file_name(roes)`` → ``ROE_<first worker or "bulk">_<date>.xml``.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import xml.etree.ElementTree as ET  # noqa: S405 — building, never parsing
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from typing import Any

from django.utils import timezone
from django.utils.text import slugify

from numo9.people import pii
from numo9.tenancy.context import org_context

from .identity import employee, employer
from .models import ROE, PaymentBlock
from .validation import require_valid

LAYOUT_FILE = Path(__file__).parent / "data" / "roe_web_xml.json"
CENT = Decimal("0.01")


@cache
def layout() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
    return data


def split_name(name: str) -> tuple[str, str]:
    """``Dana Roy`` → (``Dana``, ``Roy``); one word is both."""
    parts = (name or "").split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], parts[0]
    return " ".join(parts[:-1]), parts[-1]


def split_phone(phone: str) -> tuple[str, str, str]:
    """``1 (416) 555-0142 x 21`` → (``416``, ``5550142``, ``21``)."""
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) > 10 and digits.startswith("1"):
        digits = digits[1:]
    return digits[:3], digits[3:10], digits[10:]


def export_values(roe: ROE) -> dict[str, Any]:
    """What the layout's ``source`` paths may name (module docstring)."""
    who, work = employee(roe), employer(roe)
    worker = roe.worker
    first, last = split_name(roe.contact_name)
    area, number, extension = split_phone(roe.contact_phone)
    lines = [who.line1, who.line2, " ".join(p for p in (who.city, who.province) if p)]
    lines = [line for line in lines if line]
    with org_context(roe.organisation):
        payments = list(roe.payments.all().order_by("block", "start_date", "id"))
        periods = list(roe.pay_periods.all().order_by("period_number"))
    period_codes = layout()["codes"]["special_payment_period"]

    def lines_of(block: str) -> list[dict[str, Any]]:
        return [
            {
                "number": index,
                "code": p.code,
                "start_date": p.start_date,
                "end_date": p.end_date,
                "amount": p.amount,
                "period": period_codes.get(p.period, ""),
            }
            for index, p in enumerate((p for p in payments if p.block == block), start=1)
        ]

    return {
        "roe": {
            "serial_number": roe.serial_number,
            "amends_serial": roe.amends.serial_number if roe.amends_id and roe.amends else "",
            "payroll_reference": roe.payroll_reference,
            "pay_period_type": roe.pay_period_type,
            "first_day_worked": roe.first_day_worked,
            "last_day_paid": roe.last_day_paid,
            "final_pay_period_end": roe.final_pay_period_end,
            "occupation": roe.occupation,
            "recall_code": roe.recall_code,
            "recall_date": roe.recall_date,
            "insurable_hours": roe.insurable_hours,
            "insurable_earnings": roe.insurable_earnings,
            "reason_code": roe.reason.code,
            "contact_first_name": first,
            "contact_last_name": last,
            "contact_area_code": area,
            "contact_number": number,
            "contact_extension": extension,
            "comments": roe.comments,
            "language": roe.language,
        },
        "employer": {
            "name": work.name,
            "rp_number": work.rp_number,
            "line1": work.line1,
            "city": work.city,
            "province": work.province,
            "postal_code": work.postal_code,
        },
        "employee": {
            "sin": pii.plain_sin(worker),
            "first_name": who.first_name,
            "initial": "",
            "last_name": who.last_name,
            "line1": lines[0] if lines else "",
            "line2": lines[1] if len(lines) > 1 else "",
            "line3": lines[2] if len(lines) > 2 else "",
            "postal_code": who.postal_code.replace(" ", ""),
        },
        "pay_periods": [{"number": p.period_number, "amount": p.amount} for p in periods],
        "vacation_pay": lines_of(PaymentBlock.VACATION),
        "statutory_holidays": lines_of(PaymentBlock.STAT_HOLIDAY),
        "other_monies": lines_of(PaymentBlock.OTHER_MONIES),
        "special_payments": lines_of(PaymentBlock.SPECIAL),
    }


def _lookup(values: dict[str, Any], path: str) -> Any:
    current: Any = values
    for part in path.split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
    return current


def format_value(value: Any, kind: str | None, max_length: int | None = None) -> str:
    """A value as the layout writes it: ``date`` YYYY-MM-DD, ``money`` 2 decimals, ``hours``
    whole hours (half up), text trimmed to ``max``."""
    if value is None or value == "":
        return ""
    if kind == "date":
        text = value.isoformat() if isinstance(value, dt.date) else str(value)
    elif kind == "money":
        text = f"{Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP):.2f}"
    elif kind == "hours":
        text = str(Decimal(value).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    else:
        text = " ".join(str(value).split())
    return text[:max_length] if max_length else text


def _present(nodes: Iterable[ET.Element | None]) -> list[ET.Element]:
    return [node for node in nodes if node is not None]


def _element(spec: dict[str, Any], values: dict[str, Any]) -> ET.Element | None:
    """One layout element, or None when it is left out."""
    if spec.get("enabled") is False:
        return None
    node = ET.Element(spec["tag"])
    if "children" in spec:
        kids = _present(_element(c, values) for c in spec["children"])
        if not kids and spec.get("optional"):
            return None
        node.extend(kids)
        return node
    if "repeat" in spec:
        repeat = spec["repeat"]
        items = _lookup(values, repeat["source"]) or []
        if not items and spec.get("optional"):
            return None
        for item in items:
            scope = {**values, "item": item}
            line = ET.SubElement(node, repeat["tag"])
            for name, path in repeat.get("attributes", {}).items():
                line.set(name, format_value(_lookup(scope, path), None))
            line.extend(_present(_element(c, scope) for c in repeat["children"]))
        return node
    text = format_value(_lookup(values, spec["source"]), spec.get("format"), spec.get("max"))
    if not text and spec.get("optional"):
        return None
    node.text = text
    return node


def roe_element(roe: ROE) -> ET.Element:
    values = export_values(roe)
    record = layout()["record"]
    node = ET.Element(record["tag"])
    for name, attribute in record.get("attributes", {}).items():
        if "const" in attribute:
            node.set(name, str(attribute["const"]))
        else:
            node.set(name, format_value(_lookup(values, attribute["source"]), None))
    node.extend(_present(_element(s, values) for s in layout()["elements"]))
    return node


def file_name(roes: Sequence[ROE], today: dt.date | None = None) -> str:
    day = (today or timezone.localdate()).isoformat()
    if len(roes) == 1:
        worker = roes[0].worker
        who = slugify(f"{worker.legal_last_name}-{worker.legal_first_name}") or "worker"
        return f"ROE_{who}_{day}.xml"
    return f"ROE_bulk_{len(roes)}_{day}.xml"


def build_xml(roes: Iterable[ROE], *, actor: Any = None) -> bytes:
    """The ROE Web bulk XML of ``roes`` (each validated first); audited per ROE."""
    from numo9.audit.service import record

    rows = list(roes)
    for roe in rows:
        require_valid(roe)
    spec = layout()
    root = ET.Element(spec["root"]["tag"], dict(spec["root"].get("attributes", {})))
    for roe in rows:
        root.append(roe_element(roe))
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode")
    data = f'<?xml version="1.0" encoding="{spec["encoding"]}"?>\n{body}\n'.encode(spec["encoding"])
    name = file_name(rows)
    for roe in rows:
        with org_context(roe.organisation):
            record(
                "roe.roe.exported",
                obj=roe,
                meta={"format": "roe_web_xml", "file": name, "count": len(rows)},
                actor=actor if getattr(actor, "is_authenticated", False) else None,
            )
    return data
