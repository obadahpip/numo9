"""Template filters for printed documents: ``{{ amount|money:document_locale }}``.

X-02-T26 (PDF i18n framework): ``docdate`` (``26 oct. 2026``), ``date_long`` (``7 novembre 2026`` /
``November 7, 2026``, Babel/CLDR via ``numo9.i18n.fmt``), ``money`` (``1 234,56 $``, no-break
spaces), ``quoted`` (« text » with no-break spaces in French, “text” in English) and
``percent``. Labels use ``{% translate %}`` / ``{% blocktranslate %}`` with the document's
language active (``documents.pdf.render_html``) — the same gettext catalogue as the rest of the
backend.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django import template
from django.utils.safestring import mark_safe
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_date, format_money

register = template.Library()


@register.filter
def money(amount: Decimal | int | str, locale: str | None = None) -> str:
    return format_money(amount, locale)


@register.filter
def docdate(value: dt.date, locale: str | None = None) -> str:
    return format_date(value, locale)


@register.filter
def date_long(value: dt.date | None, locale: str | None = None) -> str:
    """``7 novembre 2026`` (fr-CA) / ``November 7, 2026`` (en-CA); "" for no date."""
    from numo9.i18n import fmt

    return fmt.date(value, locale, style="long") if value else ""


@register.filter
def percent(value: Decimal | int | str, locale: str | None = None) -> str:
    """``13 %`` (fr-CA, no-break space) / ``13%`` (en-CA); the value is a percentage."""
    from numo9.i18n import fmt

    return fmt.percent(Decimal(str(value)) / 100, locale)


@register.filter
def quoted(text: str, locale: str | None = None) -> str:
    """« text » in French (no-break spaces inside the guillemets), “text” in English."""
    if str(locale or "").lower().startswith("fr"):
        return f"«\u00a0{text}\u00a0»"
    return f"\u201c{text}\u201d"


def _css_string(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


@register.simple_tag
def page_counter_css() -> str:
    """CSS ``content`` value for the footer, e.g. ``"Page " counter(page) " of " counter(pages)``.

    The sentence stays one translatable message (no concatenated strings); the counters are
    spliced in where the translation puts ``%(page)s`` and ``%(pages)s``.
    """
    sentinel_page, sentinel_pages = "\x00PAGE\x00", "\x00PAGES\x00"
    sentence = _("Page %(page)s of %(pages)s") % {"page": sentinel_page, "pages": sentinel_pages}
    quoted = _css_string(sentence)
    value = '"' + quoted + '"'
    value = value.replace(sentinel_page, '" counter(page) "')
    value = value.replace(sentinel_pages, '" counter(pages) "')
    return mark_safe(value)  # noqa: S308 — built from an escaped translation and fixed tokens
