"""Tax-code mapper (T-01-T19): each Xero tax rate → effective-dated Numo9 tax codes.

Xero keeps one flat list of rates (36 on REFINED, teardown §6.9) — per province and side, with
"pre 1 July '19" / "pre 1 April '25" copies for rates that changed. Numo9 codes (G-01 table
``tax_ca.json``) are keyed ``<side>.<PROV>.standard`` with **versions** valid from / to a date,
so a rate maps to the versions whose components and total rate match it:

- the **side** comes from "on Sales" / "on Purchases" (none → both sides);
- the **province** from the name's prefix; a prefix naming several ("AB/NT/NU/YT") takes the
  organisation's home province when it is one of them, else the first;
- the **components** (GST, HST, QST, PST / RST) must be the same kinds, and the **total rate**
  the version's rate on its first day: MB GST/RST 13 % → ``sales.MB.standard`` v1 (to
  2019-06-30), MB 12 % → v2 (from 2019-07-01); NS HST 15 % → v1 (to 2025-03-31), 14 % → v2;
- GST-only rates of BC / MB / SK / QC map to the GST-only sales codes, on purchases to the
  federal GST code;
- a **non-recoverable** component (BC PST, MB RST, SK PST on purchases) is reported as the
  recoverable / non-recoverable split of the rate — the non-recoverable part goes to the
  expense, never to an ITC;
- **zero rates** ask a question: "Exempt Sales" and "Tax Exempt" — zero-rated (ITCs allowed) or
  exempt? (suggested: exempt; a person decides); "Tax on Sales" / "Tax on Purchases" → out of
  scope; "Sales Tax on Imports" → out of scope on purchases (the GST paid to the CBSA is claimed
  from the customs documents).

``code_for_date(mapping, day)`` gives the version valid on a document's date — **never** a current
code for a document after an expired rate's end date (``None``: the line needs a decision).
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from typing import Any

from django.utils.translation import gettext as _

from numo9.tax.seed import load_tax_seed

from ..decisions import propose
from ..models import DecisionKind, ExportType, ImportBatch
from .base import parsed_rows
from .salestax import Component, component_kind, components_from_name

ZERO = Decimal("0")
PROVINCES = ("AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT")
SALES, PURCHASE = "sales", "purchase"


@dataclass(frozen=True)
class Version:
    code: str
    version: int
    valid_from: dt.date
    valid_to: dt.date | None

    def covers(self, day: dt.date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day <= self.valid_to)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "version": self.version,
            "from": self.valid_from.isoformat(),
            "to": self.valid_to.isoformat() if self.valid_to else None,
        }


@dataclass
class TaxMapping:
    name: str
    sides: tuple[str, ...]
    province: str
    total: Decimal
    versions: list[Version] = field(default_factory=list)
    question: str = ""  # "zero_rated_or_exempt"
    suggestion: dict[str, str] = field(default_factory=dict)
    recoverable: Decimal = ZERO
    non_recoverable: Decimal = ZERO
    reasons: list[str] = field(default_factory=list)

    @property
    def needs_decision(self) -> bool:
        return bool(self.question) or not (self.versions or self.suggestion)

    def as_suggestion(self) -> dict[str, Any]:
        return {
            "sides": list(self.sides),
            "province": self.province,
            "total_rate": format(self.total, "f"),
            "versions": [v.as_dict() for v in self.versions],
            "codes": self.suggestion,
            "question": self.question,
            "recoverable_rate": format(self.recoverable, "f"),
            "non_recoverable_rate": format(self.non_recoverable, "f"),
            "needs_decision": self.needs_decision,
        }


def _day(text: str | None) -> dt.date | None:
    return dt.date.fromisoformat(text) if text else None


@cache
def _components() -> dict[str, list[dict[str, Any]]]:
    table: dict[str, list[dict[str, Any]]] = {}
    for row in load_tax_seed()["components"]:
        table.setdefault(row["key"], []).append(row)
    return table


def _component_rate(key: str, day: dt.date) -> tuple[str, Decimal]:
    for row in _components()[key]:
        start, end = _day(row["from"]), _day(row["to"])
        if start and start <= day and (end is None or day <= end):
            return row["kind"], Decimal(row["rate"])
    return "", ZERO


@cache
def seed_versions() -> tuple[
    tuple[str, int, str, str, dt.date, dt.date | None, tuple[str, ...], Decimal], ...
]:
    """(code, version, side, province, from, to, component kinds, total rate) of every code."""
    found = []
    for row in load_tax_seed()["codes"]:
        start = dt.date.fromisoformat(row["from"])
        kinds, total = [], ZERO
        for part in row["components"]:
            kind, rate = _component_rate(part["key"], start)
            kinds.append(kind)
            total += rate
        found.append(
            (
                row["code"],
                row["version"],
                row["side"],
                row.get("province") or "",
                start,
                _day(row["to"]),
                tuple(sorted(kinds)),
                total,
            )
        )
    return tuple(found)


def _provinces(name: str) -> list[str]:
    prefix = name.split(" ", 1)[0].upper()
    return [p for p in prefix.split("/") if p in PROVINCES]


def _sides(name: str) -> tuple[str, ...]:
    text = name.casefold()
    if "on purchases" in text:
        return (PURCHASE,)
    if "on sales" in text:
        return (SALES,)
    return (SALES, PURCHASE)


_TOTAL = re.compile(r"\((\d+(?:\.\d+)?)%\)\s*$")


def _zero_rate(mapping: TaxMapping) -> None:
    text = mapping.name.casefold()
    if text.startswith("exempt sales") or text.startswith("tax exempt"):
        mapping.question = "zero_rated_or_exempt"
        mapping.suggestion = {side: f"{side}.exempt" for side in mapping.sides}
        if text.startswith("exempt sales"):
            mapping.sides = (SALES,)
            mapping.suggestion = {SALES: "sales.exempt"}
        mapping.reasons.append(
            _(
                "Xero doesn't tell zero-rated supplies (input tax credits allowed) from exempt "
                "ones: choose which this rate is."
            )
        )
    elif "imports" in text:
        mapping.sides = (PURCHASE,)
        mapping.suggestion = {PURCHASE: "purchase.out_of_scope"}
        mapping.reasons.append(
            _(
                "GST on imports is paid to the CBSA and claimed from the customs documents: the "
                "supplier's line is out of scope."
            )
        )
    else:
        mapping.suggestion = {side: f"{side}.out_of_scope" for side in mapping.sides}
        mapping.reasons.append(_("A 0 % rate without tax: out of scope."))


def map_rate(row: Mapping[str, Any], home_province: str = "") -> TaxMapping:
    name = str(row["name"])
    sides = _sides(name)
    total = Decimal(str(row.get("total_rate") or "0"))
    parts: list[Component] = []
    for n in (1, 2):
        label = row.get(f"component{n}")
        if label and component_kind(str(label)) != "other":
            parts.append(
                Component(
                    component_kind(str(label)),
                    Decimal(str(row.get(f"component{n}_rate") or "0")),
                    bool(row.get(f"component{n}_non_recoverable")),
                )
            )
    if not parts and total:
        parts = components_from_name(name, purchase=sides == (PURCHASE,))
    provinces = _provinces(name)
    province = home_province if home_province in provinces else (provinces[0] if provinces else "")
    mapping = TaxMapping(name, sides, province, total)
    if total == ZERO or not parts:
        _zero_rate(mapping)
        return mapping
    mapping.recoverable = sum((p.rate for p in parts if not p.non_recoverable), ZERO)
    mapping.non_recoverable = sum((p.rate for p in parts if p.non_recoverable), ZERO)
    kinds = tuple(sorted(p.kind for p in parts))
    for side in sides:
        candidates = [
            v
            for v in seed_versions()
            if v[2] == side and v[6] == kinds and v[7] == total and not v[0].endswith(".itc50")
        ]
        exact = [v for v in candidates if v[3] == province]
        chosen = exact or (
            [v for v in candidates if v[6] == ("gst",) and v[3] == "AB"]
            if kinds == ("gst",)
            else []
        )
        for code, version, _side, _prov, start, end, _kinds, _total in chosen:
            mapping.versions.append(Version(code, version, start, end))
    if mapping.versions:
        ranges = ", ".join(
            f"{v.code} v{v.version} ({v.valid_from.isoformat()} → "
            f"{v.valid_to.isoformat() if v.valid_to else '…'})"
            for v in mapping.versions
        )
        mapping.reasons.append(_("Same taxes and total rate as %(codes)s.") % {"codes": ranges})
    else:
        mapping.reasons.append(_("No Numo9 code has these taxes at this rate: choose one."))
    if mapping.non_recoverable:
        mapping.reasons.append(
            _("%(rate)s %% of this rate can't be recovered: it is part of the cost, not an ITC.")
            % {"rate": format(mapping.non_recoverable.normalize(), "f")}
        )
    return mapping


def code_for_date(mapping: TaxMapping, day: dt.date, side: str | None = None) -> Version | None:
    """The version valid on ``day`` (on ``side``), or ``None`` — never a code that wasn't valid
    then (an expired Xero rate used after its end date needs a decision)."""
    for version in mapping.versions:
        if (side is None or version.code.startswith(f"{side}.")) and version.covers(day):
            return version
    return None


def map_rates(rows: Iterable[Mapping[str, Any]], home_province: str = "") -> list[TaxMapping]:
    return [map_rate(row, home_province) for row in rows]


def propose_tax_codes(batch: ImportBatch, home_province: str = "") -> list[Any]:
    mappings = map_rates(parsed_rows(batch, ExportType.TAX_RATES), home_province)
    return [
        propose(batch, DecisionKind.TAX, m.name, m.as_suggestion(), " ".join(m.reasons))
        for m in mappings
    ]
