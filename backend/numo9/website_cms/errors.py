"""Error messages of the website CMS (Q-03): stable codes, plain-language text (Phase 4 §3.5)."""

from __future__ import annotations

from django.utils.translation import gettext_lazy as _
from rest_framework import status

from numo9.i18n.errors import ErrorMessage, define

CONTENT_INVALID = define(
    "cms.content.invalid",
    _("The page content has problems. Fix the blocks listed and save again."),
)

# ---- block problems (validation.py): one per finding, with the block and field ---------------
NOT_A_LIST = define("cms.block.not_a_list", _("The blocks must be a list of blocks."))
TOO_MANY = define(
    "cms.block.too_many",
    _("A page holds %(max)s blocks at most. Split the content into two pages."),
)
UNKNOWN_TYPE = define(
    "cms.block.unknown_type",
    _("“%(type)s” isn't a block type. Choose one of: %(types)s."),
)
DUPLICATE_ID = define(
    "cms.block.duplicate_id",
    _("Two blocks use the id “%(id)s”. Give each block its own id."),
)
REQUIRED = define("cms.block.required", _("Add the %(field)s."))
UNKNOWN_FIELD = define(
    "cms.block.unknown_field",
    _("“%(field)s” isn't a field of this block. Remove it."),
)
TOO_LONG = define("cms.block.too_long", _("Too long: %(max)s characters at most."))
TOO_SHORT = define("cms.block.too_short", _("This can't be empty."))
BAD_LINK = define(
    "cms.block.bad_link",
    _("Use a site path (/pricing), an https:// address, a mailto: address or an #anchor."),
)
BAD_CHOICE = define("cms.block.bad_choice", _("Choose one of: %(choices)s."))
TOO_FEW_ITEMS = define("cms.block.too_few_items", _("Add at least %(min)s."))
TOO_MANY_ITEMS = define("cms.block.too_many_items", _("%(max)s at most."))
WRONG_KIND = define("cms.block.wrong_kind", _("This value has the wrong format."))
BAD_FORMAT = define(
    "cms.block.bad_format",
    _("Use lower-case letters, digits and hyphens only."),
)
COLUMNS_MISMATCH = define(
    "cms.block.columns_mismatch",
    _("Row “%(row)s” has %(count)s values; the table has %(columns)s columns."),
)
MEDIA_NOT_FOUND = define(
    "cms.media.not_found",
    _("This image isn't in the media library (or was archived). Choose another image."),
)
INVALID = define("cms.block.invalid", _("This value isn't valid: %(detail)s"))

# ---- workflow (services.py) ---------------------------------------------------------------------
SLUG_TAKEN = define(
    "cms.page.slug_taken",
    _("Another page in this language already uses the address “%(slug)s”. Choose another one."),
)
TITLE_REQUIRED = define("cms.page.title_required", _("Give the page a title."))
NOTHING_TO_PUBLISH = define(
    "cms.page.nothing_to_publish",
    _("Save the page before publishing it: there is no version yet."),
)
BODY_REQUIRED = define(
    "cms.page.body_required",
    _(
        "Add this language's own content before publishing it: the page has no blocks in this "
        "language, and content is never copied from the other language."
    ),
)
TRANSLATION_SOURCE_INVALID = define(
    "cms.page.translation_source_invalid",
    _("A translation is written from a version of the same page in the other language."),
)
SCHEDULE_IN_PAST = define(
    "cms.page.schedule_in_past", _("Choose a publication time in the future.")
)
NOT_SCHEDULED = define("cms.page.not_scheduled", _("This page isn't scheduled."))
NOT_PUBLISHED = define("cms.page.not_published", _("This page isn't on the site."))
REVISION_NOT_FOUND = define(
    "cms.page.revision_not_found", _("There's no version %(number)s of this page.")
)


class CmsError(Exception):
    """A refused CMS action: a catalogue message (code + translated text) with its parameters."""

    def __init__(self, error: ErrorMessage, **params: object) -> None:
        self.error, self.params = error, params
        super().__init__(error.code)

    @property
    def code(self) -> str:
        return self.error.code

    @property
    def message(self) -> str:
        return self.error.text(**self.params)


# ---- public content API (public.py) -------------------------------------------------------------
PAGE_NOT_FOUND = define(
    "cms.page.not_found",
    _("There's no page at this address. It may have moved: start from the home page."),
    status.HTTP_404_NOT_FOUND,
)
POST_NOT_FOUND = define(
    "cms.blog.not_found",
    _("There's no article at this address. See the latest articles on the blog."),
    status.HTTP_404_NOT_FOUND,
)
PREVIEW_EXPIRED = define(
    "cms.preview.expired",
    _("This preview link has expired or isn't valid. Open the preview again from the editor."),
    status.HTTP_404_NOT_FOUND,
)

# ---- media library (media.py) -------------------------------------------------------------------
MEDIA_ALT_REQUIRED = define(
    "cms.media.alt_required",
    _("Describe the image in the English alt text: screen-reader users rely on it."),
)
MEDIA_TOO_LARGE = define("cms.media.too_large", _("Choose an image of %(max)s MB or less."))
MEDIA_NOT_AN_IMAGE = define(
    "cms.media.not_an_image",
    _(
        "This file isn't a PNG, JPEG, WebP or GIF image of 40 megapixels at most. "
        "SVG isn't accepted."
    ),
)
MEDIA_NOT_FOUND_PUBLIC = define(
    "cms.media.gone",
    _("This image isn't available any more."),
    status.HTTP_404_NOT_FOUND,
)
