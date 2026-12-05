"""Send to working paper (K-10-T08): the hook the L-03 working-paper templates plug into.

The adjusted trial balance is the lead sheet of a year-end file. L-03 (sheet templates, versions,
period lock — built on the L-01 sheets) turns a run into a working paper from one of its
templates. L-03 isn't part of this deliverable, so K-10 defines the **interface** and calls
whatever is registered:

    class SheetTemplatesTarget:                    # in numo9.sheets (L-03), AppConfig.ready:
        def templates(self, organisation) -> list[TemplateOption]: ...
        def send(self, request: WorkingPaperRequest) -> WorkingPaperResult: ...

    from numo9.adjustments.working_paper import register_target
    register_target(SheetTemplatesTarget())

- ``WorkingPaperRequest`` — what the target receives: the organisation, the person, the book and
  period, the chosen template key (``None`` = the target's default lead-sheet template) and the
  **report body** of the run (``numo9.reports.runner.report_body`` of the
  ``adjusted_trial_balance`` report: header, the ten columns, the rows in code order, the totals)
  — exactly what the screen and the exports show, so the working paper ties to them;
- ``WorkingPaperResult`` — the working paper made: its id, name and the URL to open it;
- ``available()`` — whether a target is registered (the screen enables the button);
  ``templates(organisation)`` — the target's template choices (empty without a target);
- ``send(request)`` — hands the run to the target; ``WorkingPaperUnavailable``
  (``adjustments.working_paper.unavailable``, 409 at the API) when none is registered.

One target at a time (registering replaces the previous one); ``unregister_target`` is for tests.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Protocol

from django.utils.translation import gettext as _
from rest_framework import status

from numo9.ledger.models import LedgerError


@dataclass(frozen=True)
class TemplateOption:
    key: str
    name: str


@dataclass(frozen=True)
class WorkingPaperRequest:
    organisation: Any
    user: Any
    book: str
    date_from: dt.date
    date_to: dt.date
    template: str | None
    #: The report body of the run (header, columns, rows, totals) — the screen and the exports.
    body: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class WorkingPaperResult:
    id: str
    name: str
    url: str


class WorkingPaperTarget(Protocol):
    def templates(self, organisation: Any) -> list[TemplateOption]: ...

    def send(self, request: WorkingPaperRequest) -> WorkingPaperResult: ...


class WorkingPaperUnavailable(LedgerError):
    status_code = status.HTTP_409_CONFLICT


_target: WorkingPaperTarget | None = None


def register_target(target: WorkingPaperTarget) -> None:
    global _target
    _target = target


def unregister_target() -> None:
    """Tests only."""
    global _target
    _target = None


def available() -> bool:
    return _target is not None


def templates(organisation: Any) -> list[TemplateOption]:
    return list(_target.templates(organisation)) if _target is not None else []


def send(request: WorkingPaperRequest) -> WorkingPaperResult:
    if _target is None:
        raise WorkingPaperUnavailable(
            _(
                "Working paper templates aren't available yet: export the adjusted trial balance "
                "to Excel or PDF instead."
            ),
            code="adjustments.working_paper.unavailable",
        )
    return _target.send(request)
