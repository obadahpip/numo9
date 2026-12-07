"""Placeholder renderer for engagement templates (K-06-T05): safe templating.

A template's text holds placeholders written ``{{ legal_name }}`` (the editor shows chips, never
this syntax, K-06-T10). This is **not** a template language: the only thing that happens is that
a known name between double braces is replaced by its value as **plain text** — no expressions,
filters, attributes, loops or code; values are never interpreted (the PDF template escapes them
like any text). So a practice's text can't reach anything but the values below.

``PLACEHOLDERS`` — the names, in the editor's order, with their labels:

=====================  ==============================================================
``legal_name``         the organisation's legal name (organisation settings, gap #55)
``period_start``       the pack's first day, long date in the report's language
``period_end``         the pack's last day
``practice_name``      the practice serving the organisation (the first active one)
``signing_accountant`` the section's *Signing accountant* option
``report_date``        the section's *Report date* (default: the day the pack is made)
``framework``          the section's *Financial reporting framework*
=====================  ==============================================================

- ``scan(text)`` → ``Scan(used, unknown)``: every placeholder used, and every **unknown** one —
  a name not in the list, or broken braces (``{{ legal_name`` without its ``}}``) — each with its
  line number;
- ``render(text, values)`` → ``Rendered(blocks, unknown, missing)``: the text split into blocks
  (``heading`` for a line starting with ``## ``, ``paragraph``, ``signature`` for the closing
  one-line-per-line block), known placeholders replaced; an **unknown placeholder is flagged**
  (``unknown``) and left visible as written; a known one without a value is flagged (``missing``)
  and printed empty;
- ``assert_publishable(text)`` — ``TemplateInvalid`` (``packs.template.unknown_placeholder``,
  naming each one and its line; ``packs.template.empty``) — publishing refuses it (K-06-T03);
- ``values_for(organisation, params, options, language)`` — the values for a pack run.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

PLACEHOLDERS: dict[str, Any] = {
    "legal_name": gettext_lazy("Legal name"),
    "period_start": gettext_lazy("Period start"),
    "period_end": gettext_lazy("Period end"),
    "practice_name": gettext_lazy("Practice name"),
    "signing_accountant": gettext_lazy("Signing accountant"),
    "report_date": gettext_lazy("Report date"),
    "framework": gettext_lazy("Financial reporting framework"),
}
DEFAULT_FRAMEWORK = "Canadian accounting standards for private enterprises"
#: ``{{ name }}`` — anything between double braces (checked against the list).
TOKEN = re.compile(r"\{\{\s*([^{}]*?)\s*\}\}")
#: Braces left over once the well-formed tokens are taken out.
BROKEN = re.compile(r"\{\{|\}\}")
MAX_TEXT = 50_000


class TemplateInvalid(ValidationError):
    """A template text that can't be published (unknown placeholder, empty)."""


@dataclass(frozen=True)
class Unknown:
    name: str
    line: int

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "line": self.line}


@dataclass(frozen=True)
class Scan:
    used: tuple[str, ...]
    unknown: tuple[Unknown, ...]


@dataclass
class Rendered:
    blocks: list[dict[str, str]] = field(default_factory=list)
    unknown: list[Unknown] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "blocks": self.blocks,
            "unknown": [u.as_dict() for u in self.unknown],
            "missing": self.missing,
        }


def scan(text: str) -> Scan:
    used: list[str] = []
    unknown: list[Unknown] = []
    for number, line in enumerate((text or "").splitlines(), start=1):
        for match in TOKEN.finditer(line):
            name = match.group(1)
            if name in PLACEHOLDERS:
                if name not in used:
                    used.append(name)
            else:
                unknown.append(Unknown(name or "{{ }}", number))
        if BROKEN.search(TOKEN.sub("", line)):
            unknown.append(Unknown("{{ … }}", number))
    return Scan(tuple(used), tuple(unknown))


def _fill(line: str, values: dict[str, str], missing: list[str]) -> str:
    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in PLACEHOLDERS:
            return match.group(0)  # flagged by scan(); shown as written
        value = str(values.get(name) or "")
        if not value and name not in missing:
            missing.append(name)
        return value

    return TOKEN.sub(replace, line)


def render(text: str, values: dict[str, str]) -> Rendered:
    """The template's blocks with the values (module docstring)."""
    found = scan(text)
    out = Rendered(unknown=list(found.unknown))
    paragraphs = re.split(r"\n\s*\n", (text or "").replace("\r", "").strip())
    for index, paragraph in enumerate(p for p in paragraphs if p.strip()):
        lines = [line.strip() for line in paragraph.split("\n") if line.strip()]
        if len(lines) == 1 and lines[0].startswith("## "):
            out.blocks.append({"type": "heading", "text": _fill(lines[0][3:], values, out.missing)})
            continue
        filled = [_fill(line, values, out.missing) for line in lines]
        last = index == len([p for p in paragraphs if p.strip()]) - 1
        if last and len(lines) > 1:
            out.blocks.append({"type": "signature", "text": "\n".join(filled)})
        else:
            out.blocks.append({"type": "paragraph", "text": " ".join(filled)})
    return out


def assert_publishable(text: str) -> None:
    if not (text or "").strip():
        raise TemplateInvalid(_("The template has no text."), code="packs.template.empty")
    if len(text) > MAX_TEXT:
        raise TemplateInvalid(
            _("The template is longer than %(max)d characters.") % {"max": MAX_TEXT},
            code="packs.template.too_long",
        )
    found = scan(text)
    if found.unknown:
        raise TemplateInvalid(
            [
                ValidationError(
                    _("Unknown placeholder “%(name)s” on line %(line)d.")
                    % {"name": item.name, "line": item.line},
                    code="packs.template.unknown_placeholder",
                )
                for item in found.unknown
            ]
        )


_MONTHS = {
    "en-ca": (
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ),
    "fr-ca": (
        "janvier", "février", "mars", "avril", "mai", "juin",
        "juillet", "août", "septembre", "octobre", "novembre", "décembre",
    ),
}  # fmt: skip


def long_date(value: dt.date, language: str = "en-ca") -> str:
    """``31 December 2026`` / ``31 décembre 2026`` (``1er`` for the first in French)."""
    lang = "fr-ca" if str(language).lower().startswith("fr") else "en-ca"
    day = "1er" if lang == "fr-ca" and value.day == 1 else str(value.day)
    return f"{day} {_MONTHS[lang][value.month - 1]} {value.year}"


def values_for(
    organisation: Any, params: dict[str, Any], options: dict[str, Any], language: str = "en-ca"
) -> dict[str, str]:
    from numo9.orgsettings.service import get_settings

    from .templates import serving_practices

    settings = get_settings(organisation)
    practices = serving_practices(organisation)
    report_date = options.get("report_date")
    day = dt.date.fromisoformat(report_date) if report_date else dt.date.today()
    return {
        "legal_name": str(getattr(settings, "legal_name", "") or ""),
        "period_start": long_date(params["date_from"], language),
        "period_end": long_date(params["date_to"], language),
        "practice_name": practices[0].name if practices else "",
        "signing_accountant": str(options.get("signing_accountant") or ""),
        "report_date": long_date(day, language),
        "framework": str(options.get("framework") or default_framework(language)),
    }


def default_framework(language: str = "en-ca") -> str:
    """ASPE, named in the report's language (X-02-T38)."""
    from .wording_fr import DEFAULT_FRAMEWORK_FR

    return DEFAULT_FRAMEWORK_FR if str(language).lower().startswith("fr") else DEFAULT_FRAMEWORK
