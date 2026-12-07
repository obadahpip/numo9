"""Error messages of the UAT sheet (T-02-T03): stable codes, plain-language text."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import define

EVIDENCE_REQUIRED = define(
    "uat.row.evidence_required",
    _("Add evidence to %(ref)s before marking it passed: a screenshot, a file, text or a link."),
)
DEFECT_REQUIRED = define(
    "uat.row.defect_required",
    _("Link the defect before marking %(ref)s failed."),
)
REASON_REQUIRED = define(
    "uat.row.reason_required",
    _("Choose why %(ref)s is blocked."),
)
RUN_SIGNED = define(
    "uat.run.signed",
    _("%(run)s is signed off. Its rows and evidence can't change any more."),
    status.HTTP_409_CONFLICT,
)
NOT_READY = define(
    "uat.sign.not_ready",
    _("%(count)s rows have no result yet. Every row needs a result before sign-off."),
)
OPEN_DEFECTS = define(
    "uat.sign.open_defects",
    _(
        "%(count)s rows failed or are blocked. Sign as accepted with minor defects and list "
        "them, or retest them first."
    ),
)
MINOR_LIST_REQUIRED = define(
    "uat.sign.minor_list_required",
    _("List the minor defects the client accepts."),
)
NAME_REQUIRED = define(
    "uat.sign.name_required",
    _("Type your full name to sign."),
)
EVIDENCE_EMPTY = define(
    "uat.evidence.empty",
    _("Add a file, pasted text or a link."),
)
EVIDENCE_TOO_LARGE = define(
    "uat.evidence.too_large",
    _("Evidence files can be 25 MB at most."),
)
EVIDENCE_TYPE = define(
    "uat.evidence.type",
    _("%(name)s isn't a PDF, image, spreadsheet, document or CSV file."),
)
