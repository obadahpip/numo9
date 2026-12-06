"""Onboarding / offboarding — i18n and accessibility copy (M-04-T13).

- ``SEED_COPY`` — the names, descriptions and task titles of the default templates
  (``data/checklist_templates.json``) marked for translation: checklists created from them store
  the English text and show it in the user's language (``localise``). Templates and tasks an
  organisation writes itself show as written. A test keeps this list equal to the seed.
- ``progress_text`` — the sentence the checklist's polite live region announces ("Tasks complete:
  7 of 10.") and the progress bar's accessible name, so progress is never conveyed by the bar
  alone; ``item_label`` — the accessible name of a task row (title, owner, due date, status in
  words, "required").
"""

# The seeded texts are kept on one line each, exactly as in the seed file (the test compares).
# ruff: noqa: E501

from __future__ import annotations

from typing import Any

from django.utils.formats import date_format
from django.utils.translation import gettext_lazy as _
from django.utils.translation import gettext_noop

from .classification_copy import localise as localise

PROGRESS = _("Tasks complete: %(done)s of %(total)s.")
REQUIRED = _("required")
ITEM_LABEL = _("%(title)s — %(owner)s, due %(due)s, %(status)s")

#: Texts of the seeded default templates (see the module docstring).
SEED_COPY: tuple[str, ...] = (
    gettext_noop("Standard onboarding"),
    gettext_noop("Paperwork, payroll set-up, access and first weeks of a new employee."),
    gettext_noop("Signed offer letter on file"),
    gettext_noop("SIN and home address on file"),
    gettext_noop("TD1 and provincial TD1 captured"),
    gettext_noop("Direct deposit: verify the void cheque"),
    gettext_noop("Policy acknowledgements"),
    gettext_noop("Workstation and system access"),
    gettext_noop("Workplace health and safety orientation"),
    gettext_noop("First-week plan agreed"),
    gettext_noop("Self-service invitation accepted"),
    gettext_noop("Probation review booked"),
    gettext_noop("Standard offboarding"),
    gettext_noop("Final pay, Record of Employment, equipment and access when an employee leaves."),
    gettext_noop("Exit interview"),
    gettext_noop("Resignation or termination letter on file"),
    gettext_noop("Equipment returned"),
    gettext_noop("System access revoked"),
    gettext_noop("Benefits ended and continuation notice sent"),
    gettext_noop("Record of Employment data prepared"),
    gettext_noop("Final pay posted (off-cycle run)"),
    gettext_noop("Vacation balance paid out"),
    gettext_noop("Forwarding address for tax slips confirmed"),
)


def progress_text(done: int, total: int) -> str:
    return str(PROGRESS % {"done": done, "total": total})


def item_label(item: Any) -> str:
    """``TD1 and provincial TD1 captured — Payroll, due 9 Jan 2026, Open, required``."""
    label = str(
        ITEM_LABEL
        % {
            "title": localise(item.title),
            "owner": item.get_owner_role_display(),
            "due": date_format(item.due_date, "DATE_FORMAT"),
            "status": item.get_status_display(),
        }
    )
    return f"{label}, {REQUIRED}" if item.required else label


def localised_items(checklist: Any) -> list[dict[str, Any]]:
    """The checklist's items in the active language (titles of seeded tasks translated)."""
    from .checklists import items

    return [
        {
            "code": item.code,
            "title": localise(item.title),
            "owner": str(item.get_owner_role_display()),
            "due_date": item.due_date.isoformat(),
            "status": str(item.get_status_display()),
            "required": item.required,
            "label": item_label(item),
        }
        for item in items(checklist)
    ]
