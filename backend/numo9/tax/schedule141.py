"""Schedule 141 data block (G-07-T06): the notes-checklist answers exported with the GIFI.

``block(organisation, year_end)`` → ``Schedule141Block``: the saved answers of the year
(``Schedule141``) or, until someone saves them, the defaults (``saved`` false) — prepared by the
organisation's practice when it has an active practice assignment (the practice's name as the
accountant, a compilation engagement, a professional designation), otherwise by the corporation
itself (no accountant's report). ``save(organisation, year_end, values, actor)`` stores them.

``rows(block)`` — the block as (part, key, question, answer) rows for the CSV export and the
screen: Part 1 the accountant (name, designation, connected), Part 2 the type of involvement,
Part 3 a reservation, Part 4 other information (notes prepared, subsequent events, revaluation,
contingent liabilities, commitments, joint ventures), the accounting standards.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, PracticeAssignment

from .gifi_models import AccountingStandard, EngagementType, Schedule141

FLAGS = (
    "professional_designation",
    "connected",
    "reservation",
    "notes_prepared",
    "subsequent_events",
    "asset_revaluation",
    "contingent_liabilities",
    "commitments",
    "joint_ventures",
)
FIELDS = (
    "engagement_type",
    "prepared_by_practice",
    "accountant_name",
    *FLAGS,
    "accounting_standard",
)


@dataclass(frozen=True)
class Schedule141Block:
    year_end: dt.date
    saved: bool
    practice: str  # the organisation's practice ("" without one)
    values: dict[str, Any] = field(default_factory=dict)


def practice_name(organisation: Organisation) -> str:
    assignment = (
        PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .select_related("practice")
        .order_by("created_at")
        .first()
    )
    return assignment.practice.name if assignment is not None else ""


def defaults(organisation: Organisation) -> dict[str, Any]:
    practice = practice_name(organisation)
    return {
        "engagement_type": EngagementType.COMPILATION if practice else EngagementType.NONE,
        "prepared_by_practice": bool(practice),
        "accountant_name": practice,
        "professional_designation": bool(practice),
        "connected": False,
        "reservation": False,
        "notes_prepared": True,
        "subsequent_events": False,
        "asset_revaluation": False,
        "contingent_liabilities": False,
        "commitments": False,
        "joint_ventures": False,
        "accounting_standard": AccountingStandard.ASPE,
    }


def _saved(organisation: Organisation, year_end: dt.date) -> Schedule141 | None:
    with org_context(organisation):
        found: Schedule141 | None = Schedule141.objects.filter(year_end=year_end).first()
        return found


def block(organisation: Organisation, year_end: dt.date) -> Schedule141Block:
    row = _saved(organisation, year_end)
    practice = practice_name(organisation)
    if row is None:
        return Schedule141Block(year_end, False, practice, defaults(organisation))
    return Schedule141Block(year_end, True, practice, {name: getattr(row, name) for name in FIELDS})


def save(
    organisation: Organisation, year_end: dt.date, values: dict[str, Any], actor: Any = None
) -> Schedule141Block:
    """Store the year's answers (missing fields keep their current or default value)."""
    row = _saved(organisation, year_end)
    with org_context(organisation):
        if row is None:
            row = Schedule141(
                organisation=organisation,
                year_end=year_end,
                created_by=actor if getattr(actor, "is_authenticated", False) else None,
                **defaults(organisation),
            )
        for name in FIELDS:
            if name in values:
                setattr(row, name, values[name])
        if row.engagement_type == EngagementType.NONE:
            row.prepared_by_practice = False
            row.reservation = False
        row.save()
    return block(organisation, year_end)


def rows(data: Schedule141Block) -> list[tuple[str, str, str, str]]:
    """(part, key, question, answer) rows (module docstring)."""
    values = data.values

    def yes(value: Any) -> str:
        return _("Yes") if value else _("No")

    return [
        ("1", "accountant_name", _("Accountant or firm"), str(values["accountant_name"])),
        (
            "1",
            "prepared_by_practice",
            _("Prepared by the practice"),
            yes(values["prepared_by_practice"]),
        ),
        (
            "1",
            "professional_designation",
            _("Does the accountant have a professional designation?"),
            yes(values["professional_designation"]),
        ),
        (
            "1",
            "connected",
            _("Is the accountant connected with the corporation?"),
            yes(values["connected"]),
        ),
        (
            "2",
            "engagement_type",
            _("Type of involvement with the financial statements"),
            str(EngagementType(values["engagement_type"]).label),
        ),
        (
            "3",
            "reservation",
            _("Has the accountant expressed a reservation?"),
            yes(values["reservation"]),
        ),
        (
            "4",
            "notes_prepared",
            _("Were notes to the financial statements prepared?"),
            yes(values["notes_prepared"]),
        ),
        (
            "4",
            "subsequent_events",
            _("Are subsequent events mentioned in the notes?"),
            yes(values["subsequent_events"]),
        ),
        (
            "4",
            "asset_revaluation",
            _("Is re-evaluation of asset information mentioned?"),
            yes(values["asset_revaluation"]),
        ),
        (
            "4",
            "contingent_liabilities",
            _("Is contingent liability information mentioned?"),
            yes(values["contingent_liabilities"]),
        ),
        (
            "4",
            "commitments",
            _("Is information regarding commitments mentioned?"),
            yes(values["commitments"]),
        ),
        (
            "4",
            "joint_ventures",
            _("Does the corporation have investments in joint ventures or partnerships?"),
            yes(values["joint_ventures"]),
        ),
        (
            "5",
            "accounting_standard",
            _("Accounting standards used"),
            str(AccountingStandard(values["accounting_standard"]).label),
        ),
    ]
