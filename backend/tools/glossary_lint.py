"""glossary_lint — forbidden terms per locale (X-01-T16; gaps #31, #38; ADR-0021).

    python scripts/i18n/glossary_lint.py                    # en-CA and fr-CA
    python scripts/i18n/glossary_lint.py --locale fr-CA
    python scripts/i18n/glossary_lint.py --locale fr-CA --json x.json --po y.po --template z.txt

- en-CA: the existing list backend/tools/glossary.toml (VAT, annual leave, Organization,
  Check(s), …) over the en-CA catalogues — the same rules as check_glossary (one source).
- fr-CA: i18n/glossary_forbidden_fr-CA.toml (TVA / taxe à valeur ajoutée, chèque misspellings,
  e-mail → courriel, congé annuel, …) over frontend/messages/fr-CA.json values, the msgstr of
  backend/locale/fr_CA/…/django.po and the French email templates (*.fr-ca.*).
Text inside placeholders ({amount}, %(name)s), template tags and HTML tags is not scanned, nor
French entries that are still the English placeholder (they are "missing" in i18n_report).
Exit code 1 if a forbidden term is found.

X-02-T04: the fr-CA rules also include the ``avoid`` variants of every **approved** row of the
glossary docs/i18n/glossary_fr-CA.csv (tools/glossary_csv.py); ``--with-draft`` also checks the
rows still in review (draft, open_question) and prints those hits as warnings only.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

if __package__ in (None, ""):  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import glossary_csv
from tools.check_glossary import GLOSSARY_FILE, BannedTerm, load_glossary, scan
from tools.i18n_catalogs import (
    BACKEND_LOCALE_DIR,
    FRONTEND_MESSAGES_DIR,
    REPO_ROOT,
    load_json_catalogue,
    load_po,
)

FR_GLOSSARY = REPO_ROOT / "i18n" / "glossary_forbidden_fr-CA.toml"
LOCALES = ("en-CA", "fr-CA")
_HIDDEN = re.compile(r"{%.*?%}|{{.*?}}|%\(\w+\)[sdif]|<[^>]+>|\{[^{}]*\}", re.DOTALL)


def visible_text(text: str) -> str:
    """Text a reader sees: placeholders, template tags and HTML tags blanked out."""
    previous = None
    while previous != text:  # nested ICU arguments: {n, plural, one {…} other {…}}
        previous, text = text, _HIDDEN.sub(" ", text)
    return text


def rules(locale: str, path: Path | None = None) -> list[BannedTerm]:
    terms = load_glossary(path or (GLOSSARY_FILE if locale == "en-CA" else FR_GLOSSARY))
    if locale == "fr-CA" and path is None:
        terms += glossary_csv.banned_terms()
    return terms


def draft_rules(locale: str) -> list[BannedTerm]:
    """Glossary rows still in review (warnings only)."""
    if locale != "fr-CA":
        return []
    return glossary_csv.banned_terms(statuses=("draft", "open_question"))


def texts_for(
    locale: str,
    json_files: list[Path] | None = None,
    po_files: list[Path] | None = None,
    templates: list[Path] | None = None,
) -> dict[str, tuple[str, dict[str, str]]]:
    """``origin → (label, {key: visible text})`` of a locale's catalogues."""
    explicit = json_files is not None or po_files is not None or templates is not None
    if not explicit:
        json_files = [FRONTEND_MESSAGES_DIR / f"{locale}.json"]
        po_files = [BACKEND_LOCALE_DIR / locale.replace("-", "_") / "LC_MESSAGES" / "django.po"]
        suffix = locale.lower()
        templates = sorted(REPO_ROOT.glob(f"backend/numo9/*/templates/email/*/*.{suffix}.*"))
    result: dict[str, tuple[str, dict[str, str]]] = {}
    for path in json_files or []:
        catalogue = load_json_catalogue(path)
        english_file = path.with_name("en-CA.json")
        if locale != "en-CA" and english_file.exists() and english_file != path:
            # English placeholders still waiting for French are "missing" (i18n_report), not
            # glossary errors in French.
            english = load_json_catalogue(english_file)
            catalogue = {k: v for k, v in catalogue.items() if v != english.get(k)}
        result[str(path)] = (path.name, {k: visible_text(v) for k, v in catalogue.items()})
    for path in po_files or []:
        entries = load_po(path)
        if locale == "en-CA":  # English source text is the msgid
            texts = {e.key: visible_text(e.msgid + " " + (e.msgid_plural or "")) for e in entries}
        else:
            texts = {
                e.key: visible_text(" ".join(e.msgstr))
                for e in entries
                if " ".join(e.msgstr) not in (e.msgid, e.msgid_plural)
            }
        result[str(path)] = (path.name, texts)
    if templates:
        texts = {}
        for path in templates:
            source_file = path.with_name(path.name.replace(".fr-ca.", ".en-ca."))
            if (
                source_file != path
                and source_file.exists()
                and source_file.read_text("utf-8") == (path.read_text("utf-8"))
            ):
                continue
            shown = path.relative_to(REPO_ROOT) if path.is_relative_to(REPO_ROOT) else path
            texts[str(shown)] = visible_text(path.read_text(encoding="utf-8"))
        result["templates"] = ("email templates", texts)
    return result


def lint(
    locale: str,
    terms: list[BannedTerm] | None = None,
    **sources: list[Path] | None,
) -> list[str]:
    terms = terms if terms is not None else rules(locale)
    problems: list[str] = []
    for label, texts in texts_for(locale, **sources).values():
        problems += scan(texts, terms, f"{locale} {label}")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--locale", choices=LOCALES, action="append")
    parser.add_argument("--json", type=Path, action="append")
    parser.add_argument("--po", type=Path, action="append")
    parser.add_argument("--template", type=Path, action="append")
    parser.add_argument("--glossary", type=Path, help="forbidden-terms TOML (one locale)")
    parser.add_argument(
        "--with-draft",
        action="store_true",
        help="also check glossary rows not yet approved (printed as warnings, exit code unchanged)",
    )
    args = parser.parse_args(argv)
    problems: list[str] = []
    warnings: list[str] = []
    explicit = args.json or args.po or args.template
    for locale in args.locale or LOCALES:
        terms = rules(locale, args.glossary)
        if explicit:
            problems += lint(
                locale, terms, json_files=args.json, po_files=args.po, templates=args.template
            )
        else:
            problems += lint(locale, terms)
        if args.with_draft and not args.glossary:
            drafts = draft_rules(locale)
            if drafts:
                sources = {"json_files": args.json, "po_files": args.po, "templates": args.template}
                warnings += lint(locale, drafts, **(sources if explicit else {}))
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    print(
        f"glossary_lint: {len(problems)} forbidden term(s)"
        + (f", {len(warnings)} draft-glossary warning(s)" if args.with_draft else "")
    )
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
