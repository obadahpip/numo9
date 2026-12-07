"""CRA payroll tables as versioned data (N-12, ADR-0015).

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

The figures (N-12-T03) are child tables keyed by edition — ``FederalBracket``,
``ProvincialBracket``, ``ProvincialConstant``, ``StatutoryConstant`` (CPP/CPP2/EI/QPP/QPP2/QPIP),
``ClaimCode`` and ``MiscConstant``. They are written while the edition is a draft and frozen from
validation on (``payroll.edition.figures_frozen``, also for queryset update / delete); deleting a
draft edition deletes them (``CASCADE``), and nothing else can delete an edition.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateRangeField, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.utils.translation import gettext_lazy as _

from numo9.catalogue.models import PlatformAudited

from .jurisdictions import PROVINCES, Jurisdiction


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


class DateRange(models.Func):
    """``daterange(from, until, '[)')`` — the days an edition is in force; ``until`` exclusive,
    null = open; ``from = until`` is empty (an edition fully replaced before it applied)."""

    function = "DATERANGE"
    output_field = DateRangeField()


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
            # N-12-T08: exactly one edition in force per day. PostgreSQL only
            # (PostgresOnlyAddConstraint in migration 0003).
            ExclusionConstraint(
                name="payroll_edition_no_overlap",
                index_type="GIST",
                expressions=[
                    (
                        DateRange("effective_from", "effective_until", models.Value("[)")),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=models.Q(status__in=["active", "superseded"]),
                violation_error_code="payroll.edition.overlap",
                violation_error_message=_(
                    "Another payroll edition is already in force on some of these days."
                ),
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


# ---- the figures of an edition (N-12-T03) ------------------------------------------------------

AMOUNT_DIGITS, AMOUNT_PLACES = 14, 2
RATE_DIGITS, RATE_PLACES = 9, 6
VALUE_DIGITS, VALUE_PLACES = 16, 6

_FROZEN_FIGURES = _(
    "The figures of a validated, active or superseded edition can't change. Reopen a validated "
    "edition as a draft, or upload a corrected edition."
)


def amount_field(label: Any, *, null: bool = False) -> Any:
    return models.DecimalField(
        label,
        max_digits=AMOUNT_DIGITS,
        decimal_places=AMOUNT_PLACES,
        null=null,
        blank=null,
    )


def rate_field(label: Any) -> Any:
    return models.DecimalField(label, max_digits=RATE_DIGITS, decimal_places=RATE_PLACES)


def value_field(label: Any) -> Any:
    return models.DecimalField(label, max_digits=VALUE_DIGITS, decimal_places=VALUE_PLACES)


class EditionRowQuerySet(models.QuerySet[Any]):
    def delete(self) -> tuple[int, dict[str, int]]:
        if self.exclude(edition__status=EditionStatus.DRAFT).exists():
            raise PayrollError.on("edition", _FROZEN_FIGURES, "payroll.edition.figures_frozen")
        return super().delete()

    def update(self, **kwargs: Any) -> int:
        if self.exclude(edition__status=EditionStatus.DRAFT).exists():
            raise PayrollError.on("edition", _FROZEN_FIGURES, "payroll.edition.figures_frozen")
        return super().update(**kwargs)


class EditionRow(models.Model):
    """A figure of an edition: written while the edition is a draft, frozen afterwards; deleted
    with its draft edition (``CASCADE`` — only drafts can be deleted)."""

    edition = models.ForeignKey(
        PayrollEdition,
        verbose_name=_("edition"),
        on_delete=models.CASCADE,
        related_name="%(class)ss",
    )
    note = models.CharField(_("note"), max_length=500, blank=True)

    objects: ClassVar[Any] = EditionRowQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        self._check_draft()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        self._check_draft()
        return super().delete(*args, **kwargs)

    def _check_draft(self) -> None:
        status = (
            PayrollEdition._base_manager.filter(pk=self.edition_id)
            .values_list("status", flat=True)
            .first()
        )
        if status is not None and status != EditionStatus.DRAFT:
            raise PayrollError.on("edition", _FROZEN_FIGURES, "payroll.edition.figures_frozen")


class BracketMixin(models.Model):
    lower = amount_field(_("from"))
    upper = amount_field(_("up to"), null=True)
    rate = rate_field(_("rate"))
    constant = amount_field(_("constant"))

    class Meta:
        abstract = True


def _bracket_checks(prefix: str) -> list[models.BaseConstraint]:
    return [
        models.CheckConstraint(condition=models.Q(lower__gte=0), name=f"{prefix}_lower_positive"),
        models.CheckConstraint(
            condition=models.Q(upper__isnull=True) | models.Q(upper__gt=models.F("lower")),
            name=f"{prefix}_upper_above_lower",
        ),
        models.CheckConstraint(
            condition=models.Q(rate__gte=0, rate__lte=1), name=f"{prefix}_rate_fraction"
        ),
    ]


class FederalBracket(BracketMixin, EditionRow):
    """A federal tax bracket: income from ``lower`` up to ``upper`` taxed at rate R, constant K."""

    class Meta:
        ordering = ("edition", "lower")
        verbose_name = _("federal bracket")
        verbose_name_plural = _("federal brackets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("edition", "lower"), name="payroll_fedbracket_unique"),
            *_bracket_checks("payroll_fedbracket"),
        ]

    def __str__(self) -> str:
        return f"FED {self.lower}–{self.upper or ''} @ {self.rate}"


class ProvincialBracket(BracketMixin, EditionRow):
    """A provincial / territorial tax bracket: rate V and constant KP."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)

    class Meta:
        ordering = ("edition", "jurisdiction", "lower")
        verbose_name = _("provincial bracket")
        verbose_name_plural = _("provincial brackets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("edition", "jurisdiction", "lower"), name="payroll_provbracket_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=PROVINCES),
                name="payroll_provbracket_province",
            ),
            *_bracket_checks("payroll_provbracket"),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.lower}–{self.upper or ''} @ {self.rate}"


