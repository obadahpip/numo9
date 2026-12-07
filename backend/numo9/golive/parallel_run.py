"""Parallel-run reconciliation report (T-05-T22).

During the parallel period the same GST/HST period and the same pay period are processed in the
legacy tools and in Numo9 (Agreement 7.6). This module compares them, to the cent:

- **GST/HST return lines 101–115** — Numo9's figures for the period (the stored lines of its
  current return, else the lines computed from the books) against the legacy return's lines;
- **payroll register** — per employee: gross, CPP (QPP), CPP2 (QPP2), EI, income tax and net of
  Numo9's pay run against the legacy register.

The legacy figures are **uploaded as CSV** (UTF-8 with or without BOM, comma or semicolon,
amounts like ``1,234.56`` or ``(12.00)``):

- GST/HST: columns ``line`` and ``amount`` (``101``, ``103``, ``113A``…);
- payroll: ``employee`` (employee number or name as in Numo9), ``gross``, ``cpp``, ``cpp2``,
  ``ei``, ``income_tax``, ``net`` (missing columns count as 0.00).

Every difference must be **explained** (an explanation per row key — ``103``,
``Maya Chen:cpp`` — e.g. "rounding per line in the legacy tool"); the report is
**reconciled** when every row is 0.00 or explained. Rows only in one system are differences too.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from numo9.tenancy.context import org_context

ZERO = Decimal("0.00")
GST_LINES = (
    "101",
    "103",
    "104",
    "105",
    "106",
    "107",
    "108",
    "109",
    "110",
    "111",
    "112",
    "113A",
    "113B",
    "113C",
    "114",
    "115",
)
PAYROLL_COLUMNS = ("gross", "cpp", "cpp2", "ei", "income_tax", "net")
#: Pay items that count in each payroll column (QPP is Quebec's CPP).
STATUTORY = {
    "cpp": ("cpp", "qpp"),
    "cpp2": ("cpp2", "qpp2"),
    "ei": ("ei",),
    "income_tax": ("income_tax", "federal_tax", "provincial_tax", "quebec_tax"),
}


class LegacyFileError(ValueError):
    """The uploaded legacy CSV can't be read (the message names the row and column)."""


@dataclass
class Row:
    key: str
    label: str
    numo9: Decimal
    legacy: Decimal
    explanation: str = ""

    @property
    def difference(self) -> Decimal:
        return self.numo9 - self.legacy

    @property
    def status(self) -> str:
        if self.difference == ZERO:
            return "match"
        return "explained" if self.explanation else "difference"

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "numo9": f"{self.numo9:.2f}",
            "legacy": f"{self.legacy:.2f}",
            "difference": f"{self.difference:.2f}",
            "status": self.status,
            "explanation": self.explanation,
        }


@dataclass
class Report:
    kind: str  # "gst" | "payroll"
    title: str
    rows: list[Row] = field(default_factory=list)
    unmatched: list[str] = field(default_factory=list)

    @property
    def reconciled(self) -> bool:
        return all(r.status != "difference" for r in self.rows)

    @property
    def total_difference(self) -> Decimal:
        return sum((abs(r.difference) for r in self.rows), ZERO)

    def as_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "title": self.title,
            "reconciled": self.reconciled,
            "differences": sum(1 for r in self.rows if r.status == "difference"),
            "explained": sum(1 for r in self.rows if r.status == "explained"),
            "total_absolute_difference": f"{self.total_difference:.2f}",
            "rows": [r.as_dict() for r in self.rows],
            "unmatched": self.unmatched,
        }

    def to_csv(self) -> str:
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["key", "label", "numo9", "legacy", "difference", "status", "explanation"])
        for row in self.rows:
            d = row.as_dict()
            writer.writerow(
                [
                    d[k]
                    for k in (
                        "key",
                        "label",
                        "numo9",
                        "legacy",
                        "difference",
                        "status",
                        "explanation",
                    )
                ]
            )
        writer.writerow([])
        writer.writerow(["reconciled", "yes" if self.reconciled else "no"])
        return out.getvalue()


# ---- legacy CSV -------------------------------------------------------------------------------

_AMOUNT = re.compile(r"^\(?-?[\d\s,]*\.?\d*\)?$")


def amount(text: str, where: str) -> Decimal:
    raw = (text or "").strip().replace("$", "").replace(" ", "").replace(" ", "")
    if raw in ("", "-"):
        return ZERO
    negative = raw.startswith("(") and raw.endswith(")")
    raw = raw.strip("()")
    if not _AMOUNT.match(raw):
        raise LegacyFileError(f"{where}: '{text}' is not an amount.")
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation as error:
        raise LegacyFileError(f"{where}: '{text}' is not an amount.") from error
    value = -value if negative else value
    return value.quantize(Decimal("0.01"))


def read_csv(content: bytes | str, required: Iterable[str]) -> list[dict[str, str]]:
    text = content.decode("utf-8-sig") if isinstance(content, bytes) else content.lstrip("﻿")
    if not text.strip():
        raise LegacyFileError("The file is empty.")
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=",;\t")
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = {(h or "").strip().lower(): h for h in reader.fieldnames or []}
    missing = [c for c in required if c not in headers]
    if missing:
        raise LegacyFileError(f"Missing column(s): {', '.join(missing)}.")
    rows = []
    for row in reader:
        clean = {k: (row.get(original) or "").strip() for k, original in headers.items()}
        if any(clean.values()):
            rows.append(clean)
    return rows


