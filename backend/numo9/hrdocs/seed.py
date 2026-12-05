"""Built-in letter templates (M-05-T02): ``data/builtin_templates.json``.

Five English templates — employment offer, confirmation of employment, salary change,
termination, reference — and their French variant slots (M-05-T11), seeded for an organisation
the first time its templates are read (``ensure_builtin_templates``, idempotent: an existing
built-in, edited or not, is left alone; a deleted one is not recreated). ``restore_builtin``
puts the original subject and body back (a new version). Names are translated
(``BUILTIN_NAMES``: the French catalogue carries them, gap 42).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

from django.utils import translation
from django.utils.translation import gettext_lazy as _

from numo9.tenancy.context import org_context

from .models import LetterTemplate

SEED_FILE = Path(__file__).parent / "data" / "builtin_templates.json"

#: The built-in names, translated with the catalogue (fr-CA: "Offre d'emploi", …).
BUILTIN_NAMES: dict[str, Any] = {
    "employment_offer": _("Employment offer"),
    "employment_confirmation": _("Confirmation of employment"),
    "salary_change": _("Salary change"),
    "termination": _("Termination of employment"),
    "reference": _("Reference letter"),
}


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_FILE.read_text(encoding="utf-8"))
    return data


def builtin(key: str) -> dict[str, Any]:
    return next(row for row in load_seed()["templates"] if row["key"] == key)


def ensure_builtin_templates(organisation: Any) -> int:
    """Create the organisation's missing built-ins — the English templates and their French
    variant **slots** (M-05-T11: same key and i18n key, French name, empty subject and body until
    the organisation writes them; a letter for a French-speaking employee uses the English text
    meanwhile, ``generate.variant_for``). Returns how many rows were added; an existing built-in,
    edited or archived, is left alone."""
    added = 0
    with org_context(organisation):
        existing = set(
            LetterTemplate.objects.unscoped(reason="built-in templates seed")
            .filter(organisation=organisation, is_builtin=True)
            .values_list("key", "language")
        )
        for row in load_seed()["templates"]:
            for language in ("en-ca", "fr-ca"):
                if (row["key"], language) in existing:
                    continue
                english = language == "en-ca"
                with translation.override(language):
                    name = row["name"] if english else str(BUILTIN_NAMES[row["key"]])
                template = LetterTemplate(
                    organisation=organisation,
                    key=row["key"],
                    letter_type=row["letter_type"],
                    language=language,
                    name=name,
                    subject=row["subject"] if english else "",
                    body=row["body"] if english else "",
                    i18n_key=row["i18n_key"],
                )
                template.is_builtin = True
                template.save()
                added += 1
    return added


def is_slot(template: LetterTemplate) -> bool:
    """An unwritten variant (M-05-T11): no body yet."""
    return not template.body.strip()


def restore_builtin(template: LetterTemplate) -> LetterTemplate:
    """Put the seeded English subject and body back (a new version when they differ)."""
    if not template.is_builtin or template.language != "en-ca":
        raise ValueError("Only an English built-in template can be restored.")
    row = builtin(template.key)
    template.subject, template.body = row["subject"], row["body"]
    template.save()
    return template
