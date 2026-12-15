"""Statutory update loader and diff (T-05H-T32; Agreement 9.1(c), 15.1).

A **statutory edition** is one JSON file gathering what a quarterly (or ad-hoc) update changes::

    {
      "edition": "2027-Q1",
      "effective": "2027-01-01",
      "source": "CRA T4127 January 2027 edition; GST/HST notices of Q4 2026",
      "payroll": "t4127-2027-01.json",          # an N-12 payroll edition file (path relative
                                                 # to this file), optional
      "tax_components": [                        # G-01 sales-tax components, by key
        {"key": "hst_ns", "rate": "14", "from": "2025-04-01", "to": null}
      ],
      "cca_classes": [                           # I-01 Schedule II classes, by class number
        {"class_no": "8", "rate": "20", "method": "declining", "half_year_rule": true,
         "aii_eligible": true, "immediate_expensing_eligible": true}
      ],
      "corporate_rates": [                       # G-08 corporate rates, by jurisdiction + type
        {"jurisdiction": "ON", "rate_type": "small", "rate": "3.2", "business_limit": "500000"}
      ]
    }

``load_edition(path)`` reads and checks it (``StatutoryEditionError`` with the reason);
``statutory_diff(edition)`` compares every section present with the data **in force on the
edition's effective date** — the payroll edition in force (``payroll.diff.diff_documents``,
N-12-T07), the sales-tax table (``tax/data/tax_ca.json``, the component version covering the
date), the CCA classes and the corporate rates in force — and lists **every changed, added or
removed value** (``payroll.diff.DiffEntry``). ``render(entries)`` is the human-readable diff the
client confirms before the release (``manage.py statutory_diff --edition <file>``). Nothing is
written: loading the data is the module's own effective-dated procedure
(docs/runbook/cra-tables-update.md).
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from numo9.payroll.diff import ADDED, CHANGED, DiffEntry

SECTIONS = ("payroll", "tax_components", "cca_classes", "corporate_rates")
CCA_FIELDS = (
    "description",
    "rate",
    "method",
    "half_year_rule",
    "aii_eligible",
    "immediate_expensing_eligible",
    "cost_cap",
)
CORPORATE_FIELDS = ("rate", "business_limit")
TAX_FIELDS = ("rate", "from", "to", "recoverable", "side")


class StatutoryEditionError(ValueError):
    pass


@dataclass
class StatutoryEdition:
    name: str
    effective: dt.date
    source: str = ""
    payroll: Any = None  # payroll.parser.EditionDocument
    tax_components: list[dict[str, Any]] | None = None
    cca_classes: list[dict[str, Any]] | None = None
    corporate_rates: list[dict[str, Any]] | None = None
    sections: list[str] = field(default_factory=list)


def _norm(value: Any) -> str | None:
    """Values compared as text: decimals without trailing zeros (``20.00`` = ``20``)."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dt.date):
        return value.isoformat()
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return str(value)
    if not number.is_finite():
        return str(value)
    text = format(number.normalize(), "f")
    return text


def load_edition(path: str | Path) -> StatutoryEdition:
    file = Path(path)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise StatutoryEditionError(f"{file}: not a readable JSON edition ({error}).") from None
    if not isinstance(data, dict):
        raise StatutoryEditionError(f"{file}: the edition must be a JSON object.")
    try:
        effective = dt.date.fromisoformat(str(data.get("effective", "")))
    except ValueError:
        raise StatutoryEditionError(f"{file}: 'effective' must be YYYY-MM-DD.") from None
    edition = StatutoryEdition(
        name=str(data.get("edition") or file.stem),
        effective=effective,
        source=str(data.get("source") or ""),
    )
    if data.get("payroll"):
        from numo9.payroll.parser import parse_edition

        payroll_file = (file.parent / str(data["payroll"])).resolve()
        if not payroll_file.is_file():
            raise StatutoryEditionError(f"{file}: payroll file {payroll_file.name} not found.")
        parsed = parse_edition(payroll_file.read_bytes(), payroll_file.name)
        if not parsed.ok or parsed.document is None:
            first = parsed.errors[0].message if parsed.errors else "invalid"
            raise StatutoryEditionError(f"{payroll_file.name}: {first}")
        edition.payroll = parsed.document
        edition.sections.append("payroll")
    for section, keys in (
        ("tax_components", ("key",)),
        ("cca_classes", ("class_no",)),
        ("corporate_rates", ("jurisdiction", "rate_type")),
    ):
        if section not in data:
            continue
        rows = data[section]
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise StatutoryEditionError(f"{file}: '{section}' must be a list of objects.")
        for row in rows:
            missing = [k for k in keys if not row.get(k)]
            if missing:
                raise StatutoryEditionError(f"{file}: a row of '{section}' has no {missing[0]}.")
        setattr(edition, section, rows)
        edition.sections.append(section)
    if not edition.sections:
        raise StatutoryEditionError(f"{file}: the edition changes nothing ({', '.join(SECTIONS)}).")
    return edition