# ---- GST/HST ----------------------------------------------------------------------------------


def numo9_gst_lines(period: Any) -> dict[str, Decimal]:
    """Numo9's lines of the period: the current return's stored lines, else computed."""
    from numo9.tax import returns
    from numo9.tax.return_lines import as_text, regular_lines

    with org_context(period.organisation):
        current = returns.current_return(period)
        lines = (current.lines or {}) if current is not None else as_text(regular_lines(period))
    return {k: amount(str(v), f"Numo9 line {k}") for k, v in lines.items() if k in GST_LINES}


def legacy_gst_lines(content: bytes | str) -> dict[str, Decimal]:
    values: dict[str, Decimal] = {}
    for n, row in enumerate(read_csv(content, ("line", "amount")), start=2):
        line = row["line"].upper().removeprefix("LINE").strip()
        if line not in GST_LINES:
            raise LegacyFileError(f"Row {n}, column line: '{row['line']}' is not a line 101–115.")
        values[line] = values.get(line, ZERO) + amount(row["amount"], f"Row {n}, column amount")
    return values


def gst_report(
    period: Any, legacy: bytes | str, explanations: Mapping[str, str] | None = None
) -> Report:
    ours = numo9_gst_lines(period)
    theirs = legacy_gst_lines(legacy)
    notes = explanations or {}
    report = Report("gst", f"GST/HST return {period} — lines 101–115")
    for line in GST_LINES:
        if line in ours or line in theirs:
            report.rows.append(
                Row(
                    line,
                    f"Line {line}",
                    ours.get(line, ZERO),
                    theirs.get(line, ZERO),
                    notes.get(line, "").strip(),
                )
            )
    return report


# ---- payroll ----------------------------------------------------------------------------------


def numo9_register(pay_run: Any) -> dict[str, dict[str, Any]]:
    """Per employee of the run: name, employee number and the six compared amounts."""
    from numo9.payroll.run_models import PayRunLine

    result: dict[str, dict[str, Any]] = {}
    with org_context(pay_run.organisation):
        lines = (
            PayRunLine.objects.filter(run=pay_run)
            .select_related("worker")
            .prefetch_related("items")
        )
        for line in lines:
            worker = line.worker
            figures = dict.fromkeys(PAYROLL_COLUMNS, ZERO)
            figures["gross"] = Decimal(line.gross)
            figures["net"] = Decimal(line.net)
            for item in line.items.all():
                if item.kind != "statutory":
                    continue
                for column, codes in STATUTORY.items():
                    if item.code in codes:
                        figures[column] += Decimal(item.amount)
            name = worker.display_name
            entry = result.setdefault(
                name,
                {
                    "name": name,
                    "number": (worker.employee_number or "").strip(),
                    **dict.fromkeys(PAYROLL_COLUMNS, ZERO),
                },
            )
            for column in PAYROLL_COLUMNS:
                entry[column] += figures[column]
    return result


def legacy_register(content: bytes | str) -> list[dict[str, Any]]:
    rows = []
    for n, row in enumerate(read_csv(content, ("employee",)), start=2):
        if not row["employee"]:
            raise LegacyFileError(f"Row {n}, column employee: empty.")
        rows.append(
            {
                "employee": row["employee"],
                **{c: amount(row.get(c, ""), f"Row {n}, column {c}") for c in PAYROLL_COLUMNS},
            }
        )
    return rows


def _match(employee: str, ours: dict[str, dict[str, Any]]) -> str | None:
    wanted = employee.strip().lower()
    for name, entry in ours.items():
        if wanted in (name.lower(), entry["number"].lower()) and wanted:
            return name
    return None


def payroll_report(
    pay_run: Any, legacy: bytes | str, explanations: Mapping[str, str] | None = None
) -> Report:
    ours = numo9_register(pay_run)
    theirs = legacy_register(legacy)
    notes = explanations or {}
    report = Report("payroll", f"Payroll register — pay run {pay_run}")
    seen: set[str] = set()
    for row in theirs:
        name = _match(row["employee"], ours)
        if name is None:
            report.unmatched.append(row["employee"])
            label = row["employee"]
            numo9_values = dict.fromkeys(PAYROLL_COLUMNS, ZERO)
        else:
            seen.add(name)
            label = name
            numo9_values = ours[name]
        for column in PAYROLL_COLUMNS:
            key = f"{label}:{column}"
            report.rows.append(
                Row(
                    key,
                    f"{label} — {column}",
                    numo9_values[column],
                    row[column],
                    notes.get(key, "").strip(),
                )
            )
    for name in sorted(set(ours) - seen):
        report.unmatched.append(name)
        for column in PAYROLL_COLUMNS:
            key = f"{name}:{column}"
            report.rows.append(
                Row(key, f"{name} — {column}", ours[name][column], ZERO, notes.get(key, "").strip())
            )
    return report
