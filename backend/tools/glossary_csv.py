"""glossary_csv — the French (Canada) glossary ``docs/i18n/glossary_fr-CA.csv`` (X-02-T02, T04).

    python backend/tools/glossary_csv.py                 # validate; exit 1 on an error
    python backend/tools/glossary_csv.py --tms-csv out.csv   # + Weblate glossary import file

Columns: ``id`` (G0001…), ``domain``, ``en_term``, ``fr_term``, ``definition``, ``source`` (the
publication(s) where the French term is used, by name — docs/i18n/sources.md), ``status``
(``draft`` → ``open_question`` → ``approved`` / ``rejected``; set by the review sessions),
``avoid`` (French variants not to use, ``;``-separated — enforced by glossary_lint once the row is
``approved``) and ``notes``.

Validation: header, unique ids and (domain, EN term) pairs, required fields, known status and
domain, at least ``MIN_TERMS`` rows, every domain of the phase plan present, every open question
of Phase 6 §1.4 listed with status ``open_question`` (or decided), an ``avoid`` entry never equal
to the French term.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path

if __package__ in (None, ""):  # executed as a script
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools.check_glossary import BannedTerm
from tools.i18n_catalogs import REPO_ROOT

GLOSSARY_CSV = REPO_ROOT / "docs" / "i18n" / "glossary_fr-CA.csv"
COLUMNS = (
    "id",
    "domain",
    "en_term",
    "fr_term",
    "definition",
    "source",
    "status",
    "avoid",
    "notes",
)
STATUSES = ("draft", "open_question", "approved", "rejected")
#: The domains of the X-02-T02 task line, plus the screen groups of X-02 that need their own.
REQUIRED_DOMAINS = ("accounting", "tax", "payroll", "inventory", "finance", "saas")
DOMAINS = (
    *REQUIRED_DOMAINS,
    "sales",
    "purchases",
    "banking",
    "assets",
    "projects",
    "practice",
    "contacts",
)
#: Phase 6 §1.4 open questions — EN terms that must be in the glossary.
OPEN_QUESTIONS = (
    "organisation",
    "package",
    "founding offer",
    "demo",
    "Quebec contacts default to French",
)
MIN_TERMS = 300


@dataclass(frozen=True)
class Term:
    id: str
    domain: str
    en_term: str
    fr_term: str
    definition: str
    source: str
    status: str
    avoid: tuple[str, ...]
    notes: str

    @property
    def approved(self) -> bool:
        return self.status == "approved"


def load(path: Path = GLOSSARY_CSV) -> list[Term]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise ValueError(f"{path.name}: header must be {','.join(COLUMNS)}")
        return [
            Term(
                id=row["id"].strip(),
                domain=row["domain"].strip(),
                en_term=row["en_term"].strip(),
                fr_term=row["fr_term"].strip(),
                definition=row["definition"].strip(),
                source=row["source"].strip(),
                status=row["status"].strip(),
                avoid=tuple(a.strip() for a in (row["avoid"] or "").split(";") if a.strip()),
                notes=(row["notes"] or "").strip(),
            )
            for row in reader
        ]


def validate(terms: list[Term], *, min_terms: int = MIN_TERMS) -> list[str]:
    errors: list[str] = []
    ids: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    for term in terms:
        where = term.id or "(no id)"
        if not term.id or term.id in ids:
            errors.append(f"{where}: missing or duplicate id")
        ids.add(term.id)
        pair = (term.domain, term.en_term.lower())
        if pair in pairs:
            errors.append(f"{where}: duplicate EN term {term.en_term!r} in {term.domain}")
        pairs.add(pair)
        for name in ("en_term", "fr_term", "definition", "source"):
            if not getattr(term, name):
                errors.append(f"{where}: {name} is empty")
        if term.status not in STATUSES:
            errors.append(f"{where}: status {term.status!r} not in {', '.join(STATUSES)}")
        if term.domain not in DOMAINS:
            errors.append(f"{where}: domain {term.domain!r} not in {', '.join(DOMAINS)}")
        for variant in term.avoid:
            if variant.lower() == term.fr_term.lower():
                errors.append(f"{where}: avoid lists the French term itself ({variant!r})")
    if len(terms) < min_terms:
        errors.append(f"{len(terms)} terms; at least {min_terms} are required")
    present = {t.domain for t in terms}
    errors += [f"domain {d!r} has no term" for d in REQUIRED_DOMAINS if d not in present]
    by_en = {t.en_term: t for t in terms}
    for question in OPEN_QUESTIONS:
        if question not in by_en:
            errors.append(f"open question {question!r} (Phase 6 §1.4) is not listed")
    return errors


def _variant_pattern(variant: str) -> re.Pattern[str]:
    words = r"\s+".join(re.escape(word) for word in variant.split())
    return re.compile(rf"(?<!\w){words}(?!\w)", re.IGNORECASE)


def banned_terms(
    terms: list[Term] | None = None, statuses: tuple[str, ...] = ("approved",)
) -> list[BannedTerm]:
    """The ``avoid`` variants of glossary rows in ``statuses`` as fr-CA lint rules (X-02-T04):
    approved rows are enforced on CI; drafts can be checked as warnings (--with-draft)."""
    rules = []
    for term in load() if terms is None else terms:
        if term.status not in statuses:
            continue
        for variant in term.avoid:
            rules.append(
                BannedTerm(
                    term=f"{variant} ({term.id})",
                    pattern=_variant_pattern(variant),
                    exclude=None,
                    use=f"{term.fr_term} (glossary {term.id}, {term.status})",
                    gap="gap-38",
                    allow=frozenset(),
                )
            )
    return rules


def tms_rows(terms: list[Term]) -> list[dict[str, str]]:
    """Weblate glossary import (CSV with ``source``, ``target``, ``explanation``): rejected rows
    are left out; the status travels in the explanation so translators see undecided terms."""
    return [
        {
            "source": t.en_term,
            "target": t.fr_term,
            "explanation": f"[{t.status}] {t.definition} — {t.source}",
        }
        for t in terms
        if t.status != "rejected"
    ]


def write_tms_csv(terms: list[Term], path: Path) -> int:
    rows = tms_rows(terms)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=("source", "target", "explanation"))
        writer.writeheader()
        writer.writerows(rows)
    return len(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--glossary", type=Path, default=GLOSSARY_CSV)
    parser.add_argument("--tms-csv", type=Path, help="write the Weblate glossary import file")
    args = parser.parse_args(argv)
    try:
        terms = load(args.glossary)
    except ValueError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1
    errors = validate(terms)
    for error in errors:
        print(f"error: {error}", file=sys.stderr)
    counts = {s: sum(t.status == s for t in terms) for s in STATUSES}
    summary = ", ".join(f"{n} {s}" for s, n in counts.items() if n)
    print(f"glossary_csv: {len(terms)} terms ({summary}); {len(errors)} error(s)")
    if args.tms_csv and not errors:
        print(f"glossary_csv: {write_tms_csv(terms, args.tms_csv)} rows → {args.tms_csv}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
