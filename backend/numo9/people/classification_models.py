"""Worker classification (N-11) — the factor sets.

``ClassificationFactorSet`` (N-11-T02) — one **version** of the questionnaire used to document
whether a worker is an employee or a self-employed contractor. Platform data (the same for every
organisation; tenancy allow-list), seeded from ``data/classification_factor_sets.json``: version 1
is the CRA set of the phase plan (six factors — intention, control, tools & equipment, financial
risk, opportunity for profit, integration — after guide RC4110 *Employee or Self-employed?*), with
``client_confirmed = False`` until the client confirms it (phase plan §1.5, Agreement 9.1(c)).

- ``Factor`` — one factor of a set: title, plain-language guidance, an optional Québec note
  (Revenu Québec applies the *Civil Code*, articles 2085 and 2098);
- ``FactorQuestion`` — one question of a factor, answered **Yes / No / Not sure**. Each of Yes and
  No *indicates* employee, contractor or neither with a weight (0–5) and a rationale sentence (the
  "why" bullet of the suggestion, N-11-T04); "Not sure" never counts. ``weight`` (1–5) multiplies
  the answer's weight for questions that matter more.

A set is ``draft`` while it is built, then ``published`` (``publish()``: at least one factor, every
factor with at least one question) and from then on **frozen** — its factors and questions can't
be added, changed or removed (``people.classification.set_frozen``), so an assessment always shows
the questions it was answered against. A new version is a new set (same ``code``, next
``version``); ``current_set(code, day)`` = the highest published version in force on the day.
``lean_threshold`` (0.5 < t ≤ 1, 0.65 in version 1) is the share of the points one side needs for
a "leaning" suggestion — data, not code.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

# numo9.people.models imports this module at its end (app loading), when WorkerType exists.
from .models import WorkerType

CRA = "cra"

MAX_WEIGHT = 5


class FactorSetStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    RETIRED = "retired", _("Retired")


class Indicates(models.TextChoices):
    """The side an answer points to."""

    EMPLOYEE = "employee", _("Employee")
    CONTRACTOR = "contractor", _("Contractor")
    NEITHER = "neither", _("Neither")


class Answer(models.TextChoices):
    YES = "yes", _("Yes")
    NO = "no", _("No")
    NOT_SURE = "not_sure", _("Not sure")


def _error(field: str, message: Any, code: str, **params: Any) -> ValidationError:
    return ValidationError({field: ValidationError(message, code=code, params=params or None)})


class ClassificationFactorSet(models.Model):
    """One version of the classification questionnaire (module docstring)."""

    code = models.SlugField(_("code"), max_length=40, default=CRA)
    version = models.PositiveSmallIntegerField(_("version"))
    name = models.CharField(_("name"), max_length=200)
    status = models.CharField(
        _("status"), max_length=10, choices=FactorSetStatus.choices, default=FactorSetStatus.DRAFT
    )
    effective_from = models.DateField(_("effective from"))
    lean_threshold = models.DecimalField(
        _("leaning threshold"),
        max_digits=4,
        decimal_places=3,
        default=Decimal("0.650"),
        help_text=_("Share of the points one side needs for a leaning suggestion, e.g. 0.650."),
    )
    quebec_note = models.TextField(_("Québec note"), blank=True)
    source = models.CharField(
        _("source"), max_length=300, help_text=_("The guide or ruling the questions follow.")
    )
    note = models.CharField(_("note"), max_length=500, blank=True)
    client_confirmed = models.BooleanField(
        _("confirmed by the client"),
        default=False,
        help_text=_("Seeded sets stay unconfirmed until the client confirms them."),
    )
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)

    class Meta:
        ordering = ("code", "-version")
        verbose_name = _("classification factor set")
        verbose_name_plural = _("classification factor sets")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("code", "version"), name="people_factor_set_version"),
            models.CheckConstraint(
                condition=models.Q(status__in=FactorSetStatus.values),
                name="people_factor_set_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(lean_threshold__gt=Decimal("0.5"))
                & models.Q(lean_threshold__lte=Decimal("1")),
                name="people_factor_set_threshold",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="people_factor_set_v1"),
        ]

    def __str__(self) -> str:
        return f"{self.name} (v{self.version})"

    @property
    def frozen(self) -> bool:
        return self.status != FactorSetStatus.DRAFT

    def clean(self) -> None:
        if self.lean_threshold is not None and not (
            Decimal("0.5") < self.lean_threshold <= Decimal("1")
        ):
            raise _error(
                "lean_threshold",
                _("The leaning threshold is more than 0.5 and at most 1."),
                "people.classification.threshold",
            )

    def publish(self) -> ClassificationFactorSet:
        """Draft → published (then frozen). Every factor needs at least one question."""
        if self.status != FactorSetStatus.DRAFT:
            raise _error(
                "status",
                _("Only a draft factor set is published."),
                "people.classification.set_frozen",
            )
        factors = list(self.factors.all())
        if not factors:
            raise _error(
                "factors", _("Add at least one factor."), "people.classification.set_empty"
            )
        empty = [f.title for f in factors if not f.questions.exists()]
        if empty:
            raise _error(
                "factors",
                _("Every factor needs a question: %(factors)s."),
                "people.classification.factor_empty",
                factors=", ".join(empty),
            )
        self.status = FactorSetStatus.PUBLISHED
        self.published_at = timezone.now()
        self.save(update_fields=["status", "published_at"])
        return self

    def questions(self) -> models.QuerySet[FactorQuestion]:
        return FactorQuestion.objects.filter(factor__factor_set=self).order_by(
            "factor__position", "position"
        )


def current_set(code: str = CRA, day: dt.date | None = None) -> ClassificationFactorSet | None:
    """The highest published version of ``code`` in force on ``day`` (today by default)."""
    day = day or timezone.localdate()
    found: ClassificationFactorSet | None = (
        ClassificationFactorSet.objects.filter(
            code=code, status=FactorSetStatus.PUBLISHED, effective_from__lte=day
        )
        .order_by("-version")
        .first()
    )
    return found


class _FrozenGuard(models.Model):
    """Refuses saves and deletes once the set is published."""

    class Meta:
        abstract = True

    def save(self, *args: Any, **kwargs: Any) -> None:
        self._check_open()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> tuple[int, dict[str, int]]:
        self._check_open()
        return super().delete(*args, **kwargs)

    def _factor_set(self) -> ClassificationFactorSet:
        raise NotImplementedError

    def _check_open(self) -> None:
        if self._factor_set().frozen:
            raise _error(
                "factor_set",
                _("Factor set %(set)s is published: create a new version to change it."),
                "people.classification.set_frozen",
                set=str(self._factor_set()),
            )


class Factor(_FrozenGuard):
    """One factor of a set (module docstring)."""

    factor_set = models.ForeignKey(
        ClassificationFactorSet,
        on_delete=models.CASCADE,
        related_name="factors",
        verbose_name=_("factor set"),
    )
    code = models.SlugField(_("code"), max_length=40)
    position = models.PositiveSmallIntegerField(_("position"))
    title = models.CharField(_("title"), max_length=120)
    guidance = models.TextField(_("guidance"))
    quebec_note = models.TextField(_("Québec note"), blank=True)

    class Meta:
        ordering = ("factor_set", "position")
        verbose_name = _("classification factor")
        verbose_name_plural = _("classification factors")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("factor_set", "code"), name="people_factor_code"),
            models.UniqueConstraint(
                fields=("factor_set", "position"), name="people_factor_position"
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def _factor_set(self) -> ClassificationFactorSet:
        return self.factor_set


class FactorQuestion(_FrozenGuard):
    """One Yes / No / Not sure question of a factor (module docstring)."""

    factor = models.ForeignKey(
        Factor, on_delete=models.CASCADE, related_name="questions", verbose_name=_("factor")
    )
    code = models.SlugField(_("code"), max_length=60)
    position = models.PositiveSmallIntegerField(_("position"))
    text = models.CharField(_("question"), max_length=300)
    help = models.TextField(_("help"), blank=True)
    weight = models.PositiveSmallIntegerField(
        _("question weight"), default=1, help_text=_("Multiplies the answer's weight (1–5).")
    )
    yes_indicates = models.CharField(_("Yes indicates"), max_length=10, choices=Indicates.choices)
    yes_weight = models.PositiveSmallIntegerField(_("Yes weight"), default=1)
    yes_rationale = models.CharField(_("Yes rationale"), max_length=300, blank=True)
    no_indicates = models.CharField(_("No indicates"), max_length=10, choices=Indicates.choices)
    no_weight = models.PositiveSmallIntegerField(_("No weight"), default=1)
    no_rationale = models.CharField(_("No rationale"), max_length=300, blank=True)

    class Meta:
        ordering = ("factor", "position")
        verbose_name = _("classification question")
        verbose_name_plural = _("classification questions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("factor", "code"), name="people_question_code"),
            models.UniqueConstraint(fields=("factor", "position"), name="people_question_position"),
            models.CheckConstraint(
                condition=models.Q(weight__gte=1, weight__lte=MAX_WEIGHT),
                name="people_question_weight",
            ),
            models.CheckConstraint(
                condition=models.Q(yes_weight__lte=MAX_WEIGHT, no_weight__lte=MAX_WEIGHT),
                name="people_question_answer_weight",
            ),
            models.CheckConstraint(
                condition=models.Q(yes_indicates__in=Indicates.values)
                & models.Q(no_indicates__in=Indicates.values),
                name="people_question_indicates_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.text

    def _factor_set(self) -> ClassificationFactorSet:
        return self.factor.factor_set

    def indicator(self, answer: str) -> tuple[str, int, str]:
        """``(indicates, points, rationale)`` of an answer; "Not sure" counts for neither."""
        if answer == Answer.YES:
            side, weight, why = self.yes_indicates, self.yes_weight, self.yes_rationale
        elif answer == Answer.NO:
            side, weight, why = self.no_indicates, self.no_weight, self.no_rationale
        else:
            return Indicates.NEITHER, 0, ""
        if side == Indicates.NEITHER:
            return Indicates.NEITHER, 0, why
        return side, weight * self.weight, why

    def clean(self) -> None:
        errors: dict[str, list[ValidationError]] = {}
        if not 1 <= (self.weight or 0) <= MAX_WEIGHT:
            errors.setdefault("weight", []).append(
                ValidationError(
                    _("Use a weight from 1 to %(max)s."),
                    code="people.classification.weight",
                    params={"max": MAX_WEIGHT},
                )
            )
        for answer in ("yes", "no"):
            side = getattr(self, f"{answer}_indicates")
            weight = getattr(self, f"{answer}_weight")
            if weight is not None and weight > MAX_WEIGHT:
                errors.setdefault(f"{answer}_weight", []).append(
                    ValidationError(
                        _("Use a weight from 0 to %(max)s."),
                        code="people.classification.weight",
                        params={"max": MAX_WEIGHT},
                    )
                )
            if side != Indicates.NEITHER and not getattr(self, f"{answer}_rationale").strip():
                errors.setdefault(f"{answer}_rationale", []).append(
                    ValidationError(
                        _("Say why this answer points to a side: it is shown in the suggestion."),
                        code="people.classification.rationale",
                    )
                )
            if side != Indicates.NEITHER and not weight:
                errors.setdefault(f"{answer}_weight", []).append(
                    ValidationError(
                        _("An answer that points to a side needs a weight above 0."),
                        code="people.classification.weight",
                    )
                )
        if errors:
            raise ValidationError(errors)


# ---- Assessments (N-11-T03) ----------------------------------------------------------------------


class AssessmentStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    DETERMINED = "determined", _("Determined")


class Suggestion(models.TextChoices):
    """What the answers point to (N-11-T04) — never a decision."""

    EMPLOYEE_LEANING = "employee_leaning", _("Employee-leaning")
    CONTRACTOR_LEANING = "contractor_leaning", _("Contractor-leaning")
    INCONCLUSIVE = "inconclusive", _("Inconclusive")


class Treatment(models.TextChoices):
    """Source-deduction treatment that follows a determination (N-11-T05)."""

    STATUTORY = "statutory", _("Statutory deductions — CPP/QPP, EI, income tax; T4")
    NO_WITHHOLDING = "no_withholding", _("No withholding — payments on a T4A (box 048)")


class ClassificationAssessment(AuditedModel, OrgOwnedModel):
    """One documented assessment of a worker against a factor set version (N-11-T03).

    ``draft`` while the questionnaire is answered (at most one draft per worker); the suggestion
    (``suggestion``, ``employee_points`` / ``contractor_points``, ``rationale`` — the "why" list,
    ``suggested_at``) is stored by the suggestion engine (N-11-T04). A user's **determination**
    (N-11-T05) makes it ``determined``: ``determination`` (employee / contractor), the
    ``treatment`` that follows, ``effective_from``, ``previous_type`` (the type in force the day
    before), ``reason``, ``determined_by`` / ``determined_at``. A determined assessment is never
    edited (answers and evidence included); a reassessment is a new assessment. Two determinations
    of a worker never start on the same day.
    """

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="classification_assessments",
        verbose_name=_("worker"),
    )
    factor_set = models.ForeignKey(
        ClassificationFactorSet,
        on_delete=models.PROTECT,
        related_name="assessments",
        verbose_name=_("factor set"),
    )
    status = models.CharField(
        _("status"), max_length=12, choices=AssessmentStatus.choices, default=AssessmentStatus.DRAFT
    )
    suggestion = models.CharField(
        _("suggestion"), max_length=20, choices=Suggestion.choices, blank=True
    )
    employee_points = models.PositiveIntegerField(_("employee points"), default=0)
    contractor_points = models.PositiveIntegerField(_("contractor points"), default=0)
    rationale = models.JSONField(
        _("rationale"),
        default=list,
        blank=True,
        help_text=_("The answers that counted: factor, question, side, points, reason."),
    )
    suggested_at = models.DateTimeField(_("suggested at"), null=True, blank=True)
    determination = models.CharField(
        _("determination"), max_length=12, choices=WorkerType.choices, blank=True
    )
    treatment = models.CharField(
        _("treatment"), max_length=16, choices=Treatment.choices, blank=True
    )
    effective_from = models.DateField(_("effective from"), null=True, blank=True)
    previous_type = models.CharField(
        _("type before"),
        max_length=12,
        choices=WorkerType.choices,
        blank=True,
        default="",
        db_default="",
        help_text=_("The worker type in force the day before the determination took effect."),
    )
    reason = models.TextField(_("reason"), blank=True)
    determined_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("determined by"),
    )
    determined_at = models.DateTimeField(_("determined at"), null=True, blank=True)

    #: A SIN or bank number typed into the reason never reaches the audit log (M-01-T07).
    audit_scrub_text: ClassVar[bool] = True

    class Meta:
        ordering = ("worker", "-created_at")
        verbose_name = _("classification assessment")
        verbose_name_plural = _("classification assessments")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=AssessmentStatus.values),
                name="people_assessment_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(suggestion="") | models.Q(suggestion__in=Suggestion.values),
                name="people_assessment_suggestion_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(determination="")
                | models.Q(determination__in=WorkerType.values),
                name="people_assessment_determination_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(previous_type="")
                | models.Q(previous_type__in=WorkerType.values),
                name="people_assessment_previous_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(treatment="") | models.Q(treatment__in=Treatment.values),
                name="people_assessment_treatment_valid",
            ),
            # A determination is complete: outcome, treatment, date, reason, who and when.
            models.CheckConstraint(
                condition=~models.Q(status=AssessmentStatus.DETERMINED)
                | (
                    ~models.Q(determination="")
                    & ~models.Q(treatment="")
                    & models.Q(effective_from__isnull=False)
                    & ~models.Q(reason="")
                    & models.Q(determined_at__isnull=False)
                ),
                name="people_assessment_determination_complete",
            ),
            models.UniqueConstraint(
                fields=("worker",),
                condition=models.Q(status=AssessmentStatus.DRAFT, deleted_at__isnull=True),
                name="people_assessment_one_draft",
            ),
            models.UniqueConstraint(
                fields=("worker", "effective_from"),
                condition=models.Q(status=AssessmentStatus.DETERMINED, deleted_at__isnull=True),
                name="people_assessment_one_per_day",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(
                fields=("organisation", "worker", "status"), name="people_assessment_worker"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.worker} — {self.factor_set} ({self.get_status_display()})"

    @property
    def locked(self) -> bool:
        return self.status != AssessmentStatus.DRAFT


class FactorAnswer(AuditedModel, OrgOwnedModel):
    """The answer to one question of an assessment (N-11-T03): Yes / No / Not sure and an optional
    note (scrubbed of SIN / bank shapes). Evidence files are A-06 attachments on the answer
    (``numo9.people.classification.attach_evidence``). Answers of a determined assessment can't
    change (``people.classification.assessment_locked``); the question must belong to the
    assessment's factor set (``people.classification.question_set``)."""

    assessment = models.ForeignKey(
        ClassificationAssessment,
        on_delete=models.PROTECT,
        related_name="answers",
        verbose_name=_("assessment"),
    )
    question = models.ForeignKey(
        FactorQuestion, on_delete=models.PROTECT, related_name="+", verbose_name=_("question")
    )
    answer = models.CharField(_("answer"), max_length=10, choices=Answer.choices)
    note = models.CharField(_("note"), max_length=1000, blank=True)

    audit_scrub_text: ClassVar[bool] = True

    class Meta:
        ordering = ("assessment", "question__factor__position", "question__position")
        verbose_name = _("classification answer")
        verbose_name_plural = _("classification answers")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("assessment", "question"),
                condition=models.Q(deleted_at__isnull=True),
                name="people_answer_once",
            ),
            models.CheckConstraint(
                condition=models.Q(answer__in=Answer.values), name="people_answer_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.question.code}: {self.answer}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.assessment.locked:
            raise _error(
                "assessment",
                _("This assessment is determined: start a new assessment to change answers."),
                "people.classification.assessment_locked",
            )
        super().save(*args, **kwargs)

    def clean(self) -> None:
        if (
            self.question_id
            and self.assessment_id
            and self.question.factor.factor_set_id != self.assessment.factor_set_id
        ):
            raise _error(
                "question",
                _("This question isn't part of the assessment's factor set."),
                "people.classification.question_set",
            )
