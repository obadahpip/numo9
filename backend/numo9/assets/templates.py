"""Client depreciation templates — draft, publish and resolution (I-04-T06).

**Draft** (``create_draft``): a validated file (``TemplateReport`` with no errors, I-04-T04) is
stored as a new Draft ``TemplateVersion`` of the owner's template — the organisation's or the
acting practice's — with its rows, worked example, column mapping and self-test result.

**Publish** (``publish``): only a draft; the worked example is re-computed from the **stored** rows
(``template_selftest.require_reproduced``) — a mismatch or a missing example raises
``SelfTestFailed`` with the diff and nothing changes. Inside one transaction (the template row
locked) a version already published for the same template and tax year becomes *Superseded*
(overlapping versions: the newest wins, the old one stays readable), then the draft becomes
*Published* — immutable from then on (I-04-T02). Publishing never touches existing assets; the
explicit bulk action is ``template_apply`` (I-04-T07). Both are audited
(``assets.template_version.created`` / ``.published`` / ``.superseded``, with the practice for
a practice template).

**Resolution** (``resolve``): the template row a new asset of ``asset_type`` starts from on
``day`` — **organisation version → practice version → seed** (None: the asset type's own
defaults, I-01-T05). The tax year is the year the organisation's fiscal year containing ``day``
ends (A-05 year end). At each level the published version with the greatest tax year not after
it applies, and it applies to a category only if it has a row for it (a category the organisation
template doesn't list falls through to the practice's). Practices: those actively assigned to the
organisation, oldest assignment first. A row matches the asset type by its ``template_key``
(``furniture``) or its name (case ignored). ``creation.apply_type_defaults`` calls it, so every
way of creating an asset (form, import, bill, document) gets the template.

Who (checked by the API, I-04-T08): ``assets.templates`` in the organisation; a practice template
also needs ``practice.settings.manage`` in the acting practice.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .template_models import (
    DepreciationTemplate,
    TemplateRow,
    TemplateScope,
    TemplateStatus,
    TemplateVersion,
)
from .template_parser import ParsedTemplate
from .template_selftest import require_reproduced, self_test
from .template_validation import TemplateReport, WorkedExample


class TemplateRefused(ValidationError):
    """A refused template action: ``code`` is stable (``assets.templates.…``)."""


@dataclass(frozen=True)
class Resolved:
    """The template row a new asset starts from, and where it came from."""

    level: str  # "organisation" / "practice"
    version: TemplateVersion
    row: TemplateRow


def tax_year_of(organisation: Any, day: dt.date) -> int:
    """The tax year of ``day``: the calendar year the organisation's fiscal year ends in."""
    from numo9.ledger.period_close import fiscal_year_of

    with org_context(organisation):
        return fiscal_year_of(organisation, day)[1].year


def serving_practices(organisation: Any) -> list[Any]:
    """Practices actively assigned to the organisation, oldest assignment first."""
    from numo9.tenancy.models import PracticeAssignment

    return [
        a.practice
        for a in PracticeAssignment.objects.filter(organisation=organisation, active=True)
        .select_related("practice")
        .order_by("created_at", "pk")
    ]


def template_of(
    *, organisation: Any = None, practice: Any = None, user: Any = None
) -> DepreciationTemplate:
    """The owner's template, created on first use."""
    if (organisation is None) == (practice is None):
        raise ValueError("A template belongs to an organisation or a practice.")
    creator = user if getattr(user, "is_authenticated", False) else None
    if organisation is not None:
        found, _created = DepreciationTemplate.objects.get_or_create(
            organisation=organisation,
            defaults={"scope": TemplateScope.ORGANISATION, "created_by": creator},
        )
    else:
        found, _created = DepreciationTemplate.objects.get_or_create(
            practice=practice, defaults={"scope": TemplateScope.PRACTICE, "created_by": creator}
        )
    return found


def _audit(action: str, version: TemplateVersion, user: Any, **meta: Any) -> None:
    from numo9.audit.service import record

    template = version.template
    record(
        f"assets.template_version.{action}",
        obj=version,
        organisation=template.organisation,
        practice=template.practice,
        object_label=f"{template.get_scope_display()} · {version.label}",
        meta={"tax_year": version.tax_year, "version": version.number, **meta},
        actor=user,
    )


