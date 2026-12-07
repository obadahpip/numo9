"""Rich-text sanitiser of the website CMS (Q-03-T03): an allow-list over nh3 (ammonia).

Every rich-text field — the ``html`` of a ``rich_text`` block, FAQ answers (in blocks and
``FAQItem``), blog post bodies — goes through ``sanitise_html`` **when it is saved**, so what is
stored is already safe and the website may render it as HTML. Kept: headings h2–h4 (h1 is the
page title), paragraphs, line breaks, emphasis, lists, links, quotes, code, rules and simple
tables. Removed: ``script`` / ``style`` / ``iframe`` … with their content, every event handler
(``onclick``, ``onerror``…), ``style`` and ``class`` attributes, images inside rich text (images
come from the media library through ``image`` blocks, with alt text), and any link that is not
``https:``, ``mailto:`` or relative (``javascript:``, ``data:``, ``http:`` are dropped). Every
link gets ``rel="noopener noreferrer"``; ``<a target>`` is not allowed.
"""

from __future__ import annotations

import nh3

ALLOWED_TAGS: frozenset[str] = frozenset(
    {
        "h2",
        "h3",
        "h4",
        "p",
        "br",
        "strong",
        "em",
        "b",
        "i",
        "u",
        "s",
        "sup",
        "sub",
        "ul",
        "ol",
        "li",
        "a",
        "blockquote",
        "code",
        "pre",
        "hr",
        "table",
        "caption",
        "thead",
        "tbody",
        "tr",
        "th",
        "td",
    }
)
ALLOWED_ATTRIBUTES: dict[str, set[str]] = {
    "a": {"href", "title", "hreflang"},
    "h2": {"id"},
    "h3": {"id"},
    "h4": {"id"},
    "ol": {"start"},
    "th": {"colspan", "rowspan", "scope"},
    "td": {"colspan", "rowspan"},
}
URL_SCHEMES: frozenset[str] = frozenset({"https", "mailto"})
#: Removed together with everything inside them.
DROP_WITH_CONTENT: frozenset[str] = frozenset(
    {"script", "style", "iframe", "object", "embed", "noscript", "template", "svg", "math"}
)


def sanitise_html(html: str) -> str:
    """The allow-listed form of ``html`` (idempotent: sanitising twice changes nothing)."""
    if not html:
        return ""
    return nh3.clean(
        html,
        tags=set(ALLOWED_TAGS),
        clean_content_tags=set(DROP_WITH_CONTENT),
        attributes=ALLOWED_ATTRIBUTES,
        url_schemes=set(URL_SCHEMES),
        link_rel="noopener noreferrer",
        strip_comments=True,
    ).strip()
