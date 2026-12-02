""" "Apply to existing assets" — the explicit bulk action of a published template (I-04-T07).

Publishing a template never changes existing assets (I-04-T06). This action does, in two steps:

1. ``apply_preview(version, organisation)`` — **nothing changes**: the organisation's live assets
   (draft and registered; disposed ones are closed) whose asset type matches a row of the version
   (``templates.category_names``) and whose accounting-book settings differ from the row, each
   with its ``before`` and ``after``: book method, rate, useful life, convention. The CCA class is
   not changed on existing assets (the tax side moves between pools only through a class transfer,
   I-03); residual values are amounts already set on each asset, left as they are.
2. ``start_apply(version, organisation, asset_ids, user)`` — the person confirms the previewed
   assets: an A-08 organisation job ``numo9.assets.template_apply`` (``start_job`` with the key
   ``<version>:<hash of the asset ids>``: the same confirmation starts once). The job
   (``apply_to_assets``) re-reads each asset, changes only the ones still differing (an asset
   edited meanwhile to the template's values is ``unchanged``; one added after the preview isn't
   in the selection), saves it through the model — so **each asset gets its own audit event**
   ``assets.fixedasset.updated`` with the field diff — all inside one audit batch "Depreciation
   template applied: <version>" (meta: version, tax year, level), reporting progress to the job
   tray. An asset the model refuses (a rule broken by the new settings) is ``failed`` with the
   reason and the others still apply (a savepoint per asset). Changes are prospective: posted
   depreciation runs stay as they are (I-02-T02 off-path rule).

Only a **published** version that applies to the organisation (its own, or a practice's that
serves it) can be applied (``assets.templates.not_published`` / ``not_applicable``).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import AssetStatus, AssetType, DepreciationMethod, FixedAsset
from .template_models import TemplateRow, TemplateStatus, TemplateVersion
from .templates import TemplateRefused, category_names, serving_practices

APPLY_JOB = "numo9.assets.template_apply"
FIELDS = ("book_method", "book_rate", "useful_life_months", "convention")


@dataclass(frozen=True)
class ApplyLine:
    asset_id: int
    asset_public_id: str
    number: str
    name: str
    asset_type: str
    category: str
    before: dict[str, Any]
    after: dict[str, Any]

    def as_json(self) -> dict[str, Any]:
        return {
            "asset_id": self.asset_public_id,
            "number": self.number,
            "name": self.name,
            "asset_type": self.asset_type,
            "category": self.category,
            "before": self.before,
            "after": self.after,
            "changed": [f for f in FIELDS if self.before[f] != self.after[f]],
        }


def _plain(value: Any) -> Any:
    return f"{value:.2f}" if isinstance(value, Decimal) else value


def book_values(asset: FixedAsset) -> dict[str, Any]:
    return {
        "book_method": asset.book_method,
        "book_rate": _plain(asset.book_rate),
        "useful_life_months": asset.useful_life_months,
        "convention": asset.convention,
    }


def row_values(row: TemplateRow) -> dict[str, Any]:
    declining = row.book_method == DepreciationMethod.DECLINING_BALANCE
    return {
        "book_method": row.book_method,
        "book_rate": _plain(Decimal(row.rate)) if declining and row.rate is not None else None,
        "useful_life_months": None if declining else row.life_months,
        "convention": row.convention,
    }


def check_applicable(version: TemplateVersion, organisation: Any) -> None:
    if version.status != TemplateStatus.PUBLISHED:
        raise TemplateRefused(
            _("Only a published template can be applied to existing assets."),
            code="assets.templates.not_published",
        )
    template = version.template
    if template.organisation_id is not None:
        applies = template.organisation_id == organisation.pk
    else:
        applies = any(p.pk == template.practice_id for p in serving_practices(organisation))
    if not applies:
        raise TemplateRefused(
            _("This template doesn't apply to the organisation."),
            code="assets.templates.not_applicable",
        )


def apply_preview(version: TemplateVersion, organisation: Any) -> list[ApplyLine]:
    """The assets the template would change, with before and after (nothing is changed)."""
    check_applicable(version, organisation)
    rows = list(version.rows.all())
    lines: list[ApplyLine] = []
    with org_context(organisation):
        types = list(AssetType.objects.filter(deleted_at__isnull=True))
        row_of_type: dict[int, TemplateRow] = {}
        for kind in types:
            names = category_names(kind)
            found = next((r for r in rows if r.category.casefold() in names), None)
            if found is not None:
                row_of_type[kind.pk] = found
        assets = (
            FixedAsset.objects.filter(
                deleted_at__isnull=True,
                asset_type_id__in=row_of_type,
                status__in=(AssetStatus.DRAFT, AssetStatus.REGISTERED),
            )
            .select_related("asset_type")
            .order_by("number")
        )
        for asset in assets:
            row = row_of_type[asset.asset_type_id]
            before, after = book_values(asset), row_values(row)
            if before != after:
                lines.append(
                    ApplyLine(
                        asset_id=asset.pk,
                        asset_public_id=str(asset.public_id),
                        number=asset.number,
                        name=asset.name,
                        asset_type=asset.asset_type.name,
                        category=row.category,
                        before=before,
                        after=after,
                    )
                )
    return lines


def selection_key(version: TemplateVersion, asset_ids: list[str]) -> str:
    digest = hashlib.sha256(",".join(sorted(asset_ids)).encode()).hexdigest()[:24]
    return f"{version.public_id}:{digest}"


def start_apply(
    version: TemplateVersion, organisation: Any, asset_ids: list[str], *, user: Any = None
) -> Any:
    """Confirm the previewed assets: start the background job (module docstring)."""
    from numo9.jobs.runtime import start_job

    from .tasks import template_apply_job

    check_applicable(version, organisation)
    previewed = {line.asset_public_id for line in apply_preview(version, organisation)}
    chosen = sorted({str(a) for a in asset_ids} & previewed)
    if not chosen:
        raise TemplateRefused(
            _("No asset to change: every chosen asset already follows the template."),
            code="assets.templates.nothing_to_apply",
        )
    return start_job(
        template_apply_job,
        organisation=organisation,
        key=selection_key(version, chosen),
        created_by=user if getattr(user, "is_authenticated", False) else None,
        version_id=str(version.public_id),
        asset_ids=chosen,
    )


def apply_to_assets(
    organisation: Any, version: TemplateVersion, asset_ids: list[str], *, user: Any = None
) -> dict[str, Any]:
    """The job's work: change each chosen asset still differing, one audit event each."""
    from numo9.audit.batch import audit_batch
    from numo9.jobs.runtime import current_job, report_progress

    check_applicable(version, organisation)
    lines = {line.asset_public_id: line for line in apply_preview(version, organisation)}
    counts = {"changed": 0, "unchanged": 0, "failed": 0}
    failures: list[dict[str, str]] = []
    total = len(asset_ids)
    template = version.template
    with (
        org_context(organisation),
        audit_batch(
            f"Depreciation template applied: {version.label}",
            organisation=organisation,
            meta={
                "template_version": str(version.public_id),
                "tax_year": version.tax_year,
                "level": template.scope,
            },
        ),
    ):
        for done, public_id in enumerate(asset_ids, start=1):
            line = lines.get(public_id)
            if line is None:
                counts["unchanged"] += 1
            else:
                asset = FixedAsset.objects.get(pk=line.asset_id)
                for name in FIELDS:
                    value = line.after[name]
                    setattr(asset, name, Decimal(value) if name == "book_rate" and value else value)
                try:
                    with transaction.atomic():
                        asset.save()
                    counts["changed"] += 1
                except ValidationError as error:
                    counts["failed"] += 1
                    failures.append({"asset": line.number, "reason": "; ".join(error.messages)})
            if current_job() is not None:
                report_progress(done, total)
    return {**counts, "failures": failures, "version": str(version.public_id)}


__all__ = [
    "APPLY_JOB",
    "ApplyLine",
    "apply_preview",
    "apply_to_assets",
    "start_apply",
]
