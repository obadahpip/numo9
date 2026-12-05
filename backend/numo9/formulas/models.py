"""Formula Registry models (H-11-T02, ADR-0014).

``Formula`` — one **version** of a formula identified by its ``key`` (dotted, e.g.
``inventory.eoq``) for one **owner**:

- ``scope`` = platform (no owner: Numo9's defaults), practice (``practice`` set) or organisation
  (``organisation`` set) — exactly the owner the scope names, by a database check;
- ``version`` — 1, 2, 3… per key and owner (unique);
- ``expression`` — the safe expression (``numo9.formulas.evaluator``), e.g. ``sqrt(2*D*S/H)``;
- ``inputs`` — the inputs schema: a JSON list of ``{"name", "label", "unit", "min", "max",
  "sample"}`` (``name`` is the variable used in the expression; ``sample`` feeds the dry run);
- ``output_unit`` — the result's unit label (``units``, ``CAD``, ``%``…);
- ``status`` — Draft (editable, never used for figures) → Approved (used from ``effective_from``;
  **immutable**) → Retired (kept for history and explanations);
- ``effective_from`` — the first calculation date the version applies to;
- ``source_note`` — where the formula comes from ("Numo9 default — replace with client formula",
  "Client EOQ memo, 12 Nov 2026"); ``is_default`` marks Numo9's seeded defaults;
- author (``created_by``) and approver (``approved_by``, ``approved_at``) — never the same person
  (``numo9.formulas.services.approve``), ``retired_at``.

**At most one approved version per key, owner and effective date** (partial unique index, owners
compared with NULLs equal). An approved or retired version can't be edited (``save`` raises
``FormulaImmutable``) except for the two status transitions the service makes (approved →
retired, and the approval itself); only a draft can be deleted.

A **platform model** (allow-listed in ``tenancy.checks``): platform and practice versions belong to
no organisation, so the rows can't be ``OrgOwnedModel``s; they hold equations, never business
records. They are read and written through ``numo9.formulas.services``, which limits an
organisation to its own versions, those of the practices serving it and the platform's.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Collection
from typing import Any, ClassVar, Self

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

#: A formula key: two to five dotted lower-case parts (``inventory.eoq``, ``kpi.inventory.dio``).
KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*){1,4}$")
#: The label of Numo9's seeded defaults (H-11-T05).
DEFAULT_SOURCE_NOTE = "Numo9 default — replace with client formula"


class FormulaImmutable(ValidationError):
    """An approved or retired formula version can't be changed: create a new version."""

    def __init__(self) -> None:
        super().__init__(
            _("An approved formula can't be changed: create a new version instead."),
            code="formulas.immutable",
        )


class FormulaScope(models.TextChoices):
    PLATFORM = "platform", _("Numo9 (all organisations)")
    PRACTICE = "practice", _("Practice")
    ORGANISATION = "organisation", _("Organisation")


class FormulaStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    APPROVED = "approved", _("Approved")
    RETIRED = "retired", _("Retired")


#: Fields frozen once a version is approved (everything a figure depends on).
FROZEN_FIELDS: tuple[str, ...] = (
    "key",
    "scope",
    "organisation_id",
    "practice_id",
    "version",
    "name",
    "description",
    "expression",
    "inputs",
    "output_unit",
    "effective_from",
    "source_note",
    "is_default",
    "created_by_id",
    "approved_by_id",
    "approved_at",
)


