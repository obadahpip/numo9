"""Search snippet checks of CMS content (Q-04-T08): titles and descriptions that search engines
show, with length guidance.

``snippet_findings(title, meta_title, meta_description)`` → the problems of a page language's
latest revision (or a blog post: no search title, its title is used):

====================================  ======================================================
``seo.title_missing``                 no search title: the page title is used (warning)
``seo.title_long``                    the title shown (search title or title, plus the site
                                      suffix " · Numo9") is over 60 characters: cut in results
``seo.title_short``                   under 15 characters: too little to tell what the page is
``seo.description_missing``           no search description: engines pick text from the page
``seo.description_long``              over 160 characters: cut in results
``seo.description_short``             under 50 characters: wasted space in results
====================================  ======================================================

These are **warnings**: saving and publishing still work (the hard limits — search title ≤ 70,
description ≤ 300 — are in the model). The CMS shows them in the page list ("Search snippet"
column per language), on the language editor above the page fields, and in the blog list; the
website uses the search title / description when set and its own copy otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass

from django.utils.translation import gettext_lazy as _

SITE_SUFFIX = " · Numo9"
TITLE_MAX = 60
TITLE_MIN = 15
DESCRIPTION_MAX = 160
DESCRIPTION_MIN = 50

MESSAGES = {
    "seo.title_missing": _("No search title: search engines show the page title."),
    "seo.title_long": _(
        "Search title too long: %(length)s characters with “ · Numo9”; results show about %(max)s."
    ),
    "seo.title_short": _("Search title very short (%(length)s characters): say what the page is."),
    "seo.description_missing": _(
        "No search description: search engines pick some text from the page."
    ),
    "seo.description_long": _(
        "Search description too long: %(length)s characters; results show about %(max)s."
    ),
    "seo.description_short": _(
        "Search description short (%(length)s characters): aim for %(min)s–%(max)s."
    ),
}


@dataclass(frozen=True)
class Finding:
    code: str
    field: str
    length: int = 0

    @property
    def message(self) -> str:
        limits = {
            "seo.title_long": TITLE_MAX,
            "seo.description_long": DESCRIPTION_MAX,
            "seo.description_short": DESCRIPTION_MAX,
        }
        return str(MESSAGES[self.code]) % {
            "length": self.length,
            "max": limits.get(self.code, TITLE_MAX),
            "min": DESCRIPTION_MIN,
        }


def snippet_findings(title: str, meta_title: str, meta_description: str) -> list[Finding]:
    findings: list[Finding] = []
    shown = (meta_title or title or "").strip()
    if not (meta_title or "").strip():
        findings.append(Finding("seo.title_missing", "meta_title"))
    full = len(shown + SITE_SUFFIX)
    if full > TITLE_MAX:
        findings.append(Finding("seo.title_long", "meta_title", full))
    elif shown and len(shown) < TITLE_MIN:
        findings.append(Finding("seo.title_short", "meta_title", len(shown)))
    description = (meta_description or "").strip()
    if not description:
        findings.append(Finding("seo.description_missing", "meta_description"))
    elif len(description) > DESCRIPTION_MAX:
        findings.append(Finding("seo.description_long", "meta_description", len(description)))
    elif len(description) < DESCRIPTION_MIN:
        findings.append(Finding("seo.description_short", "meta_description", len(description)))
    return findings


def revision_findings(revision: object | None) -> list[Finding]:
    """Findings of a page revision (``PageRevision``); none for a language not written yet."""
    if revision is None:
        return []
    return snippet_findings(
        getattr(revision, "title", ""),
        getattr(revision, "meta_title", ""),
        getattr(revision, "meta_description", ""),
    )


def summary(findings: list[Finding]) -> str:
    """Short list-column text: ✓ or ⚠ with the problems' count."""
    if not findings:
        return "✓"
    return f"⚠ {len(findings)}"
