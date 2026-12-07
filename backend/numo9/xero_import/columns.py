"""Column mapping and saved mapping profiles (T-01-T12).

Every Xero export type is a B-03 import entity ``xero.<type>`` (``register_entities``, run in
``AppConfig.ready``): its fields are the signature's fields (T-01-T10), so B-03's fuzzy
suggestion, validation and header fingerprint work unchanged on Xero files.

``suggest_columns(file, practice=…)`` proposes one field per header of a file, best source
first:

1. **profile** — a practice's ``ImportMappingProfile`` saved from a file with the same headers
   (order, case and accents aside): every organisation the practice serves reuses it;
2. **saved** — the organisation's own B-03 ``ImportMapping`` (organisations without a practice);
3. **exact** — the header is one of the field's names (the export-type detector's match);
4. **similar** — B-03's fuzzy match among the fields still free;
5. **none** — "don't import".

``confirm_columns(file, columns, export_type=…, save_as=…)`` checks the mapping (every field
known, none twice, the type's required fields mapped — B-03 ``check_mapping``), stores it on the
file (``ImportFile.columns``) with the export type, and with ``save_as`` saves it as the
practice's profile — or the organisation's saved mapping when it has no practice — so the next
file with these headers maps itself ("re-ordered / renamed headers map after one confirmation").
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db.models import F
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.imports.fields import ImportEntity, ImportField, register_entity
from numo9.imports.mapping import check_mapping, find_saved, header_key, record_use, save_mapping
from numo9.imports.mapping import suggest as b03_suggest
from numo9.tenancy.context import acting_practice
from numo9.tenancy.models import PracticeAssignment, PracticeMember

from .models import ExportType, ImportFile, ImportMappingProfile
from .signatures import BY_TYPE, SIGNATURES, exact_map


def entity_key(export_type: str) -> str:
    return f"xero.{export_type}"


def register_entities() -> None:
    labels = dict(ExportType.choices)
    for signature in SIGNATURES:
        register_entity(
            ImportEntity(
                entity_key(signature.export_type),
                labels[signature.export_type],
                tuple(
                    ImportField(f.key, f.label, names_en=f.names, required=f.required)
                    for f in signature.fields
                ),
            )
        )


def practice_for(organisation: Any, user: Any = None) -> Any:
    """The practice whose profiles apply: the one the person acts through, else a practice
    serving the organisation that the person is a member of."""
    practice = acting_practice()
    if practice is not None:
        return practice
    if user is None or not getattr(user, "pk", None):
        return None
    assigned = PracticeAssignment.objects.filter(organisation=organisation).values("practice")
    member = (
        PracticeMember.objects.filter(user=user, practice__in=assigned)
        .select_related("practice")
        .order_by("practice_id")
        .first()
    )
    return member.practice if member else None


@dataclass(frozen=True)
class ColumnSuggestion:
    header: str
    field: str
    confidence: str  # profile | saved | exact | similar | none
    samples: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return {
            "header": self.header,
            "field": self.field,
            "confidence": self.confidence,
            "samples": list(self.samples),
        }


def find_profile(
    practice: Any, export_type: str, headers: Sequence[str]
) -> ImportMappingProfile | None:
    if practice is None:
        return None
    found: ImportMappingProfile | None = (
        ImportMappingProfile.objects.for_practice(practice)
        .filter(export_type=export_type, header_key=header_key(headers), deleted_at__isnull=True)
        .order_by(F("last_used_at").desc(nulls_last=True), "-updated_at")
        .first()
    )
    return found


def find_any_profile(practice: Any, headers: Sequence[str]) -> ImportMappingProfile | None:
    """A profile of any type with these headers (an unknown file whose type a profile names)."""
    if practice is None:
        return None
    found: ImportMappingProfile | None = (
        ImportMappingProfile.objects.for_practice(practice)
        .filter(header_key=header_key(headers), deleted_at__isnull=True)
        .order_by(F("last_used_at").desc(nulls_last=True))
        .first()
    )
    return found


def _samples(rows: Sequence[Mapping[str, str]], header: str) -> tuple[str, ...]:
    values = [row.get(header, "") for row in rows if row.get(header, "")]
    return tuple(values[:3])


def suggest_columns(
    export_type: str,
    headers: Sequence[str],
    rows: Sequence[Mapping[str, str]] = (),
    *,
    practice: Any = None,
) -> tuple[str, list[ColumnSuggestion], str]:
    """(export type, one suggestion per header, the profile or saved mapping's name)."""
    profile = (
        find_profile(practice, export_type, headers)
        if export_type in BY_TYPE
        else find_any_profile(practice, headers)
    )
    if profile is not None:
        known = dict(profile.columns)
        return (
            profile.export_type,
            [ColumnSuggestion(h, known.get(h, ""), "profile", _samples(rows, h)) for h in headers],
            profile.name,
        )
    if export_type not in BY_TYPE:
        return (
            export_type,
            [ColumnSuggestion(h, "", "none", _samples(rows, h)) for h in headers],
            "",
        )
    saved = find_saved(entity_key(export_type), headers)
    if saved is not None:
        known = {h: saved.columns.get(h, "") for h in headers}
        return (
            export_type,
            [ColumnSuggestion(h, known[h], "saved", _samples(rows, h)) for h in headers],
            saved.name,
        )
    exact = exact_map(BY_TYPE[export_type], headers)
    rest = [h for h in headers if h not in exact]
    fuzzy = {
        s.header: s.field
        for s in b03_suggest(entity_key(export_type), rest)
        if s.field and s.field not in exact.values()
    }
    result = []
    for header in headers:
        if header in exact:
            result.append(ColumnSuggestion(header, exact[header], "exact", _samples(rows, header)))
        elif fuzzy.get(header):
            result.append(
                ColumnSuggestion(header, fuzzy[header], "similar", _samples(rows, header))
            )
        else:
            result.append(ColumnSuggestion(header, "", "none", _samples(rows, header)))
    return export_type, result, ""


def confirm_columns(
    file: ImportFile,
    columns: Mapping[str, str],
    *,
    export_type: str | None = None,
    save_as: str = "",
    practice: Any = None,
    user: Any = None,
) -> ImportFile:
    kind = export_type or file.export_type
    if kind not in BY_TYPE:
        raise ValidationError(
            {
                "export_type": ValidationError(
                    _("Choose what this file is before mapping its columns."),
                    code="xero_import.columns.type_required",
                )
            }
        )
    check_mapping(entity_key(kind), dict(columns))
    file.export_type = kind
    file.columns = dict(columns)
    file.save(update_fields=["export_type", "columns", "updated_at"])
    name = " ".join((save_as or "").split())
    if name:
        save_profile(kind, name, dict(columns), practice=practice, user=user)
    else:
        profile = find_profile(practice, kind, list(columns))
        if profile is not None:
            ImportMappingProfile.objects.for_practice(practice).filter(pk=profile.pk).update(
                use_count=F("use_count") + 1, last_used_at=timezone.now()
            )
    return file


def save_profile(
    export_type: str,
    name: str,
    columns: dict[str, str],
    *,
    practice: Any = None,
    user: Any = None,
) -> Any:
    if practice is None:  # an organisation on its own: B-03's saved mapping
        saved = find_saved(entity_key(export_type), list(columns))
        mapping = save_mapping(entity_key(export_type), name, columns, user=user, mapping=saved)
        record_use(mapping)
        return mapping
    profile = (
        ImportMappingProfile.objects.for_practice(practice)
        .filter(export_type=export_type, name__iexact=name, deleted_at__isnull=True)
        .first()
    ) or ImportMappingProfile(
        practice=practice,
        export_type=export_type,
        name=name,
        created_by=user if getattr(user, "pk", None) else None,
    )
    profile.columns = columns
    profile.header_key = header_key(list(columns))
    profile.use_count += 1
    profile.last_used_at = timezone.now()
    profile.save()
    return profile
