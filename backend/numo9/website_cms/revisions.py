"""Revision history of a page language (Q-03-T05): history, comparison and rollback.

- ``history(page_locale)`` — every revision, newest first, with who saved it, its note, the one it
  restored and which one is on the site;
- ``compare(older, newer)`` — what changed between two revisions: page fields changed, blocks
  added / removed / changed (by block id, so a moved block is "moved", not removed and added)
  and a line diff of a readable text form of each revision;
- ``rollback(page_locale, number)`` — restores an earlier revision by writing a **new** revision
  with its content (``restored_from`` names it, note "Restored from version n"): history is never
  rewritten, and the content is validated again (an image archived since is reported).
"""

from __future__ import annotations

import difflib
import json
from dataclasses import dataclass, field
from typing import Any

from django.utils.translation import gettext

from . import errors, services
from .errors import CmsError
from .models import PageLocale, PageRevision

PAGE_FIELDS = ("title", "meta_title", "meta_description")


def history(page_locale: PageLocale) -> list[PageRevision]:
    return list(
        page_locale.revisions.select_related("created_by", "restored_from").order_by("-number")
    )


def get_revision(page_locale: PageLocale, number: int) -> PageRevision:
    revision = page_locale.revisions.filter(number=number).first()
    if revision is None:
        raise CmsError(errors.REVISION_NOT_FOUND, number=number)
    return revision


def text_form(revision: PageRevision) -> list[str]:
    """A readable, stable text form of a revision: page fields, then each block as JSON."""
    lines = [f"{name}: {getattr(revision, name)}" for name in PAGE_FIELDS]
    for position, block in enumerate(revision.blocks, start=1):
        lines.append(f"── {position} · {block.get('type')} ({block.get('id')})")
        dumped = json.dumps(block.get("data", {}), indent=2, ensure_ascii=False, sort_keys=True)
        lines.extend(dumped.splitlines())
    return lines


@dataclass
class Comparison:
    older: PageRevision
    newer: PageRevision
    fields: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)
    lines: list[tuple[str, str]] = field(default_factory=list)  # (kind, text): +, -, @, " "

    @property
    def identical(self) -> bool:
        return not (self.fields or self.added or self.removed or self.changed or self.moved)


def compare(older: PageRevision, newer: PageRevision) -> Comparison:
    result = Comparison(older, newer)
    result.fields = [n for n in PAGE_FIELDS if getattr(older, n) != getattr(newer, n)]
    before = {b["id"]: b for b in older.blocks}
    after = {b["id"]: b for b in newer.blocks}
    result.added = [i for i in after if i not in before]
    result.removed = [i for i in before if i not in after]
    result.changed = [i for i in after if i in before and before[i] != after[i]]
    kept_before = [i for i in before if i in after]
    kept_after = [i for i in after if i in before]
    result.moved = [
        i for n, i in enumerate(kept_after) if kept_before.index(i) != n and i not in result.changed
    ]
    for line in difflib.unified_diff(
        text_form(older), text_form(newer), f"v{older.number}", f"v{newer.number}", lineterm=""
    ):
        if line.startswith(("---", "+++")):
            continue
        kind = line[:1] if line[:1] in "+-@" else " "
        result.lines.append((kind, line))
    return result


def rollback(page_locale: PageLocale, number: int, *, user: Any = None) -> PageRevision:
    """Write a new revision with the content of revision ``number`` (re-validated)."""
    source = get_revision(page_locale, number)
    return services.save_revision(
        page_locale.page,
        page_locale.locale,
        slug=page_locale.slug,
        title=source.title,
        meta_title=source.meta_title,
        meta_description=source.meta_description,
        blocks=source.blocks,
        note=gettext("Restored from version %(number)s") % {"number": source.number},
        user=user,
        restored_from=source,
    )
