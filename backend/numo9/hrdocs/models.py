"""HR documents & letters (M-05).

``LetterTemplate`` (M-05-T02) — one letter template of an organisation in one language: its
``letter_type`` (employment offer, confirmation of employment, salary change, termination,
reference, other), ``language`` (``en-ca`` / ``fr-ca``), ``name``, email ``subject`` and ``body``
with merge tags (``{{ worker.first_name }}`` — the registry and the sandboxed renderer are in
``numo9.hrdocs.merge``), and ``version``: saving a changed subject or body makes the next version
(generated letters record the version they used).

Five built-ins (``is_builtin``) are seeded for every organisation from
``data/builtin_templates.json`` (``numo9.hrdocs.seed.ensure_builtin_templates``): English bodies,
each with an ``i18n_key`` (``hrdocs.template.employment_offer``) shared with its French variant
(M-05-T11) and a translated name (gap 42). ``key`` names a template across its languages
(built-ins: the letter type; custom templates: from the name), unique per organisation and
language among live templates.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import Locale
from numo9.audit.mixins import AuditedModel
from numo9.notifications.text import one_line
from numo9.tenancy.models import OrgOwnedModel

MAX_BODY = 20_000
MAX_POLICY_BODY = 100_000


class HrDocsError(ValidationError):
    """A refused change: ``{field: [error]}`` with stable ``hrdocs.…`` codes."""

    @classmethod
    def on(cls, field: str, message: Any, code: str, **params: Any) -> HrDocsError:
        return cls({field: ValidationError(message, code=code, params=params or None)})


class LetterType(models.TextChoices):
    EMPLOYMENT_OFFER = "employment_offer", _("Employment offer")
    EMPLOYMENT_CONFIRMATION = "employment_confirmation", _("Confirmation of employment")
    SALARY_CHANGE = "salary_change", _("Salary change")
    TERMINATION = "termination", _("Termination of employment")
    REFERENCE = "reference", _("Reference letter")
    OTHER = "other", _("Other letter")


class LetterTemplate(AuditedModel, OrgOwnedModel):
    """A letter template in one language (module docstring)."""

    key = models.SlugField(_("key"), max_length=60)
    letter_type = models.CharField(_("letter type"), max_length=32, choices=LetterType.choices)
    language = models.CharField(
        _("language"), max_length=5, choices=Locale.choices, default=Locale.EN_CA
    )
    name = models.CharField(_("name"), max_length=120)
    subject = models.CharField(_("email subject"), max_length=200, blank=True)
    body = models.TextField(_("body"), blank=True)
    version = models.PositiveIntegerField(_("version"), default=1, editable=False)
    is_builtin = models.BooleanField(_("built-in"), default=False, editable=False)
    i18n_key = models.CharField(_("translation key"), max_length=80, blank=True, editable=False)
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("letter_type", "name", "language")
        verbose_name = _("letter template")
        verbose_name_plural = _("letter templates")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("organisation", "key", "language"),
                condition=models.Q(deleted_at__isnull=True),
                name="hrdocs_template_unique_key",
            ),
            models.CheckConstraint(
                condition=models.Q(letter_type__in=LetterType.values),
                name="hrdocs_template_type_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(language__in=Locale.values),
                name="hrdocs_template_language_valid",
            ),
            models.CheckConstraint(condition=models.Q(version__gte=1), name="hrdocs_version_min"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.language}, v{self.version})"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
            if self.pk is not None:
                before = (
                    type(self)
                    ._base_manager.filter(pk=self.pk)
                    .values_list("subject", "body")
                    .first()
                )
                if before is not None and before != (self.subject, self.body):
                    self.version += 1
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        self.name = (self.name or "").strip()
        self.subject = one_line(self.subject or "")
        self.body = (self.body or "").replace("\r\n", "\n").strip()
        if not self.name:
            raise HrDocsError.on("name", _("Give the template a name."), "hrdocs.template.name")
        if self.letter_type not in LetterType.values:
            raise HrDocsError.on(
                "letter_type", _("Choose the kind of letter."), "hrdocs.template.type"
            )
        if self.language not in Locale.values:
            raise HrDocsError.on(
                "language",
                _("Choose English (Canada) or French (Canada)."),
                "hrdocs.template.language",
            )
        if len(self.body) > MAX_BODY:
            raise HrDocsError.on(
                "body",
                _("The letter is too long (at most %(max)s characters).") % {"max": MAX_BODY},
                "hrdocs.template.too_long",
            )
        from .merge import check

        check("subject", self.subject)
        check("body", self.body)
        if not self.key:
            self.key = slugify(self.name).replace("-", "_")[:60] or "letter"
        duplicate = (
            LetterTemplate.objects.unscoped(reason="letter template key check")
            .filter(
                organisation_id=self.organisation_id,
                key=self.key,
                language=self.language,
                deleted_at__isnull=True,
            )
            .exclude(pk=self.pk)
        )
        if self.organisation_id and duplicate.exists():
            raise HrDocsError.on(
                "name",
                _("There is already a template called %(name)s in this language.")
                % {"name": self.name},
                "hrdocs.template.name_taken",
            )


class GeneratedLetter(AuditedModel, OrgOwnedModel):
    """A letter generated for a worker (M-05-T05): the template and the version it used, the
    language, the rendered subject, the PDF stored in the organisation's documents (A-06) and
    attached to the worker, the values typed in, and the email it went out with (A-07), if any.
    """

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="hr_letters",
        verbose_name=_("worker"),
    )
    template = models.ForeignKey(
        LetterTemplate,
        on_delete=models.PROTECT,
        related_name="letters",
        verbose_name=_("template"),
    )
    template_version = models.PositiveIntegerField(_("template version"))
    letter_type = models.CharField(_("letter type"), max_length=32, choices=LetterType.choices)
    language = models.CharField(_("language"), max_length=5, choices=Locale.choices)
    subject = models.CharField(_("subject"), max_length=300, blank=True)
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        verbose_name=_("PDF"),
    )
    file_name = models.CharField(_("file name"), max_length=200)
    inputs = models.JSONField(_("values typed in"), default=dict, blank=True)
    emailed_to = models.EmailField(_("emailed to"), blank=True)
    email_message = models.UUIDField(_("email message"), null=True, blank=True)

    class Meta:
        ordering = ("-created_at", "-id")
        verbose_name = _("generated letter")
        verbose_name_plural = _("generated letters")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(language__in=Locale.values),
                name="hrdocs_letter_language_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(letter_type__in=LetterType.values),
                name="hrdocs_letter_type_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.file_name


# ---- acknowledgements (M-04-T08) ----------------------------------------------------------------


class AcknowledgementStatus(models.TextChoices):
    PENDING = "pending", _("Waiting for acknowledgement")
    ACKNOWLEDGED = "acknowledged", _("Acknowledged")
    SUPERSEDED = "superseded", _("Replaced by a newer version")


class AcknowledgementMethod(models.TextChoices):
    SELF_SERVICE = "self_service", _("In self-service")
    RECORDED = "recorded", _("Recorded by HR (signed on paper)")


class Acknowledgement(AuditedModel, OrgOwnedModel):
    """A worker's acknowledgement of one **version** of a document (M-04-T08): who (``worker``,
    ``acknowledged_by``), which document version (``document_type`` — the version's model label,
    ``hrdocs.PolicyVersion`` for policies, M-05-T07 —, ``document_id`` — its public id —,
    ``document_version``, ``document_title`` as it read then), when (``acknowledged_at``) and from
    where (``ip_address``, ``user_agent``), and how (``method``: in self-service or recorded by
    HR from a signed paper copy).

    The row exists from the request (``requested_at``, ``status`` pending — publishing a version
    asks every worker it applies to) and is completed once; an acknowledged row never changes
    (evidence) and a new version asks again with a new row (``superseded`` for the old pending
    ones), so the history shows what each person acknowledged. Reminders count on the row.
    Service: ``numo9.hrdocs.acknowledgements``."""

    worker = models.ForeignKey(
        "people.Worker",
        on_delete=models.PROTECT,
        related_name="acknowledgements",
        verbose_name=_("worker"),
    )
    document_type = models.CharField(_("document type"), max_length=100)
    document_id = models.UUIDField(_("document version ID"))
    document_version = models.PositiveIntegerField(_("document version"))
    document_title = models.CharField(_("document title"), max_length=200)
    status = models.CharField(
        _("status"),
        max_length=12,
        choices=AcknowledgementStatus.choices,
        default=AcknowledgementStatus.PENDING,
    )
    requested_at = models.DateTimeField(_("requested at"), null=True, blank=True)
    acknowledged_at = models.DateTimeField(_("acknowledged at"), null=True, blank=True)
    acknowledged_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("acknowledged by"),
    )
    method = models.CharField(
        _("how"), max_length=12, choices=AcknowledgementMethod.choices, blank=True
    )
    ip_address = models.GenericIPAddressField(_("IP address"), null=True, blank=True)
    user_agent = models.CharField(_("device"), max_length=300, blank=True)
    reminder_count = models.PositiveSmallIntegerField(_("reminders sent"), default=0)
    last_reminded_at = models.DateTimeField(_("last reminded at"), null=True, blank=True)

    #: Fields an acknowledged row never changes.
    EVIDENCE: ClassVar[tuple[str, ...]] = (
        "worker_id",
        "document_type",
        "document_id",
        "document_version",
        "document_title",
        "acknowledged_at",
        "acknowledged_by_id",
        "method",
        "ip_address",
        "user_agent",
    )

    class Meta:
        ordering = ("-requested_at", "-id")
        verbose_name = _("acknowledgement")
        verbose_name_plural = _("acknowledgements")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("worker", "document_type", "document_id"),
                condition=models.Q(deleted_at__isnull=True),
                name="hrdocs_ack_once_per_version",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=AcknowledgementStatus.values),
                name="hrdocs_ack_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(method__in=("", *AcknowledgementMethod.values)),
                name="hrdocs_ack_method_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="acknowledged")
                | (models.Q(acknowledged_at__isnull=False) & ~models.Q(method="")),
                name="hrdocs_ack_acknowledged_complete",
            ),
            models.CheckConstraint(
                condition=models.Q(document_version__gte=1), name="hrdocs_ack_version_min"
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("document_type", "document_id", "status"), name="hrdocs_ack_doc"),
        ]

    def __str__(self) -> str:
        return f"{self.worker} — {self.document_title} v{self.document_version}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            before = (
                type(self)._base_manager.filter(pk=self.pk).values("status", *self.EVIDENCE).first()
            )
            if before is not None and before["status"] == AcknowledgementStatus.ACKNOWLEDGED:
                changed = [f for f in self.EVIDENCE if getattr(self, f) != before[f]]
                if changed or self.status != AcknowledgementStatus.ACKNOWLEDGED:
                    raise HrDocsError.on(
                        "acknowledged_at",
                        _("An acknowledgement can't be changed once given."),
                        "hrdocs.ack.locked",
                    )
        super().save(*args, **kwargs)


# ---- policy library (M-05-T07) ------------------------------------------------------------------


class PolicyAudience(models.TextChoices):
    ALL_EMPLOYEES = "all_employees", _("All employees")
    DEPARTMENTS = "departments", _("Employees of some departments")


class PolicyVersionStatus(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")
    RETIRED = "retired", _("Replaced by a newer version")


class Policy(AuditedModel, OrgOwnedModel):
    """An HR policy employees must read and acknowledge (M-05-T07): ``title``, ``description``
    and who it applies to (``audience``: all employees, or the employees of some
    ``departments`` — their primary assignment's department, M-02). Its text lives in versions;
    the published one is current (``current_version``). Service: ``numo9.hrdocs.policies``."""

    title = models.CharField(_("title"), max_length=200)
    description = models.CharField(_("description"), max_length=500, blank=True)
    audience = models.CharField(
        _("applies to"),
        max_length=16,
        choices=PolicyAudience.choices,
        default=PolicyAudience.ALL_EMPLOYEES,
    )
    departments = models.ManyToManyField(
        "people.Department", blank=True, related_name="+", verbose_name=_("departments")
    )
    active = models.BooleanField(_("active"), default=True)

    class Meta:
        ordering = ("title",)
        verbose_name = _("policy")
        verbose_name_plural = _("policies")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("title"),
                condition=models.Q(deleted_at__isnull=True),
                name="hrdocs_policy_title_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(audience__in=PolicyAudience.values),
                name="hrdocs_policy_audience_valid",
            ),
        ]

    def __str__(self) -> str:
        return self.title

    def clean(self) -> None:
        super().clean()
        self.title = " ".join((self.title or "").split())
        if not self.title:
            raise HrDocsError.on("title", _("Give the policy a title."), "hrdocs.policy.title")
        if self.audience not in PolicyAudience.values:
            raise HrDocsError.on(
                "audience", _("Choose who the policy applies to."), "hrdocs.policy.audience"
            )
        taken = (
            Policy.objects.unscoped(reason="policy title check")
            .filter(
                organisation_id=self.organisation_id,
                title__iexact=self.title,
                deleted_at__isnull=True,
            )
            .exclude(pk=self.pk)
        )
        if self.organisation_id and taken.exists():
            raise HrDocsError.on(
                "title",
                _("There is already a policy called %(title)s.") % {"title": self.title},
                "hrdocs.policy.title_taken",
            )

    def save(self, *args: Any, **kwargs: Any) -> None:
        if kwargs.get("update_fields") is None:
            self.clean()
        super().save(*args, **kwargs)

    @property
    def current_version(self) -> PolicyVersion | None:
        found: PolicyVersion | None = (
            self.versions.filter(status=PolicyVersionStatus.PUBLISHED, deleted_at__isnull=True)
            .order_by("-version")
            .first()
        )
        return found

    @property
    def draft(self) -> PolicyVersion | None:
        found: PolicyVersion | None = self.versions.filter(
            status=PolicyVersionStatus.DRAFT, deleted_at__isnull=True
        ).first()
        return found


class PolicyVersion(AuditedModel, OrgOwnedModel):
    """One version of a policy: ``version`` (1, 2, …), ``body`` (the text employees read) and/or
    the policy ``document`` (an A-06 file), a ``change_note``, ``status`` draft → published →
    retired. Publishing (``numo9.hrdocs.policies.publish``) asks every employee the policy applies
    to for an acknowledgement (``Acknowledgement`` rows with ``document_type`` =
    ``hrdocs.PolicyVersion``) and notifies them (A-07); the previous version is retired and its
    unanswered requests superseded — a new version resets the acknowledgements, the history stays.
    A published version never changes."""

    policy = models.ForeignKey(
        Policy, on_delete=models.PROTECT, related_name="versions", verbose_name=_("policy")
    )
    version = models.PositiveIntegerField(_("version"))
    status = models.CharField(
        _("status"),
        max_length=10,
        choices=PolicyVersionStatus.choices,
        default=PolicyVersionStatus.DRAFT,
    )
    body = models.TextField(_("text"), blank=True)
    document = models.ForeignKey(
        "files.Document",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("policy document"),
    )
    change_note = models.CharField(_("what changed"), max_length=500, blank=True)
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    published_by = models.ForeignKey(
        "accounts.User",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("published by"),
    )

    #: What a published version never changes.
    FROZEN: ClassVar[tuple[str, ...]] = ("policy_id", "version", "body", "document_id")

    class Meta:
        ordering = ("policy", "-version")
        verbose_name = _("policy version")
        verbose_name_plural = _("policy versions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("policy", "version"),
                condition=models.Q(deleted_at__isnull=True),
                name="hrdocs_policy_version_unique",
            ),
            models.UniqueConstraint(
                fields=("policy",),
                condition=models.Q(status="draft", deleted_at__isnull=True),
                name="hrdocs_policy_one_draft",
            ),
            models.UniqueConstraint(
                fields=("policy",),
                condition=models.Q(status="published", deleted_at__isnull=True),
                name="hrdocs_policy_one_published",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=PolicyVersionStatus.values),
                name="hrdocs_policy_version_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(version__gte=1), name="hrdocs_policy_version_min"
            ),
            models.CheckConstraint(
                condition=models.Q(status="draft") | models.Q(published_at__isnull=False),
                name="hrdocs_policy_version_published_at",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy.title} v{self.version}"

    @property
    def acknowledgement_title(self) -> str:
        """The title stored on acknowledgements (``Acknowledgement.document_title``)."""
        return self.policy.title

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            before = (
                type(self)._base_manager.filter(pk=self.pk).values("status", *self.FROZEN).first()
            )
            published = before is not None and before["status"] != PolicyVersionStatus.DRAFT
            if published and any(getattr(self, f) != before[f] for f in self.FROZEN):
                raise HrDocsError.on(
                    "body",
                    _("A published version can't be changed: start a new version."),
                    "hrdocs.policy.version_locked",
                )
        if kwargs.get("update_fields") is None:
            self.body = (self.body or "").replace("\r\n", "\n").strip()
            if len(self.body) > MAX_POLICY_BODY:
                raise HrDocsError.on(
                    "body",
                    _("The policy text is too long (at most %(max)s characters).")
                    % {"max": MAX_POLICY_BODY},
                    "hrdocs.policy.too_long",
                )
        super().save(*args, **kwargs)
