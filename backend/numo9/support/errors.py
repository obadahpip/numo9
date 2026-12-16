"""Error messages of support requests (T-05H): stable codes, plain-language text."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import define

SCREENSHOT_TOO_LARGE = define(
    "support.screenshot.too_large",
    _("The screenshot is larger than 5 MB. Send the request without it, or a smaller one."),
)
SCREENSHOT_TYPE = define(
    "support.screenshot.type",
    _("The screenshot must be a PNG or JPEG image."),
)
TOO_MANY = define(
    "support.request.too_many",
    _("You have sent many requests in the last hour. Wait a few minutes, or call support."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
UNKNOWN_ORG = define(
    "support.request.unknown_org",
    _("The organisation of this request can't be found."),
)
NO_DELETION_REQUEST = define(
    "support.account_deletion.none",
    _("You haven't asked to delete your account."),
    status.HTTP_404_NOT_FOUND,
)
