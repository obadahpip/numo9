"""CRA payroll tables as versioned data (N-12, ADR-0014).

``PayrollEdition`` (N-12-T02) — one publication of the statutory payroll figures ("T4127 January
2026"), uploaded by the Platform Owner from the edition template (``edition_template``) and the
same for every organisation (platform data: tenancy allow-list, platform audit log).

Status machine::

    draft ──validate──▶ validated ──activate──▶ active ──(later edition)──▶ superseded
      ▲                    │
      └──────reopen────────┘

- a **draft** holds the parsed figures and the validation report; it may be deleted (its figures
  go with it) and its figures may be replaced;
- **validated** — the semantic checks passed (N-12-T05); the figures are frozen; it can go back to
  draft (reopen) or be activated;
- **active** — in force from ``effective_from``; never edited again (a correction is a new
  edition, uploaded and activated in its place);
- **superseded** — a later edition took over on ``effective_until``; still the edition of the pay
  dates before that day (``effective_from ≤ pay date < effective_until``).

Every other transition raises ``PayrollError`` (code ``payroll.edition.transition``). Active and
superseded editions keep their figures and dates for good: only the activation bookkeeping
(``status``, ``effective_until``, ``superseded_at``) changes, and they can't be deleted.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.catalogue.models import PlatformAudited


class PayrollError(ValidationError):
    """A refused payroll-table change: ``{field: [error]}`` with stable ``payroll.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str) -> PayrollError:
        return cls({field: ValidationError(message, code=code)})


class EditionStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    VALIDATED = "validated", _("Validated")
    ACTIVE = "active", _("Active")
    SUPERSEDED = "superseded", _("Superseded")


class SourceFormat(models.TextChoices):
    XLSX = "xlsx", "XLSX"
    CSV = "csv", "CSV"
    JSON = "json", "JSON"


#: status → the statuses it may move to.
TRANSITIONS: dict[str, frozenset[str]] = {
    EditionStatus.DRAFT: frozenset({EditionStatus.VALIDATED}),
    EditionStatus.VALIDATED: frozenset({EditionStatus.ACTIVE, EditionStatus.DRAFT}),
    EditionStatus.ACTIVE: frozenset({EditionStatus.SUPERSEDED}),
    EditionStatus.SUPERSEDED: frozenset(),
}
#: Statuses whose edition is (or was) in force: its figures and dates never change.
IN_FORCE_STATUSES: frozenset[str] = frozenset({EditionStatus.ACTIVE, EditionStatus.SUPERSEDED})
#: The fields an active / superseded edition may still change (activation bookkeeping).
IN_FORCE_MUTABLE: frozenset[str] = frozenset(
    {"status", "effective_until", "superseded_at", "updated_at"}
)


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


class PayrollEditionQuerySet(models.QuerySet["PayrollEdition"]):
    def delete(self) -> tuple[int, dict[str, int]]:
        if self.exclude(status=EditionStatus.DRAFT).exists():
            raise PayrollError.on("status", _NOT_DRAFT_DELETE, "payroll.edition.not_draft")
        return super().delete()

    def in_force(self) -> PayrollEditionQuerySet:
        """Active and superseded editions: the ones a pay date can resolve to."""
        return self.filter(status__in=IN_FORCE_STATUSES)


_NOT_DRAFT_DELETE = _(
    "Only a draft edition can be deleted. A validated edition can be reopened as a draft first; "
    "an active or superseded edition is kept for good."
)


