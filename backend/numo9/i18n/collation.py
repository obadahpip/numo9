"""Accent-insensitive search and French (Canada) collation (X-01-T20, ADR-0021).

- **Sorting names**: ``order_by(collated("display_name"))`` sorts with the ICU collation
  ``fr-CA-x-icu`` — ``École`` sorts with the E's, ``Élise`` before ``Émile``, case and accents
  second-level, the same order for English and French users (it is also correct for English).
  A list sorted this way is backed by an expression index on ``COLLATE "fr-CA-x-icu"``.
- **Searching**: ``unaccented_icontains("display_name", "elise")`` matches ``Élise`` — PostgreSQL
  ``unaccent`` on the column, the query folded the same way in Python (``fold``). Global search
  (A-09) already indexes ``unaccent`` text.
"""

from __future__ import annotations

from typing import Any

from django.db.models import CharField, F, Func, Q, QuerySet
from django.db.models.functions import Collate

from numo9.workspace.search import fold

#: PostgreSQL's predefined ICU collation for French (Canada).
COLLATION = "fr-CA-x-icu"
#: Created by migrations where missing (PostgreSQL ships it with ICU; IF NOT EXISTS = no-op).
CREATE_COLLATION_SQL = (
    f"CREATE COLLATION IF NOT EXISTS \"{COLLATION}\" (provider = icu, locale = 'fr-CA')"
)


def collated(field: str) -> Collate:
    """``field`` in French (Canada) collation order (for ``order_by``)."""
    return Collate(F(field), COLLATION)


class Unaccent(Func):
    function = "unaccent"
    output_field = CharField()


def unaccented_icontains(
    queryset: QuerySet[Any], fields: tuple[str, ...], text: str
) -> QuerySet[Any]:
    """Rows whose ``fields`` contain ``text`` ignoring case and accents (``elise`` → ``Élise``)."""
    folded = fold(text)
    names = {field: f"_unaccent_{field}" for field in fields}
    annotated = queryset.annotate(**{alias: Unaccent(F(field)) for field, alias in names.items()})
    condition = Q()
    for alias in names.values():
        condition |= Q(**{f"{alias}__icontains": folded})
    result: QuerySet[Any] = annotated.filter(condition)
    return result