class ProvincialConstant(EditionRow):
    """A named provincial / territorial figure (basic personal amount, Ontario surtax…)."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    code = models.CharField(_("code"), max_length=40)
    value = value_field(_("value"))

    class Meta:
        ordering = ("edition", "jurisdiction", "code")
        verbose_name = _("provincial constant")
        verbose_name_plural = _("provincial constants")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("edition", "jurisdiction", "code"), name="payroll_provconstant_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=PROVINCES),
                name="payroll_provconstant_province",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} {self.code} = {self.value}"


class StatutoryPlan(models.TextChoices):
    CPP = "CPP", _("Canada Pension Plan")
    CPP2 = "CPP2", _("CPP second additional contributions")
    EI = "EI", _("Employment Insurance")
    EI_QC = "EI_QC", _("Employment Insurance (Quebec)")
    QPP = "QPP", _("Quebec Pension Plan")
    QPP2 = "QPP2", _("QPP additional contributions")
    QPIP = "QPIP", _("Quebec Parental Insurance Plan")


class StatutoryConstant(EditionRow):
    """A CPP / CPP2 / EI / QPP / QPP2 / QPIP figure (rate, maximum earnings, maximum…)."""

    plan = models.CharField(_("plan"), max_length=5, choices=StatutoryPlan.choices)
    code = models.CharField(_("code"), max_length=40)
    value = value_field(_("value"))

    class Meta:
        ordering = ("edition", "plan", "code")
        verbose_name = _("statutory constant")
        verbose_name_plural = _("statutory constants")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("edition", "plan", "code"), name="payroll_statconstant_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(plan__in=StatutoryPlan.values),
                name="payroll_statconstant_plan",
            ),
            models.CheckConstraint(
                condition=models.Q(value__gte=0), name="payroll_statconstant_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.plan} {self.code} = {self.value}"


class ClaimCode(EditionRow):
    """A TD1 claim code of a jurisdiction: total claim from / to and the TC it stands for."""

    jurisdiction = models.CharField(_("jurisdiction"), max_length=3, choices=Jurisdiction.choices)
    code = models.PositiveSmallIntegerField(_("claim code"))
    claim_from = amount_field(_("claim from"))
    claim_to = amount_field(_("claim to"), null=True)
    tc = amount_field(_("claim amount (TC)"))

    class Meta:
        ordering = ("edition", "jurisdiction", "code")
        verbose_name = _("claim code")
        verbose_name_plural = _("claim codes")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("edition", "jurisdiction", "code"), name="payroll_claimcode_unique"
            ),
            models.CheckConstraint(
                condition=models.Q(code__lte=10), name="payroll_claimcode_range"
            ),
            models.CheckConstraint(
                condition=models.Q(jurisdiction__in=Jurisdiction.values),
                name="payroll_claimcode_jurisdiction",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.jurisdiction} claim code {self.code}"


class MiscConstant(EditionRow):
    """A named federal figure (basic personal amount, Canada employment amount…)."""

    code = models.CharField(_("code"), max_length=40)
    value = value_field(_("value"))

    class Meta:
        ordering = ("edition", "code")
        verbose_name = _("federal constant")
        verbose_name_plural = _("federal constants")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("edition", "code"), name="payroll_miscconstant_unique"),
        ]

    def __str__(self) -> str:
        return f"FED {self.code} = {self.value}"


#: The child tables of an edition, in template order.
FIGURE_MODELS: tuple[type[EditionRow], ...] = (
    FederalBracket,
    ProvincialBracket,
    ProvincialConstant,
    StatutoryConstant,
    MiscConstant,
    ClaimCode,
)


# Pay schedules and pay runs (N-02), and earnings, deductions, benefits and employer
# contributions (N-03): their own modules, registered with the app here.
from .item_models import (  # noqa: E402
    DEDUCTION_CATEGORIES,
    BoxKind,
    CalcMethod,
    EmployerContributionRate,
    EmployerContributionRateError,
    Formula,
    PayItemCategory,
    PayItemFrequency,
    PayItemType,
    PayItemTypeError,
    PercentBase,
    SlipType,
    T4BoxCode,
    WorkerPayItem,
    WorkerPayItemError,
)

# The organisation's practice payroll access (N-10-T02).
from .practice_models import PracticePayrollAccess  # noqa: E402
from .run_models import (  # noqa: E402
    EXPENSE_PURPOSES,
    OFF_CYCLE_TYPES,
    POSTED_STATUSES,
    ApprovalAction,
    GLPurpose,
    HolidayRule,
    PayBasis,
    PayFrequency,
    PayItemKind,
    PayrollGLMap,
    PayRun,
    PayRunApproval,
    PayRunError,
    PayRunItem,
    PayRunLine,
    PayRunStatus,
    PayRunType,
    PaySchedule,
    PayScheduleError,
    TaxMethod,
    WorkerPay,
)

# Pay stubs (N-05).
from .stub_models import (  # noqa: E402
    PayStub,
    PayStubBatch,
    PayStubBatchKind,
    PayStubBatchStatus,
    PayStubStatus,
)

# Register ↔ journal tie-out (N-05-T07).
from .tieout_models import PayrollTieOut, TieOutStatus  # noqa: E402

__all__ = [
    "DEDUCTION_CATEGORIES",
    "BoxKind",
    "CalcMethod",
    "EmployerContributionRate",
    "EmployerContributionRateError",
    "Formula",
    "PayItemCategory",
    "PayItemFrequency",
    "PayItemType",
    "PayItemTypeError",
    "PercentBase",
    "SlipType",
    "T4BoxCode",
    "WorkerPayItem",
    "WorkerPayItemError",
    "OFF_CYCLE_TYPES",
    "POSTED_STATUSES",
    "EXPENSE_PURPOSES",
    "ApprovalAction",
    "GLPurpose",
    "HolidayRule",
    "PayBasis",
    "PayFrequency",
    "PayItemKind",
    "PayRun",
    "PayRunApproval",
    "PayRunError",
    "PayRunItem",
    "PayRunLine",
    "PayRunStatus",
    "PayRunType",
    "PayrollGLMap",
    "PayrollTieOut",
    "PaySchedule",
    "PayScheduleError",
    "PayStub",
    "PayStubBatch",
    "PayStubBatchKind",
    "PayStubBatchStatus",
    "PayStubStatus",
    "PracticePayrollAccess",
    "TaxMethod",
    "TieOutStatus",
    "WorkerPay",
]

from .ytd_opening import YtdOpening  # noqa: E402,F401 - T-01-T43 (registered with the app)
