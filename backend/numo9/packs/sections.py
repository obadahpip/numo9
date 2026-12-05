"""The section registry of management packs (K-06-T02): what a pack can contain.

A pack definition is an **ordered list of sections**; each section names a **section type** of
this registry by its key, with its options. K-06 registers its own types
(``numo9.packs.builtin_sections``: any engine report, KPIs, commentary, the engagement report);
**other apps register theirs** the same way, in their ``AppConfig.ready`` — H-13 (inventory
analytics) and FN-05 (financing) add their sections without changing K-06:

    from numo9.packs.sections import OptionSpec, SectionContent, SectionType, register_section

    def render_financing(context):                       # context: SectionContext
        rows = ...                                       # read the app's data for context.params
        return SectionContent("metrics", "Financing", {"metrics": rows})

    register_section(SectionType(
        key="financing",                                 # unique, stable: definitions store it
        label=_("Financing"),
        description=_("Loans, balances and the next payments."),
        render=render_financing,
        options=(OptionSpec("show_schedule", "bool", default=True),),
        feature="finance.loans.read",                    # the package must include it
        owner="finance",
    ))

**The contract** — ``render(context) -> SectionContent``:

- ``SectionContext``: the organisation (its tenant context is active), the run's parameters
  (``date_from``, ``date_to``, ``book``), the section's cleaned options, the language;
- ``SectionContent(kind, title, body)`` — JSON only (it is stored as the run's snapshot and
  re-rendered on publishing, K-06-T07, so it must not need the ledger again). Kinds the PDF
  understands: ``report`` (``body`` = a report body: ``columns``, ``rows``, ``totals``,
  ``header`` — ``numo9.reports.runner.report_body``), ``text`` (``paragraphs``: [str]),
  ``letter`` (``blocks``: [{``type``: heading / paragraph / signature, ``text``}]),
  ``metrics`` (``metrics``: [{``label``, ``value``, ``format``: money / ratio / percent /
  number}]).

Options are described by ``OptionSpec`` (``text``, ``longtext``, ``choice``, ``bool``, ``int``,
``date``) and cleaned by ``SectionType.clean_options``; ``validate_sections(raw)`` checks a
definition's whole list (known keys, options, at most ``MAX_SECTIONS``) and gives every section a
stable ``id`` — every problem at once (``PackDefinitionInvalid``).
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.functional import Promise
from django.utils.translation import gettext as _

OPTION_KINDS = ("text", "longtext", "choice", "bool", "int", "date")
CONTENT_KINDS = ("report", "text", "letter", "metrics")
MAX_SECTIONS = 40
MAX_TEXT = 20_000


class PackDefinitionInvalid(ValidationError):
    """A pack definition's sections are invalid; ``error_list`` has every problem."""


@dataclass(frozen=True)
class OptionSpec:
    name: str
    kind: str
    default: Any = None
    choices: tuple[str, ...] = ()
    required: bool = False
    max_length: int = MAX_TEXT

    def __post_init__(self) -> None:
        if self.kind not in OPTION_KINDS:
            raise ValueError(f"Unknown option kind {self.kind!r}.")

    def clean(self, value: Any) -> Any:
        if value is None or value == "":
            if self.required:
                raise ValueError(_("%(option)s is required.") % {"option": self.name})
            return self.default
        if self.kind == "bool":
            return value if isinstance(value, bool) else str(value).lower() in ("1", "true")
        if self.kind == "int":
            return int(value)
        if self.kind == "date":
            return (
                value.isoformat()
                if isinstance(value, dt.date)
                else dt.date.fromisoformat(str(value)).isoformat()
            )
        text = str(value)
        if self.kind == "choice" and self.choices and text not in self.choices:
            raise ValueError(
                _("%(option)s must be one of %(choices)s.")
                % {"option": self.name, "choices": ", ".join(self.choices)}
            )
        if len(text) > self.max_length:
            raise ValueError(
                _("%(option)s is longer than %(max)d characters.")
                % {"option": self.name, "max": self.max_length}
            )
        return text

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "default": self.default,
            "choices": list(self.choices),
            "required": self.required,
        }


