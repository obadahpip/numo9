"""Error-message catalogue (A-10-T14): every API error is a stable key plus a gettext message.

Clients and tests rely on the key (``code``); people read the message, translated into the
request's language. Messages follow the microcopy rules (Phase 0 plan §3.5): say what happened
and what to do, name the record, no blame, Canadian English, sentence case, never "Oops".

Add an error here — not as an inline string — and run ``make i18n``; the French text goes in
``backend/locale/fr_CA/LC_MESSAGES/django.po``.

    raise serializers.ValidationError({"practice": [error_detail(UNKNOWN_PRACTICE)]})
    raise api_error(ORG_HEADER_MISMATCH)                # 400 with {"detail", "code"}
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _
from rest_framework import status
from rest_framework.exceptions import APIException, ErrorDetail

CODE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


@dataclass(frozen=True)
class ErrorMessage:
    code: str
    message: Promise
    status: int = status.HTTP_400_BAD_REQUEST

    def text(self, **params: Any) -> str:
        """The message in the active language, with ``%(name)s`` parameters filled in."""
        message = str(self.message)
        return message % params if params else message


CATALOGUE: dict[str, ErrorMessage] = {}


def define(
    code: str, message: Promise, status_code: int = status.HTTP_400_BAD_REQUEST
) -> ErrorMessage:
    if not CODE.match(code):
        raise ValueError(f"Error code {code!r} must be a dotted lower-case key like 'area.reason'.")
    if code in CATALOGUE:
        raise ValueError(f"Error code {code!r} is defined twice.")
    error = ErrorMessage(code, message, status_code)
    CATALOGUE[code] = error
    return error


def error_detail(error: ErrorMessage, **params: Any) -> ErrorDetail:
    """A DRF ErrorDetail carrying the translated message and the key (for field errors)."""
    return ErrorDetail(error.text(**params), code=error.code)


class CatalogueError(APIException):
    #: Extra fields for the response body next to ``detail`` and ``code`` (exception handler).
    extra: dict[str, Any] | None = None

    def __init__(self, error: ErrorMessage, **params: Any) -> None:
        self.status_code = error.status
        super().__init__(detail=error.text(**params), code=error.code)


def api_error(error: ErrorMessage, **params: Any) -> CatalogueError:
    return CatalogueError(error, **params)


# ---- tenancy (A-01) ------------------------------------------------------------------------
UNKNOWN_PRACTICE = define(
    "tenancy.unknown_practice",
    _("This practice doesn't exist or you're not a member. Choose one of your practices."),
)
ORG_HEADER_MISMATCH = define(
    "tenancy.org_header_mismatch",
    _(
        "The organisation in the address and the one in the X-Numo9-Org header differ. "
        "Send one organisation, or the same one in both."
    ),
)


# ---- invitations (A-02-T09) ----------------------------------------------------------------
INVITATION_NOT_ALLOWED = define(
    "invitation.not_allowed",
    _(
        "You can't send this invitation: only the practice's admins invite its staff, and only "
        "an organisation's owner or admins invite its users and accountant."
    ),
    status.HTTP_403_FORBIDDEN,
)
INVITATION_ALREADY_MEMBER = define(
    "invitation.already_member",
    _("%(email)s is already a member. Change their role instead of inviting them again."),
    status.HTTP_409_CONFLICT,
)
INVITATION_ALREADY_PENDING = define(
    "invitation.already_pending",
    _("%(email)s already has an invitation waiting. Resend it, or revoke it first."),
    status.HTTP_409_CONFLICT,
)
INVITATION_HAS_OWNER = define(
    "invitation.has_owner",
    _("This organisation already has an owner. Ask the owner to invite you, or to add users."),
    status.HTTP_409_CONFLICT,
)
INVITATION_INVALID = define(
    "invitation.invalid",
    _("This invitation link isn't valid. Make sure you copied the whole link from the email."),
    status.HTTP_404_NOT_FOUND,
)
INVITATION_USED = define(
    "invitation.used",
    _("This invitation has already been accepted. Sign in to open it."),
    status.HTTP_410_GONE,
)
INVITATION_REVOKED = define(
    "invitation.revoked",
    _("This invitation was withdrawn by the person who sent it. Ask them for a new one."),
    status.HTTP_410_GONE,
)
INVITATION_EXPIRED = define(
    "invitation.expired",
    _("This invitation expired on %(date)s. Ask the person who sent it to resend it."),
    status.HTTP_410_GONE,
)
INVITATION_WRONG_ACCOUNT = define(
    "invitation.wrong_account",
    _(
        "This invitation is for %(email)s, but you're signed in as another account. Sign out, "
        "then sign in or sign up with %(email)s."
    ),
    status.HTTP_403_FORBIDDEN,
)
INVITATION_CHOOSE_PRACTICE = define(
    "invitation.choose_practice",
    _("You belong to more than one practice. Choose the practice that will serve this client."),
)
INVITATION_NOT_PENDING = define(
    "invitation.not_pending",
    _("This invitation is no longer waiting (accepted, revoked or expired). Send a new one."),
    status.HTTP_409_CONFLICT,
)
INVITATION_RESEND_TOO_SOON = define(
    "invitation.resend_too_soon",
    _("This invitation was just sent. Wait a minute before sending it again."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
INVITATION_ROLE_INVALID = define(
    "invitation.role_invalid",
    _(
        "This role doesn't fit the invitation: staff get a practice role, users an organisation "
        "role, and an accountant what their practice will do (e.g. bookkeeping, tax)."
    ),
)


# ---- roles and permissions (A-03) ----------------------------------------------------------
PERMISSION_DENIED = define(
    "permission.denied",
    _(
        "You don't have permission to %(action)s. Ask someone who manages roles here to give you "
        "a role that allows it."
    ),
    status.HTTP_403_FORBIDDEN,
)

# ---- approval limits (A-03-T07) --------------------------------------------------------------
APPROVAL_LIMIT_EXCEEDED = define(
    "approval.limit_exceeded",
    _("This %(document)s is for %(amount)s, above your approval limit of %(limit)s. %(next_step)s"),
    status.HTTP_403_FORBIDDEN,
)
APPROVAL_NO_LIMIT = define(
    "approval.no_limit",
    _(
        "You don't have an approval limit for %(documents)s in this organisation, so you can't "
        "approve this one (%(amount)s). %(next_step)s"
    ),
    status.HTTP_403_FORBIDDEN,
)
#: The sentences that end the two messages above (``next_step``).
APPROVAL_ASK = _("Ask %(names)s to approve it.")
APPROVAL_NOBODY = _(
    "Nobody here can approve that amount yet: ask someone who manages roles to raise an "
    "approval limit."
)


# ---- segregation of duties (A-03-T08) ------------------------------------------------------
SELF_APPROVAL = define(
    "approval.self_approval",
    _("You created this %(record)s, so someone else has to approve it."),
    status.HTTP_403_FORBIDDEN,
)


# ---- roles, assignments and limits API (A-03-T09) ------------------------------------------
ROLE_SYSTEM = define(
    "roles.system_role",
    _(
        "%(role)s is a system role, so it can't be changed or deleted. Copy it into a custom "
        "role and change that instead."
    ),
    status.HTTP_409_CONFLICT,
)
ROLE_IN_USE = define(
    "roles.in_use",
    _(
        "%(role)s is still given to people here (%(count)s). Take it away from them first, then "
        "delete it."
    ),
    status.HTTP_409_CONFLICT,
)
ROLE_NAME_TAKEN = define(
    "roles.name_taken",
    _("There's already a role called %(name)s here. Choose another name."),
    status.HTTP_409_CONFLICT,
)
GRANT_EXCEEDS_OWN = define(
    "roles.grant_exceeds_own",
    _(
        "You can only give permissions you have yourself. You don't have: %(permissions)s. Ask "
        "an owner to do this."
    ),
    status.HTTP_403_FORBIDDEN,
)
UNKNOWN_PERMISSION = define(
    "roles.unknown_permission", _("There's no permission called %(key)s. Verify the key.")
)
PERMISSION_NOT_GRANTABLE = define(
    "roles.permission_scope",
    _("%(key)s is a %(scope)s permission, so an organisation role can't give it."),
)
ROLE_NOT_FOUND = define(
    "roles.not_found",
    _("This role doesn't exist in this organisation. Choose one from its list of roles."),
    status.HTTP_404_NOT_FOUND,
)
PERSON_NOT_FOUND = define(
    "roles.person_not_found",
    _("This person doesn't work in this organisation. Choose someone from its list of users."),
    status.HTTP_404_NOT_FOUND,
)
UNKNOWN_ROLE = define(
    "roles.unknown_role",
    _("This role doesn't exist here. Choose one of this organisation's roles."),
)
ROLE_NOT_ASSIGNABLE = define(
    "roles.not_assignable",
    _(
        "%(role)s is a practice role: practices give it to their own staff. Choose an "
        "organisation role."
    ),
)
NOT_A_MEMBER = define(
    "roles.not_a_member",
    _(
        "%(name)s works here through their practice, so they have no main role in this "
        "organisation. Give them a custom role instead."
    ),
)
LAST_OWNER = define(
    "roles.last_owner",
    _("%(name)s is the only owner. Make someone else an owner first."),
    status.HTTP_409_CONFLICT,
)
MAIN_ROLE = define(
    "roles.main_role",
    _(
        "Every member has one main role, so it can't be removed. Choose another main role for "
        "them instead."
    ),
    status.HTTP_409_CONFLICT,
)
UNKNOWN_PERSON = define(
    "roles.unknown_person",
    _("This person doesn't work in this organisation. Choose someone from its users."),
)
LIMIT_DUPLICATE = define(
    "limits.duplicate",
    _("%(who)s already has an approval limit for this document type. Change that one instead."),
    status.HTTP_409_CONFLICT,
)
LIMIT_TARGET = define(
    "limits.target", _("Choose either a person or a role for this limit, not both.")
)


# ---- "why can't I?" and access requests (A-03-T14) -----------------------------------------
ACCESS_ALREADY_HAVE = define(
    "access.already_have",
    _("You already have this permission here. Reload the page and try again."),
    status.HTTP_409_CONFLICT,
)
ACCESS_NOBODY = define(
    "access.nobody",
    _(
        "Nobody here can give this permission yet. Ask the organisation's owner to give you a "
        "role that allows it."
    ),
    status.HTTP_409_CONFLICT,
)
ACCESS_PERMISSION = define(
    "access.permission",
    _(
        "You can only ask for one of this organisation's permissions, e.g. "
        "organisation.settings.manage."
    ),
)

# ---- background jobs (A-08) ----------------------------------------------------------------
# Stored on the job run in the language of the person who started it (job tray, A-08-T07).
JOB_FAILED = define(
    "job.failed",
    _(
        "Something went wrong while this job was running. Try again; if it fails again, "
        "contact Numo9 support with the job's reference."
    ),
    status.HTTP_500_INTERNAL_SERVER_ERROR,
)
JOB_NOT_QUEUED = define(
    "job.not_queued",
    _("This job couldn't be queued. Nothing was changed. Try again in a few minutes."),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
JOB_WORKER_LOST = define(
    "job.worker_lost",
    _(
        "This job stopped the server running it %(attempts)s times, so Numo9 stopped trying. "
        "Contact Numo9 support with the job's reference."
    ),
    status.HTTP_500_INTERNAL_SERVER_ERROR,
)
JOB_NOT_RETRYABLE = define(
    "job.not_retryable",
    _("Only a job that failed can be tried again. Refresh to see where this job stands."),
    status.HTTP_409_CONFLICT,
)
JOB_PURGE_FILTER = define(
    "job.purge_filter",
    _("Choose the jobs to purge: tick them in the list, or pick a status (dead or failed)."),
)
JOB_CONSOLE_ORGANISATION = define(
    "job.console_organisation",
    _("Filter by an organisation's public ID, e.g. 7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6."),
)

# ---- audit log (A-04) --------------------------------------------------------------------------
AUDIT_BAD_DATE = define(
    "audit.bad_date",
    _("Enter dates as YYYY-MM-DD, e.g. 2026-10-26."),
)
AUDIT_DATE_ORDER = define(
    "audit.date_order",
    _("The start date must be on or before the end date."),
)
AUDIT_BAD_CURSOR = define(
    "audit.bad_cursor",
    _("This page link is no longer valid. Go back to the first page of the audit log."),
)
AUDIT_BAD_FILTER = define(
    "audit.bad_filter",
    _("This filter isn't valid: %(name)s. Clear it and choose again."),
)
AUDIT_BAD_LIMIT = define(
    "audit.bad_limit",
    _("Show between 1 and %(max)s events per page."),
)
AUDIT_EXPORT_FORMAT = define(
    "audit.export_format",
    _("Choose an export format: CSV, XLSX or PDF."),
)
AUDIT_EXPORT_TOO_LARGE = define(
    "audit.export_too_large",
    _(
        "This export has more than %(limit)s events. Narrow the dates or filters, or choose CSV, "
        "which has no limit."
    ),
    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
)

# ---- product catalogue and entitlements (U-01, U-03) -------------------------------------------
FEATURE_NOT_IN_PACKAGE = define(
    "entitlement.feature_not_in_package",
    _(
        "This isn't in your organisation's package: it's part of %(product)s. See the packages "
        "that include it, or ask the organisation owner to change the package."
    ),
    status.HTTP_402_PAYMENT_REQUIRED,
)
ORGANISATION_READ_ONLY = define(
    "entitlement.organisation_read_only",
    _(
        "This organisation is read-only: you can see and export everything, but not change it. "
        "The organisation owner can reactivate the subscription."
    ),
    status.HTTP_402_PAYMENT_REQUIRED,
)
CATALOGUE_EXPORT_FORMAT = define(
    "catalogue.export_format",
    _("Choose an export format: CSV or XLSX."),
)

# ---- packages and pricing (U-02) ---------------------------------------------------------------
PACKAGE_NOT_FOUND = define(
    "packages.not_found",
    _("This package doesn't exist. Verify the code or choose a package from the list."),
    status.HTTP_404_NOT_FOUND,
)
PACKAGE_STATUS_CHANGE = define(
    "packages.status_change",
    _("A %(current)s package can't be made %(wanted)s."),
    status.HTTP_409_CONFLICT,
)
PACKAGE_LAST_OFFERED = define(
    "packages.last_offered",
    _(
        "%(package)s is the only package offered at sign-up. Activate another package before "
        "retiring this one."
    ),
    status.HTTP_409_CONFLICT,
)
PACKAGE_IN_USE = define(
    "packages.in_use",
    _(
        "%(package)s can't be deleted: %(count)s organisations subscribe to it. Retire it "
        "instead — it's hidden from sign-up and subscribers keep it."
    ),
    status.HTTP_409_CONFLICT,
)
PACKAGE_DELETE_NOT_DRAFT = define(
    "packages.delete_not_draft",
    _(
        "Only a draft package can be deleted. Retire %(package)s instead — it's hidden from "
        "sign-up and its history is kept."
    ),
    status.HTTP_409_CONFLICT,
)
PACKAGE_NO_PRODUCTS = define(
    "packages.no_products",
    _("Add at least one product before activating this package."),
)
PROMO_NOT_FOUND = define(
    "packages.promo_not_found",
    _("This promo code doesn't exist. Verify the spelling and try again."),
    status.HTTP_404_NOT_FOUND,
)
PROMO_EXPIRED = define(
    "packages.promo_expired",
    _("The promo code %(code)s has expired."),
    status.HTTP_409_CONFLICT,
)
PROMO_USED_UP = define(
    "packages.promo_used_up",
    _("The promo code %(code)s has been used the maximum number of times."),
    status.HTTP_409_CONFLICT,
)
PROMO_NOT_FOR_PACKAGE = define(
    "packages.promo_not_for_package",
    _("The promo code %(code)s doesn't apply to the %(package)s package."),
    status.HTTP_409_CONFLICT,
)
PROMO_ALREADY_REDEEMED = define(
    "packages.promo_already_redeemed",
    _("This organisation has already used the promo code %(code)s."),
    status.HTTP_409_CONFLICT,
)
PACKAGE_CODE_TAKEN = define(
    "packages.code_taken",
    _("A package with the code %(code)s already exists. Choose another code."),
)
PACKAGE_UNKNOWN_PRODUCT = define(
    "packages.unknown_product",
    _("There's no product called %(product)s. Choose products from the catalogue."),
)
PRICE_NOT_FOUND = define(
    "packages.price_not_found",
    _("This price doesn't exist for this package."),
    status.HTTP_404_NOT_FOUND,
)
PRICE_IN_PAST = define(
    "packages.price_in_past",
    _("A new price starts today or later: past renewals keep the price they had."),
)
PRICE_NOT_LATEST = define(
    "packages.price_not_latest",
    _(
        "A %(interval)s price already starts on %(date)s. Choose a later date, or delete that "
        "scheduled price first."
    ),
)
PRICE_STARTED = define(
    "packages.price_started",
    _("This price has already started, so it can't be deleted. Schedule a new price instead."),
    status.HTTP_409_CONFLICT,
)
PROMO_CODE_TAKEN = define(
    "packages.promo_code_taken",
    _("The promo code %(code)s is taken. Choose another code."),
)


# ---- documents (A-06) --------------------------------------------------------------------------
FILES_TYPE_NOT_ALLOWED = define(
    "files.type_not_allowed",
    _(
        "%(name)s can't be added: Numo9 accepts PDF, PNG, JPEG, HEIC, TIFF, CSV, XLSX, DOCX and "
        "bank files (OFX, QFX, QBO)."
    ),
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
)
FILES_TYPE_MISMATCH = define(
    "files.type_mismatch",
    _(
        "%(name)s isn't what its name says (it contains %(detected)s). Only real PDF, image, "
        "spreadsheet, Word and bank files are accepted."
    ),
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
)
FILES_TOO_LARGE = define(
    "files.too_large",
    _("%(name)s is %(size)s; files are limited to 25 MB. Split or compress it and try again."),
    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
)
FILES_EMPTY = define("files.empty", _("%(name)s is empty."))
FILES_UPLOAD_MISSING = define(
    "files.upload_missing",
    _("The upload of %(name)s didn't arrive. Upload the file again."),
)
FILES_NOT_PENDING = define(
    "files.not_pending",
    _("%(name)s is already uploaded."),
    status.HTTP_409_CONFLICT,
)
FILES_NOT_READY = define(
    "files.not_ready",
    _("%(name)s isn't ready: it's being checked for viruses, or it was quarantined."),
    status.HTTP_409_CONFLICT,
)
FILES_STORAGE_UNAVAILABLE = define(
    "files.storage_unavailable",
    _("File storage isn't answering right now. Try again in a minute."),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
FILES_RECORD_TYPE = define(
    "files.record_type",
    _("Documents can't be attached to %(record_type)s: choose an organisation record."),
)
FILES_QUARANTINED = define(
    "files.quarantined",
    _("%(name)s was quarantined (virus found) and can't be attached or opened."),
    status.HTTP_409_CONFLICT,
)
FILES_BAD_FILTER = define(
    "files.bad_filter",
    _("%(name)s isn't a valid filter value: %(value)s."),
)
FILES_BAD_CURSOR = define(
    "files.bad_cursor",
    _("This page link has expired. Reload the list."),
)
FILES_BAD_LIMIT = define(
    "files.bad_limit",
    _("Ask for 1 to %(max)s documents at a time."),
)
FILES_BULK_ACTION = define(
    "files.bulk_action",
    _("Choose what to do with the selected documents."),
)
FILES_BULK_TOO_MANY = define(
    "files.bulk_too_many",
    _("Select up to %(max)s documents at a time."),
)

# ---- platform console (U-06) -------------------------------------------------------------------
PLATFORM_BAD_FILTER = define(
    "platform.bad_filter",
    _("%(value)s isn't a valid value for %(name)s."),
)

# ---- impersonation (U-06-T09) -----------------------------------------------------------------
IMPERSONATION_BLOCKED = define(
    "impersonation.blocked",
    _(
        "This isn't available while you're signed in as another user: payment methods, billing "
        "changes, passwords, two-factor authentication and email addresses stay with the user. "
        "End the session to continue."
    ),
    status.HTTP_403_FORBIDDEN,
)
IMPERSONATION_EXPIRED = define(
    "impersonation.expired",
    _(
        "Your session as this user reached its time limit and ended. Nothing was changed by this "
        "request. Start a new session from the console if you still need it."
    ),
    status.HTTP_403_FORBIDDEN,
)
IMPERSONATION_REASON_REQUIRED = define(
    "impersonation.reason_required",
    _("Say why you need to sign in as this user (for example the support ticket)."),
)
IMPERSONATION_REASON_TOO_LONG = define(
    "impersonation.reason_too_long",
    _("Keep the reason under %(limit)s characters."),
)
IMPERSONATION_BAD_DURATION = define(
    "impersonation.bad_duration",
    _("Choose a duration between 1 and %(max)s minutes."),
)
IMPERSONATION_NOT_SELF = define(
    "impersonation.not_self",
    _("You can't sign in as yourself."),
)
IMPERSONATION_NOT_A_MEMBER = define(
    "impersonation.not_a_member",
    _("This user isn't a member of this organisation. Choose one of its users."),
)
IMPERSONATION_PLATFORM_USER = define(
    "impersonation.platform_user",
    _("Platform staff can't be signed in as. Choose a user who isn't Numo9 staff."),
)
IMPERSONATION_ALREADY_OPEN = define(
    "impersonation.already_open",
    _("You're already signed in as another user. End that session first."),
    status.HTTP_409_CONFLICT,
)

# ---- feature flags (U-06-T12) ------------------------------------------------------------------
FLAG_BAD_NAME = define(
    "flags.bad_name",
    _(
        "Use 2–100 lower-case letters, digits, dots, hyphens or underscores, starting with a "
        "letter (for example payroll.new_t4_screen)."
    ),
)
FLAG_EXISTS = define(
    "flags.exists",
    _("A flag named %(name)s already exists. Open it to change who sees it."),
    status.HTTP_409_CONFLICT,
)
FLAG_BAD_PERCENT = define(
    "flags.bad_percent",
    _(
        "Enter a percentage from 0 to 99.9, with at most one decimal (for example 12.5). To turn "
        "the flag on for everyone, choose On."
    ),
)
FLAG_UNKNOWN_TARGET = define(
    "flags.unknown_target",
    _("%(value)s isn't a known %(name)s. Choose one from the list."),
)

# ---- bulk actions (V-03) -----------------------------------------------------------------------
BULK_UNSAFE_SETTING = define(
    "bulk.unsafe_setting",
    _(
        "%(name)s can't be changed for many organisations at once. Change it in each "
        "organisation's settings."
    ),
)
BULK_BAD_VALUE = define("bulk.bad_value", _("%(message)s"))
BULK_EMPTY_SELECTION = define(
    "bulk.empty_selection",
    _("Select at least one organisation."),
)
BULK_TOO_MANY = define(
    "bulk.too_many",
    _("Select at most %(limit)s organisations for one bulk action."),
)
BULK_BAD_ACTION = define(
    "bulk.bad_action",
    _("%(message)s"),
)
BULK_NOT_PREVIEW = define(
    "bulk.not_preview",
    _("This bulk action was already applied or cancelled."),
    status.HTTP_409_CONFLICT,
)

# ---- practice staff (V-05) ---------------------------------------------------------------------
STAFF_LAST_ADMIN = define(
    "staff.last_admin",
    _(
        "%(name)s is the practice's only active practice admin. Make someone else a practice "
        "admin first."
    ),
    status.HTTP_409_CONFLICT,
)
STAFF_NOT_SUSPENDED = define(
    "staff.not_suspended",
    _("%(name)s isn't suspended."),
    status.HTTP_409_CONFLICT,
)

# ---- free trial (U-05) -------------------------------------------------------------------------
TRIAL_ALREADY_USED = define(
    "entitlements.trial_already_used",
    _(
        "A free trial was already used with this Business Number or email address. Choose a "
        "package to start using Numo9 with this organisation."
    ),
    status.HTTP_409_CONFLICT,
)

# ---- accountant workspace: organisation directory, saved views (V-01) -------------------------
WORKSPACE_PRACTICE_REQUIRED = define(
    "workspace.practice_required",
    _("You belong to more than one practice. Choose the practice whose directory to open."),
)
WORKSPACE_BAD_FILTER = define(
    "workspace.bad_filter",
    _("%(value)s isn't a valid value for the %(name)s filter."),
)
WORKSPACE_BAD_SORT = define(
    "workspace.bad_sort",
    _("The directory can't be sorted by %(value)s. Choose one of its columns."),
)
WORKSPACE_BAD_COLUMN = define(
    "workspace.bad_column",
    _("The directory has no column called %(value)s."),
)
WORKSPACE_BAD_PAGE = define(
    "workspace.bad_page",
    _("Ask for page 1 or later, with 1 to %(max)s organisations a page."),
)
WORKSPACE_VIEW_NAME_TAKEN = define(
    "workspace.view_name_taken",
    _("You already have a view called %(name)s. Choose another name."),
)
WORKSPACE_VIEW_LIMIT = define(
    "workspace.view_limit",
    _("You have %(max)s saved views, the most allowed. Delete one you no longer use first."),
)

WORKSPACE_UNKNOWN_LIST = define(
    "workspace.unknown_list",
    _("Views can't be saved for %(value)s: there's no list with that name."),
)
WORKSPACE_BAD_VIEW_VALUE = define(
    "workspace.bad_view_value",
    _("%(value)s isn't a valid value for %(name)s in a saved view."),
)

# ---- notifications and email (A-07) ------------------------------------------------------------
NOTIFICATIONS_CATEGORY_LOCKED = define(
    "notifications.category_locked",
    _(
        "Security notifications can't be turned off: they tell you about sign-ins and changes to "
        "your account."
    ),
    status.HTTP_409_CONFLICT,
)
EMAIL_DOMAIN_INVALID = define(
    "email_domain.invalid",
    _(
        "%(domain)s isn't a domain name. Enter the part after @ in your email address, e.g. "
        "refined.ca."
    ),
)
EMAIL_DOMAIN_NOT_YOURS = define(
    "email_domain.not_yours",
    _(
        "Emails can't be sent from %(domain)s: only the domain's owner can add its DNS records. "
        "Use your organisation's own domain."
    ),
)
EMAIL_DOMAIN_EXISTS = define(
    "email_domain.exists",
    _("%(domain)s is already set up for this organisation."),
    status.HTTP_409_CONFLICT,
)
EMAIL_DOMAIN_PROVIDER = define(
    "email_domain.provider_unavailable",
    _("The email provider didn't answer. Try again in a few minutes."),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)

# ---- security baseline (S-03) -------------------------------------------------------------------
SECURITY_REAUTHENTICATION_REQUIRED = define(
    "security.reauthentication_required",
    _(
        "Confirm your password to see this value. For your security, the confirmation lasts 5 "
        "minutes."
    ),
    status.HTTP_401_UNAUTHORIZED,
)
PRACTICE_PERMISSION_DENIED = define(
    "practice.permission_denied",
    _("You don't have permission to %(action)s in this practice. Ask a practice admin."),
    status.HTTP_403_FORBIDDEN,
)
AUTH_TWO_FACTOR_REQUIRED = define(
    "auth.two_factor_required",
    _(
        "Turn on two-factor authentication to continue: your role requires it. Set it up in "
        "Security settings — it takes a minute."
    ),
    status.HTTP_403_FORBIDDEN,
)
# The native app's sign-in at the token endpoint and its bearer tokens (Y-01-T14).
AUTH_TOKEN_INVALID = define(
    "auth.token_invalid",
    _("Your session in the app has ended. Sign in again to continue."),
    status.HTTP_401_UNAUTHORIZED,
)
AUTH_INVALID_CREDENTIALS = define(
    "auth.invalid_credentials",
    _("The email address or password isn't right. Check them and try again."),
)
AUTH_EMAIL_UNVERIFIED = define(
    "auth.email_unverified",
    _("Verify your email address first. We've sent you a link: open it, then sign in again."),
)
AUTH_ACCOUNT_LOCKED = define(
    "auth.account_locked",
    _(
        "This account is locked after too many failed sign-in attempts. Try again in "
        "%(minutes)s minutes, or reset your password to unlock it now."
    ),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
AUTH_CAPTCHA_REQUIRED = define(
    "auth.captcha_required",
    _(
        "Several sign-in attempts failed for this account. Complete the security check, then "
        "sign in again."
    ),
)
AUTH_MFA_REQUIRED = define(
    "auth.mfa_required",
    _("Enter the 6-digit code from your authenticator app, or one of your recovery codes."),
)
MOBILE_PUSH_UNAVAILABLE = define(
    "mobile.push_unavailable",
    _(
        "This device can't receive push notifications: it's signed out, or the app has no valid "
        "push token. Open the app on the device and allow notifications."
    ),
    status.HTTP_409_CONFLICT,
)
AUTH_MFA_INVALID = define(
    "auth.mfa_invalid",
    _(
        "That code didn't work. Enter the current code from your authenticator app, or an "
        "unused recovery code."
    ),
)

# ---- credit limits (B-01-T13, gap-20) -----------------------------------------------------------
CREDIT_LIMIT_WARNING = _(
    "This takes %(contact)s to %(projected)s, %(over)s over its credit limit of %(limit)s."
)
CREDIT_LIMIT_BLOCKED = define(
    "contact.credit_limit_blocked",
    _(
        "This takes %(contact)s to %(projected)s, %(over)s over its credit limit of %(limit)s. "
        "Request an override to go ahead."
    ),
    status.HTTP_409_CONFLICT,
)
# A customer on credit hold (D-07-T05: by hand, or a reminder step's escalation).
CREDIT_HOLD_WARNING = _("%(contact)s is on credit hold: %(reason)s")
CREDIT_HOLD_BLOCKED = define(
    "contact.credit_hold_blocked",
    _("%(contact)s is on credit hold: %(reason)s. Request an override to go ahead."),
    status.HTTP_409_CONFLICT,
)
CREDIT_OVERRIDE_REASON = define(
    "contact.credit_override_reason",
    _("Say why the sale should go ahead over the credit limit."),
)
CREDIT_OVERRIDE_NO_APPROVER = define(
    "contact.credit_override_no_approver",
    _(
        "Nobody here can approve credit limit overrides yet. Ask an owner to give someone a role "
        "that allows it."
    ),
    status.HTTP_409_CONFLICT,
)
CREDIT_OVERRIDE_DECIDED = define(
    "contact.credit_override_decided",
    _("This override request is already %(status)s."),
    status.HTTP_409_CONFLICT,
)
CREDIT_OVERRIDE_EXPIRED = define(
    "contact.credit_override_expired",
    _("This override request expired on %(date)s. Request a new one."),
    status.HTTP_409_CONFLICT,
)
CREDIT_OVERRIDE_ACTION = _("approve credit limit overrides")

# ---- billing (U-04) ---------------------------------------------------------------------------
BILLING_UNAVAILABLE = define(
    "billing.unavailable",
    _("Billing isn't available right now. Try again later, or contact Numo9 support."),
    status.HTTP_503_SERVICE_UNAVAILABLE,
)
BILLING_NO_SUBSCRIPTION = define(
    "billing.no_subscription",
    _("This organisation has no subscription yet. Start a trial first."),
    status.HTTP_409_CONFLICT,
)
BILLING_DEMO = define(
    "billing.demo",
    _("A demo organisation has no billing. Start your free trial to choose a package."),
    status.HTTP_409_CONFLICT,
)
DEMO_NOT_A_DEMO = define(
    "demo.not_a_demo",
    _("This organisation is not a demo."),
    status.HTTP_409_CONFLICT,
)
DEMO_SIGN_UP_FIRST = define(
    "demo.sign_up_first",
    _("Create your free Numo9 account first, then start your trial from the demo."),
    status.HTTP_409_CONFLICT,
)
DEMO_TOO_MANY = define(
    "demo.too_many",
    _("Too many demos were opened from your connection. Try again in an hour."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
BILLING_PACKAGE_UNKNOWN = define(
    "billing.package_unknown",
    _("There's no package %(package)s for sale. Choose one of the packages offered."),
)
BILLING_PRICE_NOT_READY = define(
    "billing.price_not_ready",
    _("%(package)s can't be bought online yet. Try again in a few minutes."),
    status.HTTP_409_CONFLICT,
)
BILLING_ALREADY_SUBSCRIBED = define(
    "billing.already_subscribed",
    _("This organisation already pays for a package. Change the package instead."),
    status.HTTP_409_CONFLICT,
)
BILLING_NOT_PAYING = define(
    "billing.not_paying",
    _("This organisation doesn't pay for a package yet. Choose one first."),
    status.HTTP_409_CONFLICT,
)
BILLING_NO_CHANGE = define(
    "billing.no_change",
    _("That's already your package and billing interval."),
)


# ---- per-organisation rate limit (S-06-T05) ------------------------------------------------
RATE_LIMITED = define(
    "request.rate_limited",
    _("You're going a little fast. Try again in %(seconds)s seconds."),
    status.HTTP_429_TOO_MANY_REQUESTS,
)
