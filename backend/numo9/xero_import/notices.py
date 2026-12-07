"""Xero importer notifications: "Files checked" when the parser job ends (T-01-T14) and "Your
Xero import is done" when the import job ends (T-01-T44) — in the app to the person who started
it (A-07 events ``xero_import.files_parsed`` / ``xero_import.imported``, jobs category)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

PARSED_EVENT = "xero_import.files_parsed"
IMPORTED_EVENT = "xero_import.imported"
FINALISED_EVENT = "xero_import.finalised"

register_event(
    PARSED_EVENT, NotificationCategory.JOBS, title_key="notifications.xero_import.parsed"
)
register_text(
    "notifications.xero_import.parsed",
    _("%(file)s checked: %(rows)s rows"),
    _(
        "%(ok)s rows are ready, %(warnings)s have warnings and %(rejected)s were refused. Open "
        "Move to Numo9 to review them."
    ),
)

register_event(
    IMPORTED_EVENT, NotificationCategory.JOBS, title_key="notifications.xero_import.imported"
)
register_text(
    "notifications.xero_import.imported",
    _("Your Xero import is done"),
    _(
        "%(created)s records created, %(updated)s updated, %(rejected)s rejected. Open Move to "
        "Numo9 to check the tie-out."
    ),
)

register_event(
    FINALISED_EVENT, NotificationCategory.JOBS, title_key="notifications.xero_import.finalised"
)
register_text(
    "notifications.xero_import.finalised",
    _("Your books are now in Numo9"),
    _(
        "The move from Xero is finalised: the books tie out to Xero and everything up to "
        "%(date)s is locked."
    ),
)
