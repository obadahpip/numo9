"""Error messages of the companion-app registry (W-02): stable codes, plain-language text that
names the cause and the fix (Phase 8 §3.5)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import define

APP_NOT_FOUND = define(
    "companion_apps.not_found",
    _("This Numo9 app doesn't exist."),
    status.HTTP_404_NOT_FOUND,
)
INSTALLATION_NOT_FOUND = define(
    "companion_apps.installation_not_found",
    _("This installation doesn't exist in this organisation."),
    status.HTTP_404_NOT_FOUND,
)
NOT_ALLOWED = define(
    "companion_apps.not_allowed",
    _("Only the organisation's owner or an admin can install, change or uninstall Numo9 apps."),
    status.HTTP_403_FORBIDDEN,
)
COMING_SOON = define(
    "companion_apps.coming_soon",
    _("%(app)s is coming soon: it can't be installed yet."),
    status.HTTP_409_CONFLICT,
)
NOT_AVAILABLE = define(
    "companion_apps.not_available",
    _("%(app)s isn't available to install right now. Try again later or contact Numo9 support."),
    status.HTTP_409_CONFLICT,
)
NOT_IN_PACKAGE = define(
    "companion_apps.not_in_package",
    _(
        "%(app)s isn't included in your current package. Change your package or contact your "
        "accountant."
    ),
    status.HTTP_402_PAYMENT_REQUIRED,
)
BILLING_BLOCKED = define(
    "companion_apps.billing_blocked",
    _(
        "Apps can't be installed while the subscription is read-only or waiting for a payment. "
        "Update the payment method in Settings › Subscription, then install %(app)s."
    ),
    status.HTTP_402_PAYMENT_REQUIRED,
)
CONSENT_REQUIRED = define(
    "companion_apps.consent_required",
    _(
        "Review the permissions %(app)s asks for and confirm them all to install it — the list "
        "may have changed since the page was opened."
    ),
)
NOT_INSTALLED = define(
    "companion_apps.not_installed",
    _("%(app)s isn't installed in this organisation."),
    status.HTTP_409_CONFLICT,
)
NO_PENDING_VERSION = define(
    "companion_apps.no_pending_version",
    _("%(app)s has no new permissions waiting for your approval."),
    status.HTTP_409_CONFLICT,
)
NOT_SUSPENDED = define(
    "companion_apps.not_suspended",
    _("%(app)s isn't suspended."),
    status.HTTP_409_CONFLICT,
)
SUSPENDED = define(
    "companion_apps.suspended",
    _(
        "%(app)s is switched off for this organisation. An owner or admin can turn it back on in "
        "Settings › Numo9 apps."
    ),
    status.HTTP_403_FORBIDDEN,
)
UPGRADE_REQUIRED = define(
    "companion_apps.upgrade_required",
    _(
        "The version of %(app)s this organisation uses was retired. Review and accept the new "
        "permissions to turn it back on."
    ),
    status.HTTP_409_CONFLICT,
)
