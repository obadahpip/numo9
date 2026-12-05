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
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import Locale
from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel

MAX_BODY = 20_000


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
        self.subject = " ".join((self.subject or "").split())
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
