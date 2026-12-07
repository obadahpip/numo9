"""Error messages of lead capture (Q-02): stable codes, plain-language text (Phase 4 §3.5)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import define

RATE_LIMITED = define(
    "leads.rate_limited",
    _("Too many messages from this connection. Wait a minute and send it again."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
CAPTCHA_FAILED = define(
    "leads.captcha_failed",
    _("We couldn't confirm you're not a robot. Complete the check and send it again."),
)
REQUIRED = define("leads.required", _("This field is required."))
NEWSLETTER_CONSENT = define(
    "leads.newsletter_consent_required",
    _("Tick the box to confirm you want the newsletter."),
)
CONSENT_VERSION = define(
    "leads.consent_version_unknown",
    _("The consent wording on this page is out of date. Reload the page and send it again."),
)
DATE_IN_PAST = define("leads.date_in_past", _("Choose today or a later date."))
BAD_PHONE = define(
    "leads.bad_phone",
    _("Enter a phone number with digits only, e.g. 416 555 0123."),
)
BAD_PATH = define("leads.bad_path", _("The page address must start with /."))
LEAD_NOT_FOUND = define("leads.not_found", _("This lead doesn't exist."), status.HTTP_404_NOT_FOUND)
BAD_ASSIGNEE = define(
    "leads.bad_assignee",
    _("Choose a person who manages leads (a Platform owner)."),
)
