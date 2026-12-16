"""i18n_report — French (fr-CA) completeness per surface (X-01-T14, X-01-T22, ADR-0021).

    python backend/tools/i18n_report.py                          # Markdown table on stdout
    python backend/tools/i18n_report.py --json-out r.json --md-out r.md
    python backend/tools/i18n_report.py --fail-on-missing        # exit 1 if a key lacks French
    python backend/tools/i18n_report.py --surface frontend --surface mobile --fail-on-missing

Surfaces and what counts as one key:

- backend — a gettext msgid not used by email or PDF templates (fr_CA django.po);
- frontend — an ICU message id (frontend/messages/{en-CA,fr-CA}.json + i18n/state);
- emails — each part (subject, text, HTML) of templates/email/<name>/*.en-ca.* against its
  *.fr-ca.* sibling, and every msgid of the allauth account emails;
- pdfs — a msgid of a printed-document template ({% translate %}, {% blocktranslate %};
  templates/**/*.html outside email/ and admin/);
- cms — a page, blog article or FAQ item (a French locale exists) and a media asset (French
  alt text); CMS export JSON — the seed by default, the database in ``manage.py i18n_report``;
- mobile — an ICU message id of the exported catalogue (mobile/locales/{en-CA,fr-CA}.json).

Areas (``--area portal``, X-03-T12): the client portal on its own — the frontend ``portal*``
message ids and the gettext msgids written in ``numo9/portal`` — "0 missing in portal/*".

Statuses: missing / needs_review / translated / approved (i18n_sync). CI runs the report on
every build (artefact) and, on ``release/*``, with ``--fail-on-missing`` (blocking gate).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

if __package__ in (None, ""):  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import i18n_sync
from tools.i18n_catalogs import REPO_ROOT, load_json_catalogue, parse_po

BACKEND_DIR = REPO_ROOT / "backend"
APPS_DIR = BACKEND_DIR / "numo9"
PO_FILE = BACKEND_DIR / "locale" / "fr_CA" / "LC_MESSAGES" / "django.po"
CMS_SEED = APPS_DIR / "website_cms" / "seed" / "initial_pages.json"
MOBILE_DIR = REPO_ROOT / "mobile" / "locales"
SURFACES = ("backend", "frontend", "emails", "pdfs", "cms", "mobile")
#: Areas reported across surfaces: frontend id prefix, backend app directory.
AREAS = {"portal": ("portal", APPS_DIR / "portal")}
_GETTEXT = re.compile(
    r"(?<![\w.])(?:_|gettext|gettext_lazy|pgettext_lazy)\(\s*((?:\"(?:[^\"\\]|\\.)*\"\s*)+)"
)
_LITERAL = re.compile(r'"((?:[^"\\]|\\.)*)"')
EXAMPLES = 20


@dataclass
class SurfaceReport:
    surface: str
    total: int = 0
    missing: int = 0
    needs_review: int = 0
    translated: int = 0
    approved: int = 0
    #: The first missing keys (to fix), at most EXAMPLES.
    examples: list[str] = field(default_factory=list)
    note: str = ""

    def add(self, key: str, status: str) -> None:
        self.total += 1
        setattr(self, status, getattr(self, status) + 1)
        if status == "missing" and len(self.examples) < EXAMPLES:
            self.examples.append(key)


# ---------------------------------------------------------------------------- templates

_TRANSLATE = re.compile(r"""{%\s*(?:translate|trans)\s+(["'])(.*?)\1[^%]*%}""", re.DOTALL)
_BLOCK = re.compile(
    r"{%\s*(?:blocktranslate|blocktrans)\b([^%]*)%}(.*?){%\s*(?:endblocktranslate|endblocktrans)\s*%}",
    re.DOTALL,
)
_VARIABLE = re.compile(r"{{\s*([\w.]+)\s*}}")


def template_msgids(text: str) -> set[str]:
    """msgids of ``{% translate %}`` and ``{% blocktranslate %}`` (as makemessages writes them)."""
    found = {match.group(2) for match in _TRANSLATE.finditer(text)}
    for options, body in _BLOCK.findall(text):
        body = body.split("{% plural %}")[0]
        if "trimmed" in options:
            body = " ".join(line.strip() for line in body.strip().splitlines() if line.strip())
        found.add(_VARIABLE.sub(lambda m: f"%({m.group(1)})s", body))
    return found


_TAGS = re.compile(r"{%.*?%}|{{.*?}}|<[^>]+>", re.DOTALL)


def _has_words(text: str) -> bool:
    """Whether a template has text of its own (not only tags and variables)."""
    return bool(re.search(r"[A-Za-zÀ-ÿ]{2,}", _TAGS.sub(" ", text)))


def _templates(pattern: str) -> list[Path]:
    return sorted(APPS_DIR.glob(f"*/templates/{pattern}"))


def pdf_templates() -> list[Path]:
    return [
        path
        for path in _templates("**/*.html")
        if "/email/" not in path.as_posix() and "/admin/" not in path.as_posix()
    ]


def allauth_email_templates() -> list[Path]:
    return _templates("account/email/*.txt")


# ---------------------------------------------------------------------------- surfaces


def _po_statuses(po_file: Path = PO_FILE) -> dict[str, str]:
    """``msgid → status`` of the French catalogue (state approvals applied)."""
    text = po_file.read_text(encoding="utf-8")
    fuzzy = i18n_sync._fuzzy_keys(text)
    state = i18n_sync.load_state(i18n_sync.STATE_DIR / "backend.json")
    result: dict[str, str] = {}
    for entry in parse_po(text):
        source = (
            entry.msgid if entry.msgid_plural is None else f"{entry.msgid}\n{entry.msgid_plural}"
        )
        target = "\n".join(entry.msgstr) if all(entry.msgstr) else ""
        unit = i18n_sync._unit_id(entry.key)
        merged = i18n_sync.merge_state(
            [i18n_sync.Entry(unit, source, target, entry.key in fuzzy)],
            {unit: state[unit]} if unit in state else {},
        )
        result[entry.key] = merged[unit]["status"]
    return result


def _msgid_surface(
    name: str, msgids: Iterable[str], statuses: dict[str, str], note: str = ""
) -> SurfaceReport:
    report = SurfaceReport(name, note=note)
    for msgid in sorted(set(msgids)):
        report.add(msgid, statuses.get(msgid, "missing"))
    return report


def email_surface(statuses: dict[str, str]) -> SurfaceReport:
    report = SurfaceReport("emails")
    for english in _templates("email/*/*.en-ca.*"):
        french = english.with_name(english.name.replace(".en-ca.", ".fr-ca."))
        key = english.relative_to(APPS_DIR).as_posix()
        if not french.exists() or french.read_text(encoding="utf-8").strip() == "":
            report.add(key, "missing")
        elif french.read_text(encoding="utf-8") == english.read_text(
            encoding="utf-8"
        ) and _has_words(english.read_text(encoding="utf-8")):
            report.add(key, "missing")  # a copy of the English (not a text-free part)
        else:
            report.add(key, "translated")
    allauth = set().union(
        *(template_msgids(p.read_text("utf-8")) for p in allauth_email_templates())
    )
    for msgid in sorted(allauth):
        report.add(msgid, statuses.get(msgid, "missing"))
    return report


def frontend_surface() -> SurfaceReport:
    entries = i18n_sync.frontend_entries()
    state = i18n_sync.merge_state(
        entries, i18n_sync.load_state(i18n_sync.STATE_DIR / "frontend.json")
    )
    report = SurfaceReport("frontend")
    for entry in entries:
        report.add(entry.key, state[entry.key]["status"])
    return report


def mobile_surface(locales_dir: Path = MOBILE_DIR) -> SurfaceReport:
    report = SurfaceReport("mobile")
    english_file, french_file = locales_dir / "en-CA.json", locales_dir / "fr-CA.json"
    if not english_file.exists():
        report.note = "mobile catalogue not exported (scripts/i18n/export_mobile.py)"
        return report
    english = load_json_catalogue(english_file)
    french = load_json_catalogue(french_file) if french_file.exists() else {}
    for key, source in sorted(english.items()):
        target = french.get(key, "")
        # The mobile catalogue is an export of the web one: a French text identical to the English
        # counts as translated when the frontend surface accepts it (same_by_design: reviewed in
        # i18n/same-in-french.json, or only placeholders / numbers).
        same = target == source and not i18n_sync.same_by_design(
            i18n_sync.Entry(key=key, source=source, target=target)
        )
        report.add(key, "missing" if not target.strip() or same else "translated")
    return report


def cms_surface(data: dict[str, Any] | None = None, source: str = "seed") -> SurfaceReport:
    """Pages and articles need a French locale; media assets a French alt text."""
    if data is None:
        data = json.loads(CMS_SEED.read_text(encoding="utf-8"))
    report = SurfaceReport("cms", note=f"source: {source}")
    for page in data.get("pages", []):
        locales = {entry.get("locale") for entry in page.get("locales", [])}
        report.add(f"page:{page.get('key')}", "translated" if "fr-ca" in locales else "missing")
    for kind in ("blog", "faq"):
        groups: dict[str, set[str]] = {}
        for item in data.get(kind, []):
            groups.setdefault(str(item.get("translation_key")), set()).add(str(item.get("locale")))
        for key, locales in sorted(groups.items()):
            report.add(f"{kind}:{key}", "translated" if "fr-ca" in locales else "missing")
    for asset in data.get("media", []):
        has_french = bool(str(asset.get("alt_text_fr") or "").strip())
        report.add(f"media:{asset.get('id')}", "translated" if has_french else "missing")
    return report


def source_msgids(directory: Path) -> set[str]:
    """The msgids of ``_("…")`` / ``gettext_lazy("…")`` calls in the Python files of an app."""
    found: set[str] = set()
    for path in sorted(directory.rglob("*.py")):
        if "migrations" in path.parts:
            continue
        for call in _GETTEXT.finditer(path.read_text(encoding="utf-8")):
            parts = _LITERAL.findall(call.group(1))
            found.add("".join(json.loads(f'"{part}"') for part in parts))
    return found


def area_report(area: str) -> SurfaceReport:
    """One area of the product across the frontend and backend catalogues (X-03-T12)."""
    prefix, app = AREAS[area]
    entries = [e for e in i18n_sync.frontend_entries() if e.key.split(".")[0].startswith(prefix)]
    state = i18n_sync.merge_state(
        entries, i18n_sync.load_state(i18n_sync.STATE_DIR / "frontend.json")
    )
    report = SurfaceReport(area)
    for entry in entries:
        report.add(entry.key, state[entry.key]["status"])
    statuses = _po_statuses()
    for msgid in sorted(source_msgids(app)):
        report.add(f"backend:{msgid}", statuses.get(msgid, "missing"))
    return report


def build_report(
    surfaces: Iterable[str] = SURFACES,
    cms_data: dict[str, Any] | None = None,
    cms_source: str = "seed",
) -> list[SurfaceReport]:
    wanted = list(surfaces)
    statuses = _po_statuses()
    pdf_ids: set[str] = set().union(
        *(template_msgids(p.read_text("utf-8")) for p in pdf_templates())
    )
    email_ids: set[str] = set().union(
        *(template_msgids(p.read_text("utf-8")) for p in allauth_email_templates())
    )
    builders: dict[str, Callable[[], SurfaceReport]] = {
        "backend": lambda: _msgid_surface("backend", set(statuses) - pdf_ids - email_ids, statuses),
        "frontend": frontend_surface,
        "emails": lambda: email_surface(statuses),
        "pdfs": lambda: _msgid_surface("pdfs", pdf_ids, statuses),
        "cms": lambda: cms_surface(cms_data, cms_source),
        "mobile": lambda: mobile_surface(MOBILE_DIR),
    }
    return [builders[name]() for name in SURFACES if name in wanted]


# ---------------------------------------------------------------------------- output


def to_json(reports: list[SurfaceReport]) -> str:
    return (
        json.dumps({"locale": "fr-CA", "surfaces": [asdict(r) for r in reports]}, indent=2) + "\n"
    )


def to_markdown(reports: list[SurfaceReport]) -> str:
    lines = [
        "# fr-CA translation report",
        "",
        "| Surface | Total | Missing | Needs review | Translated | Approved |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for r in reports:
        lines.append(
            f"| {r.surface} | {r.total} | {r.missing} | {r.needs_review} | {r.translated} | "
            f"{r.approved} |"
        )
    for r in reports:
        if r.note:
            lines.append(f"\n- {r.surface}: {r.note}")
        if r.examples:
            lines.append(f"\n**{r.surface} — first missing keys**\n")
            lines.extend(f"- `{key}`" for key in r.examples)
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--surface", action="append", choices=SURFACES)
    parser.add_argument("--area", action="append", choices=sorted(AREAS))
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--md-out", type=Path)
    parser.add_argument(
        "--fail-on-missing",
        action="store_true",
        help="exit 1 when any key of the selected surfaces lacks French (release gate)",
    )
    args = parser.parse_args(argv)
    reports = (
        [area_report(a) for a in args.area]
        if args.area and not args.surface
        else build_report(args.surface or SURFACES) + [area_report(a) for a in args.area or []]
    )
    markdown = to_markdown(reports)
    if args.json_out:
        args.json_out.write_text(to_json(reports), encoding="utf-8")
    if args.md_out:
        args.md_out.write_text(markdown, encoding="utf-8")
    print(markdown)
    missing = sum(r.missing for r in reports)
    if args.fail_on_missing and missing:
        print(f"i18n_report: {missing} key(s) without French (fr-CA)", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
