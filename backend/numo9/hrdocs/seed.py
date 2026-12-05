"""Built-in letter templates (M-05-T02): ``data/builtin_templates.json``.

Five English templates — employment offer, confirmation of employment, salary change,
termination, reference — seeded for an organisation the first time its templates are read
(``ensure_builtin_templates``, idempotent: an existing built-in, edited or not, is left alone; a
deleted one is not recreated). ``restore_builtin`` puts the original subject and body back (a new
version). Names are translated (``BUILTIN_NAMES``: the French catalogue carries them, gap 42).
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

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
    """Create the organisation's missing English built-ins; returns how many were added."""
    added = 0
    with org_context(organisation):
        existing = set(
            LetterTemplate.objects.unscoped(reason="built-in templates seed")
            .filter(organisation=organisation, is_builtin=True, language="en-ca")
            .values_list("key", flat=True)
        )
        for row in load_seed()["templates"]:
            if row["key"] in existing:
                continue
            template = LetterTemplate(
                organisation=organisation,
                key=row["key"],
                letter_type=row["letter_type"],
                language="en-ca",
                name=row["name"],
                subject=row["subject"],
                body=row["body"],
                i18n_key=row["i18n_key"],
            )
            template.is_builtin = True
            template.save()
            added += 1
    return added


def restore_builtin(template: LetterTemplate) -> LetterTemplate:
    """Put the seeded English subject and body back (a new version when they differ)."""
    if not template.is_builtin or template.language != "en-ca":
        raise ValueError("Only an English built-in template can be restored.")
    row = builtin(template.key)
    template.subject, template.body = row["subject"], row["body"]
    template.save()
    return template
