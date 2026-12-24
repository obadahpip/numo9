"""Translator workbench (X-01-T23, ADR-0021) — the platform console's Translations screen.

Lists every message of the frontend (ICU JSON) and backend (gettext) catalogues with its English
source, its French text, its status (i18n_sync: missing / needs_review / translated / approved),
a screenshot (X-01-T24's ``i18n/screenshots/index.json``) and glossary hints (the fr-CA
forbidden terms found in the French text, X-01-T16). Saving checks the French (ICU validity and
the English's arguments, forbidden terms) and **writes through the translation management system's
API** (Weblate, X-01-T02): the TMS commits it and its bot opens the sync pull request — the
console never edits the repository. Without a configured TMS the save is refused
(``i18n.tms.not_configured``), nothing is lost on screen.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from typing import Any

from django.utils.translation import gettext_lazy as _

from tools import check_icu, glossary_lint, i18n_sync
from tools.check_icu import IcuError, icu_arguments
from tools.i18n_catalogs import REPO_ROOT

from . import tms
from .errors import define

SCREENSHOTS_FILE = REPO_ROOT / "i18n" / "screenshots" / "index.json"
SURFACES = ("frontend", "backend")
PAGE_SIZE = 50

TMS_NOT_CONFIGURED = define(
    "i18n.tms.not_configured",
    _(
        "The translation server isn't set up on this environment, so the change wasn't saved. "
        "Ask the platform team to configure it (NUMO9_TMS_URL)."
    ),
    503,
)
TMS_FAILED = define(
    "i18n.tms.failed",
    _("The translation server didn't accept the change. Try again in a few minutes."),
    502,
)
UNKNOWN_KEY = define("i18n.workbench.unknown_key", _("This message no longer exists."), 404)
INVALID_TRANSLATION = define(
    "i18n.workbench.invalid",
    _("The French text can't be saved as it is: %(problems)s"),
)


@dataclass
class Row:
    surface: str
    key: str
    source: str
    target: str
    status: str
    screenshot: str | None = None
    hints: list[str] = field(default_factory=list)


@lru_cache(maxsize=1)
def _fr_terms() -> list[Any]:
    try:
        return glossary_lint.rules("fr-CA")
    except FileNotFoundError:
        # The glossary isn't shipped with this deployment: the workbench works without hints.
        return []


def hints(target: str) -> list[str]:
    """Glossary advice for a French text: each forbidden term found and what to use."""
    text = glossary_lint.visible_text(target)
    found = []
    for term in _fr_terms():
        for hit in term.matches(text):
            found.append(f"« {hit} » → {term.use}")
    return found


def screenshots() -> dict[str, str]:
    if not SCREENSHOTS_FILE.exists():
        return {}
    data = json.loads(SCREENSHOTS_FILE.read_text(encoding="utf-8"))
    return {key: str(value) for key, value in data.get("keys", {}).items()}


def rows(surface: str) -> list[Row]:
    entries = i18n_sync.SURFACES[surface]()
    state = i18n_sync.merge_state(
        entries, i18n_sync.load_state(i18n_sync.STATE_DIR / f"{surface}.json")
    )
    shots = screenshots() if surface == "frontend" else {}
    return [
        Row(
            surface=surface,
            key=entry.key,
            source=entry.source,
            target=entry.target if entry.target != entry.source else "",
            status=state[entry.key]["status"],
            screenshot=shots.get(entry.key),
            hints=hints(entry.target) if entry.target else [],
        )
        for entry in entries
    ]


def listing(surface: str, status: str = "", query: str = "", page: int = 1) -> dict[str, Any]:
    found = rows(surface)
    counts = dict.fromkeys(i18n_sync.STATUSES, 0)
    for row in found:
        counts[row.status] += 1
    if status:
        found = [row for row in found if row.status == status]
    if query:
        needle = query.lower()
        found = [
            row
            for row in found
            if needle in row.key.lower()
            or needle in row.source.lower()
            or needle in row.target.lower()
        ]
    start = (max(page, 1) - 1) * PAGE_SIZE
    return {
        "surface": surface,
        "counts": counts,
        "count": len(found),
        "page": max(page, 1),
        "page_size": PAGE_SIZE,
        "results": [asdict(row) for row in found[start : start + PAGE_SIZE]],
    }


def find(surface: str, key: str) -> Row | None:
    return next((row for row in rows(surface) if row.key == key), None)


def problems(row: Row, target: str) -> list[str]:
    """Why a French text can't be saved (empty list = it can)."""
    found: list[str] = []
    if not target.strip():
        return [str(_("the French text is empty"))]
    if row.surface == "frontend":
        try:
            french = icu_arguments(target)
            english = icu_arguments(row.source)
        except IcuError as exc:
            return [f"ICU: {exc}"]
        if french != english:
            found.append(
                str(_("use exactly the arguments of the English: %(names)s"))
                % {"names": ", ".join("{" + n + "}" for n in sorted(english)) or "—"}
            )
    else:
        wanted, _bad = check_icu._po_placeholders(row.source)
        names, _bad = check_icu._po_placeholders(target)
        if names != wanted:
            found.append(
                str(_("use exactly the placeholders of the English: %(names)s"))
                % {"names": ", ".join(f"%({n})s" for n in sorted(wanted)) or "—"}
            )
    found += hints(target)
    return found


def save(surface: str, key: str, target: str, status: str) -> Row:
    """Check the French and write it to the TMS. Raises CatalogueError (404/400/503/502)."""
    from .errors import api_error

    row = find(surface, key)
    if row is None:
        raise api_error(UNKNOWN_KEY)
    wrong = problems(row, target)
    if wrong:
        raise api_error(INVALID_TRANSLATION, problems="; ".join(wrong))
    client = tms.client_from_settings()
    if client is None:
        raise api_error(TMS_NOT_CONFIGURED)
    lookup = key if surface == "frontend" else row.source.split("\n")[0]
    try:
        unit = client.find_unit(surface, tms.LANGUAGES["fr-CA"], lookup)
        if unit is None:
            raise api_error(UNKNOWN_KEY)
        client.write_unit(int(unit["id"]), target, status)
    except tms.TMSError as exc:
        raise api_error(TMS_FAILED) from exc
    row.target, row.status, row.hints = target, status, []
    return row