@dataclass(frozen=True)
class SectionContext:
    organisation: Any
    #: ``date_from`` / ``date_to`` (dates) and ``book`` of the run.
    params: dict[str, Any]
    options: dict[str, Any]
    language: str = "en-ca"
    practice: Any = None


@dataclass
class SectionContent:
    kind: str
    title: str
    body: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        if self.kind not in CONTENT_KINDS:
            raise ValueError(f"Unknown section content kind {self.kind!r}.")
        return {"kind": self.kind, "title": self.title, "body": self.body}


@dataclass(frozen=True)
class SectionType:
    key: str
    label: str | Promise
    render: Callable[[SectionContext], SectionContent]
    description: str | Promise = ""
    options: tuple[OptionSpec, ...] = ()
    #: The feature key the package must include (U-01); None = every package with reports.
    feature: str | None = None
    #: The app that registered it (``packs``, ``finance``, ``inventory``…).
    owner: str = "packs"
    #: Where the builder's palette lists it: ``reports`` or ``other``.
    group: str = "other"

    def clean_options(self, raw: dict[str, Any] | None) -> dict[str, Any]:
        raw = dict(raw or {})
        known = {spec.name for spec in self.options}
        unknown = sorted(set(raw) - known)
        if unknown:
            raise ValueError(_("Unknown option(s): %(names)s.") % {"names": ", ".join(unknown)})
        return {spec.name: spec.clean(raw.get(spec.name)) for spec in self.options}

    def summary(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": str(self.label),
            "description": str(self.description),
            "options": [spec.as_dict() for spec in self.options],
            "feature": self.feature,
            "owner": self.owner,
            "group": self.group,
        }


class SectionRegistry:
    def __init__(self) -> None:
        self._types: dict[str, SectionType] = {}

    def register(self, section: SectionType) -> SectionType:
        """Add a section type; registering the same key again replaces it (an app reloaded)."""
        if not section.key or not section.key.replace("_", "").replace("-", "").isalnum():
            raise ValueError(f"A section key is letters, digits, - and _: {section.key!r}.")
        self._types[section.key] = section
        return section

    def unregister(self, key: str) -> None:
        """Tests only."""
        self._types.pop(key, None)

    def get(self, key: str) -> SectionType:
        found = self._types.get(key)
        if found is None:
            raise KeyError(key)
        return found

    def __contains__(self, key: object) -> bool:
        return key in self._types

    def __iter__(self) -> Iterator[SectionType]:
        return iter(sorted(self._types.values(), key=lambda s: (s.group, str(s.label))))


registry = SectionRegistry()
register_section = registry.register


def validate_sections(raw: Any) -> list[dict[str, Any]]:
    """A definition's sections, checked and normalised: ``[{id, key, title, options}]``."""
    if not isinstance(raw, list):
        raise PackDefinitionInvalid(_("Sections are a list."), code="packs.sections.invalid")
    problems: list[ValidationError] = []
    if len(raw) > MAX_SECTIONS:
        problems.append(
            ValidationError(
                _("A pack has at most %(max)d sections.") % {"max": MAX_SECTIONS},
                code="packs.sections.too_many",
            )
        )
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for position, item in enumerate(raw, start=1):
        if not isinstance(item, dict) or not item.get("key"):
            problems.append(
                ValidationError(
                    _("Section %(n)d has no type.") % {"n": position},
                    code="packs.sections.key_missing",
                )
            )
            continue
        key = str(item["key"])
        if key not in registry:
            problems.append(
                ValidationError(
                    _("Section %(n)d: there's no section type %(key)s.")
                    % {"n": position, "key": key},
                    code="packs.sections.unknown",
                )
            )
            continue
        section_id = str(item.get("id") or uuid.uuid4())
        if section_id in seen:
            section_id = str(uuid.uuid4())
        seen.add(section_id)
        try:
            options = registry.get(key).clean_options(item.get("options"))
        except (ValueError, TypeError) as error:
            problems.append(
                ValidationError(
                    _("Section %(n)d: %(reason)s") % {"n": position, "reason": error},
                    code="packs.sections.options",
                )
            )
            continue
        out.append(
            {
                "id": section_id,
                "key": key,
                "title": str(item.get("title") or "")[:200],
                "options": options,
            }
        )
    if problems:
        raise PackDefinitionInvalid(problems)
    return out