class PayrollEdition(PlatformAudited, models.Model):
    """One edition of the statutory payroll figures (module docstring)."""

    audit_exclude: ClassVar[frozenset[str]] = frozenset({"source_payload", "validation_report"})

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    tax_year = models.PositiveSmallIntegerField(_("tax year"))
    name = models.CharField(_("edition"), max_length=120, help_text=_("e.g. 'T4127 January 2026'."))
    effective_from = models.DateField(_("effective from"))
    effective_until = models.DateField(
        _("in force until (exclusive)"),
        null=True,
        blank=True,
        help_text=_("The first day a later edition applies; empty while it is the latest."),
    )
    status = models.CharField(
        _("status"), max_length=12, choices=EditionStatus.choices, default=EditionStatus.DRAFT
    )
    source_name = models.CharField(_("file name"), max_length=255, blank=True)
    source_format = models.CharField(_("file format"), max_length=4, choices=SourceFormat.choices)
    checksum = models.CharField(
        _("SHA-256 of the file"), max_length=64, unique=True, help_text=_("Prevents re-uploads.")
    )
    source_payload = models.JSONField(_("parsed figures"), default=dict, blank=True)
    metadata = models.JSONField(_("metadata"), default=dict, blank=True)
    validation_report = models.JSONField(_("validation report"), default=list, blank=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("uploaded by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    validated_at = models.DateTimeField(_("validated at"), null=True, blank=True)
    activated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("activated by"),
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    activated_at = models.DateTimeField(_("activated at"), null=True, blank=True)
    superseded_at = models.DateTimeField(_("superseded at"), null=True, blank=True)
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    objects: ClassVar[Any] = PayrollEditionQuerySet.as_manager()

    class Meta:
        ordering = ("effective_from", "created_at")
        verbose_name = _("payroll edition")
        verbose_name_plural = _("payroll editions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=EditionStatus.values),
                name="payroll_edition_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(source_format__in=SourceFormat.values),
                name="payroll_edition_format_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(tax_year__gte=2000, tax_year__lte=2999),
                name="payroll_edition_tax_year_range",
            ),
            models.CheckConstraint(
                condition=models.Q(effective_until__isnull=True)
                | models.Q(effective_until__gte=models.F("effective_from")),
                name="payroll_edition_dates_ordered",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.clean()
        if not self._state.adding:
            self._check_stored_change()
        elif self.status != EditionStatus.DRAFT:
            raise PayrollError.on(
                "status", _("A new edition starts as a draft."), "payroll.edition.transition"
            )
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        if not self.is_draft:
            raise PayrollError.on("status", _NOT_DRAFT_DELETE, "payroll.edition.not_draft")
        return super().delete(*args, **kwargs)

    # ---- status machine ----------------------------------------------------------------------

    @property
    def is_draft(self) -> bool:
        return self.status == EditionStatus.DRAFT

    @property
    def figures_frozen(self) -> bool:
        """Validated, active and superseded editions keep their figures as they are."""
        return self.status != EditionStatus.DRAFT

    def transition(self, target: str) -> None:
        """Move to ``target`` (not saved); illegal moves raise ``payroll.edition.transition``."""
        if not can_transition(self.status, target):
            raise PayrollError.on(
                "status",
                _("An edition can't go from %(current)s to %(target)s.")
                % {
                    "current": EditionStatus(self.status).label,
                    "target": EditionStatus(target).label
                    if target in EditionStatus.values
                    else target,
                },
                "payroll.edition.transition",
            )
        self.status = target

    def in_force_on(self, day: dt.date) -> bool:
        return (
            self.status in IN_FORCE_STATUSES
            and self.effective_from <= day
            and (self.effective_until is None or day < self.effective_until)
        )

    # ---- guards ------------------------------------------------------------------------------

    def clean(self) -> None:
        super().clean()
        if self.effective_from and self.tax_year and self.effective_from.year != self.tax_year:
            raise PayrollError.on(
                "effective_from",
                _("The effective date must be in the edition's tax year (%(year)s).")
                % {"year": self.tax_year},
                "payroll.edition.effective_year",
            )
        if self.effective_until is not None and self.effective_until < self.effective_from:
            raise PayrollError.on(
                "effective_until",
                _("An edition can't end before it starts."),
                "payroll.edition.dates",
            )

    def _check_stored_change(self) -> None:
        stored = type(self)._base_manager.filter(pk=self.pk).first()
        if stored is None:
            return
        if stored.status != self.status and not can_transition(stored.status, self.status):
            target = self.status
            self.status = stored.status
            self.transition(target)  # raises with the message
        if stored.status in IN_FORCE_STATUSES:
            changed = {
                f.attname
                for f in self._meta.concrete_fields
                if getattr(stored, f.attname) != getattr(self, f.attname)
            }
            frozen = changed - IN_FORCE_MUTABLE - {"id"}
            if frozen:
                raise PayrollError.on(
                    sorted(frozen)[0],
                    _(
                        "An active or superseded edition is never edited. Upload a corrected "
                        "edition and activate it instead."
                    ),
                    "payroll.edition.frozen",
                )