def create_draft(
    parsed: ParsedTemplate,
    report: TemplateReport,
    *,
    tax_year: int,
    organisation: Any = None,
    practice: Any = None,
    user: Any = None,
) -> TemplateVersion:
    """Store a validated file as a new draft version (module docstring)."""
    if not report.ok:
        raise TemplateRefused(
            _("Correct the errors in the file before saving the template."),
            code="assets.templates.invalid_file",
        )
    result = self_test(report.rows, report.example)
    with transaction.atomic():
        template = template_of(organisation=organisation, practice=practice, user=user)
        DepreciationTemplate.objects.select_for_update().filter(pk=template.pk).first()
        number = (
            template.versions.order_by("-number").values_list("number", flat=True).first() or 0
        ) + 1
        version = TemplateVersion.objects.create(
            template=template,
            number=number,
            tax_year=tax_year,
            source_filename=parsed.filename[:255],
            mapping={"classes": parsed.columns, "example": parsed.example_columns},
            example=report.example.as_json() if report.example else None,
            self_test=result.as_json(),
            created_by=user if getattr(user, "is_authenticated", False) else None,
        )
        TemplateRow.objects.bulk_create(
            TemplateRow(
                version=version,
                row_number=row.number,
                category=row.category,
                label=row.label,
                book_method=row.book_method,
                rate=row.rate,
                life_months=row.life_months,
                convention=row.convention,
                residual_pct=row.residual_pct,
                cca_class_no=row.cca_class_no,
                half_year_rule=row.half_year_rule,
            )
            for row in report.rows
        )
        _audit("created", version, user, rows=len(report.rows), file=version.source_filename)
    return version


def stored_example(version: TemplateVersion) -> WorkedExample | None:
    return WorkedExample.from_json(version.example) if version.example else None


def publish(version: TemplateVersion, *, user: Any = None) -> TemplateVersion:
    """Publish a draft after its self-test passes; supersede the year's previous version."""
    with transaction.atomic():
        DepreciationTemplate.objects.select_for_update().filter(pk=version.template_id).first()
        version = TemplateVersion.objects.select_related("template").get(pk=version.pk)
        if not version.is_draft:
            raise TemplateRefused(
                _("Version %(version)s is already published: import a new version to change it.")
                % {"version": version.number},
                code="assets.templates.not_draft",
            )
        rows = list(version.rows.all())
        result = require_reproduced(rows, stored_example(version))  # SelfTestFailed otherwise
        now = timezone.now()
        previous = TemplateVersion.objects.filter(
            template=version.template,
            tax_year=version.tax_year,
            status=TemplateStatus.PUBLISHED,
        ).first()
        if previous is not None:
            previous.status = TemplateStatus.SUPERSEDED
            previous.superseded_at = now
            previous.save()
            _audit("superseded", previous, user, by_version=version.number)
        version.status = TemplateStatus.PUBLISHED
        version.self_test = result.as_json()
        version.published_at = now
        version.published_by = user if getattr(user, "is_authenticated", False) else None
        version.save()
        _audit(
            "published",
            version,
            user,
            superseded=previous.number if previous is not None else None,
        )
    return version


# ---- resolution ----------------------------------------------------------------------------------


def _published(template_filter: dict[str, Any], tax_year: int) -> list[TemplateVersion]:
    """Published versions of a template, the applicable one first (greatest year ≤ tax year)."""
    return list(
        TemplateVersion.objects.filter(
            status=TemplateStatus.PUBLISHED, tax_year__lte=tax_year, **template_filter
        ).order_by("-tax_year")[:1]
    )


def category_names(asset_type: Any) -> set[str]:
    """What a template row's category may say to mean ``asset_type``."""
    names = {asset_type.name.casefold()}
    if asset_type.template_key:
        names.add(asset_type.template_key.casefold())
    return names


def _row_of(version: TemplateVersion, names: set[str]) -> TemplateRow | None:
    return next((r for r in version.rows.all() if r.category.casefold() in names), None)


def applicable_versions(organisation: Any, tax_year: int) -> list[tuple[str, TemplateVersion]]:
    """The version applicable at each level for the tax year, in resolution order."""
    found: list[tuple[str, TemplateVersion]] = [
        ("organisation", version)
        for version in _published({"template__organisation": organisation}, tax_year)
    ]
    for practice in serving_practices(organisation):
        found.extend(
            ("practice", version)
            for version in _published({"template__practice": practice}, tax_year)
        )
    return found


def resolve(organisation: Any, asset_type: Any, day: dt.date) -> Resolved | None:
    """The template row a new asset of ``asset_type`` starts from (module docstring)."""
    if organisation is None or asset_type is None:
        return None
    names = category_names(asset_type)
    for level, version in applicable_versions(organisation, tax_year_of(organisation, day)):
        row = _row_of(version, names)
        if row is not None:
            return Resolved(level, version, row)
    return None


def active_version_ids(organisation: Any, tax_years: list[int]) -> dict[int, dict[str, Any]]:
    """For each tax year: the version that applies at each level (``{"organisation": id,
    "practice": id}``, ids of ``TemplateVersion``) — the versions screen's active badges."""
    result: dict[int, dict[str, Any]] = {}
    for year in tax_years:
        levels: dict[str, Any] = {}
        for level, version in applicable_versions(organisation, year):
            levels.setdefault(level, version.pk)
        result[year] = levels
    return result


__all__ = [
    "Resolved",
    "TemplateRefused",
    "active_version_ids",
    "applicable_versions",
    "create_draft",
    "publish",
    "resolve",
    "serving_practices",
    "tax_year_of",
    "template_of",
]