class Formula(models.Model):
    """One version of a formula for one owner (module docstring)."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    key = models.CharField(
        _("key"),
        max_length=100,
        validators=[
            RegexValidator(
                KEY_PATTERN,
                _("Use dotted lower-case words, e.g. inventory.eoq."),
                code="formulas.key",
            )
        ],
    )
    scope = models.CharField(_("level"), max_length=12, choices=FormulaScope.choices)
    organisation = models.ForeignKey(
        "tenancy.Organisation",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("organisation"),
    )
    practice = models.ForeignKey(
        "tenancy.Practice",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("practice"),
    )
    version = models.PositiveIntegerField(_("version"))
    name = models.CharField(_("name"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    expression = models.TextField(_("expression"))
    inputs = models.JSONField(_("inputs"), default=list, blank=True)
    output_unit = models.CharField(_("output unit"), max_length=40, blank=True)
    status = models.CharField(
        _("status"), max_length=10, choices=FormulaStatus.choices, default=FormulaStatus.DRAFT
    )
    effective_from = models.DateField(_("effective from"))
    source_note = models.TextField(_("source"), blank=True)
    is_default = models.BooleanField(_("Numo9 default"), default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("author"),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("approved by"),
    )
    approved_at = models.DateTimeField(_("approved at"), null=True, blank=True)
    retired_at = models.DateTimeField(_("retired at"), null=True, blank=True)

    class Meta:
        ordering = ("key", "scope", "-version")
        verbose_name = _("formula")
        verbose_name_plural = _("formulas")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(
                    models.Q(
                        scope=FormulaScope.PLATFORM,
                        organisation__isnull=True,
                        practice__isnull=True,
                    )
                    | models.Q(
                        scope=FormulaScope.PRACTICE,
                        practice__isnull=False,
                        organisation__isnull=True,
                    )
                    | models.Q(
                        scope=FormulaScope.ORGANISATION,
                        organisation__isnull=False,
                        practice__isnull=True,
                    )
                ),
                name="formulas_formula_one_owner",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=FormulaStatus.values),
                name="formulas_formula_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="formulas_formula_version_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(status=FormulaStatus.DRAFT)
                | models.Q(approved_at__isnull=False),
                name="formulas_formula_approved_dated",
            ),
            models.CheckConstraint(
                condition=~models.Q(status=FormulaStatus.RETIRED)
                | models.Q(retired_at__isnull=False),
                name="formulas_formula_retired_dated",
            ),
            models.UniqueConstraint(
                fields=("key", "organisation", "practice", "version"),
                nulls_distinct=False,
                name="formulas_formula_version_unique",
            ),
            models.UniqueConstraint(
                fields=("key", "organisation", "practice", "effective_from"),
                condition=models.Q(status=FormulaStatus.APPROVED),
                nulls_distinct=False,
                name="formulas_formula_one_approved_per_date",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("key", "status"), name="formulas_key_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.key} v{self.version} ({self.scope})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self._check_mutable()
        super().save(*args, **kwargs)
        self._loaded = self._frozen_state()

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self.status != FormulaStatus.DRAFT:
            raise FormulaImmutable()
        return super().delete(*args, **kwargs)

    @property
    def label(self) -> str:
        return f"{self.key} v{self.version}"

    @property
    def owner(self) -> Any:
        return self.organisation if self.organisation_id else self.practice

    @property
    def variables(self) -> list[str]:
        """The declared input names, in schema order."""
        return [str(row.get("name")) for row in (self.inputs or []) if isinstance(row, dict)]

    # ---- immutability -----------------------------------------------------------------------

    @classmethod
    def from_db(
        cls, db: str | None, field_names: Collection[str], values: Collection[Any], **kwargs: Any
    ) -> Self:
        instance = super().from_db(db, field_names, values, **kwargs)
        instance._loaded = instance._frozen_state()
        return instance

    def refresh_from_db(self, *args: Any, **kwargs: Any) -> None:
        super().refresh_from_db(*args, **kwargs)
        self._loaded = self._frozen_state()

    def _frozen_state(self) -> dict[str, Any]:
        deferred = self.get_deferred_fields()
        state = {name: getattr(self, name) for name in FROZEN_FIELDS if name not in deferred}
        state["status"] = self.status if "status" not in deferred else None
        return state

    def _check_mutable(self) -> None:
        loaded: dict[str, Any] | None = getattr(self, "_loaded", None)
        if self.pk is None:
            return
        if loaded is None:  # built with a primary key: read the stored row
            stored = type(self)._base_manager.filter(pk=self.pk).first()
            if stored is None:
                return
            loaded = stored._frozen_state()
        was = loaded.get("status")
        if was == FormulaStatus.DRAFT:
            return
        # Approved / retired: only approved → retired, nothing else changes.
        allowed = (was, self.status) in (
            (FormulaStatus.APPROVED, FormulaStatus.RETIRED),
            (FormulaStatus.APPROVED, FormulaStatus.APPROVED),
            (FormulaStatus.RETIRED, FormulaStatus.RETIRED),
        )
        changed = any(
            name in loaded and loaded[name] != getattr(self, name) for name in FROZEN_FIELDS
        )
        if not allowed or changed:
            raise FormulaImmutable()