# ---- current data ------------------------------------------------------------------------------


def current_payroll(day: dt.date) -> Any:
    from numo9.payroll.editions import edition_document
    from numo9.payroll.models import PayrollEdition

    for candidate in PayrollEdition.objects.in_force().order_by("-effective_from", "-activated_at"):
        if candidate.in_force_on(day):
            return edition_document(candidate)
    return None


def current_tax_components(day: dt.date) -> dict[str, dict[str, Any]]:
    from numo9.tax.seed import load_tax_seed

    found: dict[str, dict[str, Any]] = {}
    for row in load_tax_seed()["components"]:
        start = dt.date.fromisoformat(row["from"])
        end = dt.date.fromisoformat(row["to"]) if row.get("to") else None
        if start <= day and (end is None or day <= end):
            found[row["key"]] = row
    return found


def current_cca(day: dt.date) -> dict[str, dict[str, Any]]:
    from numo9.assets.models import CCAClass

    return {
        row.class_no: {name: getattr(row, name) for name in CCA_FIELDS}
        for row in CCAClass.objects.on(day)
    }


def current_corporate(day: dt.date) -> dict[str, dict[str, Any]]:
    from numo9.corptax.models import CorporateTaxRate

    rows = CorporateTaxRate.objects.overlapping(day, day)
    return {
        f"{row.jurisdiction} {row.rate_type}": {n: getattr(row, n) for n in CORPORATE_FIELDS}
        for row in rows
    }


# ---- diff --------------------------------------------------------------------------------------


def _compare(
    section: str,
    new: dict[str, dict[str, Any]],
    old: dict[str, dict[str, Any]],
    fields: tuple[str, ...],
) -> list[DiffEntry]:
    entries: list[DiffEntry] = []
    for key in sorted(new):
        values = new[key]
        if key not in old:
            entries.extend(
                DiffEntry(section, key, name, None, _norm(values.get(name)), ADDED)
                for name in fields
                if _norm(values.get(name)) is not None
            )
            continue
        for name in fields:
            if name not in values:
                continue  # the edition doesn't set it: unchanged
            before, after = _norm(old[key].get(name)), _norm(values.get(name))
            if before != after:
                entries.append(DiffEntry(section, key, name, before, after, CHANGED))
    return entries


def statutory_diff(edition: StatutoryEdition) -> list[DiffEntry]:
    from numo9.payroll.diff import diff_documents

    day = edition.effective
    entries: list[DiffEntry] = []
    if edition.payroll is not None:
        entries.extend(
            DiffEntry(f"payroll.{e.section}", e.key, e.field, _norm(e.old), _norm(e.new), e.change)
            for e in diff_documents(edition.payroll, current_payroll(day))
        )
    if edition.tax_components is not None:
        new = {str(r["key"]): r for r in edition.tax_components}
        entries.extend(_compare("tax_components", new, current_tax_components(day), TAX_FIELDS))
    if edition.cca_classes is not None:
        new = {str(r["class_no"]): r for r in edition.cca_classes}
        entries.extend(_compare("cca_classes", new, current_cca(day), CCA_FIELDS))
    if edition.corporate_rates is not None:
        new = {f"{r['jurisdiction']} {r['rate_type']}": r for r in edition.corporate_rates}
        entries.extend(_compare("corporate_rates", new, current_corporate(day), CORPORATE_FIELDS))
    return entries


def render(edition: StatutoryEdition, entries: list[DiffEntry]) -> str:
    lines = [
        f"Statutory edition {edition.name} — effective {edition.effective.isoformat()}",
        f"Source: {edition.source or '(not given)'}",
        f"Compared with the data in force on {edition.effective.isoformat()}: "
        + ", ".join(edition.sections),
        "",
    ]
    if not entries:
        lines.append("No value changes.")
    by_section: dict[str, list[DiffEntry]] = {}
    for entry in entries:
        by_section.setdefault(entry.section, []).append(entry)
    for section, rows in by_section.items():
        lines.append(f"## {section} ({len(rows)} change{'s' if len(rows) != 1 else ''})")
        for row in rows:
            if row.change == CHANGED:
                lines.append(f"  changed  {row.key} · {row.field}: {row.old} → {row.new}")
            elif row.change == ADDED:
                lines.append(f"  added    {row.key} · {row.field}: {row.new}")
            else:
                lines.append(f"  removed  {row.key} · {row.field}: {row.old}")
        lines.append("")
    lines.append(
        f"{len(entries)} value(s) differ. The client confirms this edition before it is loaded "
        "as effective-dated data (Agreement 9.1(c))."
    )
    return "\n".join(lines)
