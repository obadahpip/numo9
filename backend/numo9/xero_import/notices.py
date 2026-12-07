"""Xero importer notifications (T-01-T14): "Files checked" when the parser job ends — in the
app to the person who started it (A-07 event ``xero_import.files_parsed``, jobs category)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _

from numo9.notifications.events import register_event
from numo9.notifications.models import NotificationCategory
from numo9.notifications.texts import register_text

PARSED_EVENT = "xero_import.files_parsed"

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
