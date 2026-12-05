"""Management packs (K-06-T02): pack definitions and pack runs.

``PackDefinition`` — a saved pack of the organisation:

- ``name`` — unique in the organisation with case ignored among live definitions;
- ``sections`` — the **ordered** sections ``[{id, key, title, options}]``: each ``key`` is a type
  of the section registry (``numo9.packs.sections`` — K-06's report / KPIs / commentary /
  engagement report, and the types other apps register, e.g. H-13 inventory, FN-05 financing),
  ``options`` cleaned by that type, ``id`` stable so the builder can reorder and edit;
- ``options`` — the pack's own parts, always first: ``cover`` and ``contents`` (on by default),
  ``title`` / ``subtitle`` of the cover, ``branding`` (``practice``: the serving practice's name on
  the cover, or ``none``);
- ``default_params`` — what Generate proposes: ``period`` (a K-01 range preset, default
  ``last_financial_year``) and ``book`` (accounting / tax).

``PackRun`` — one generation of a definition (K-06-T06): the resolved ``params`` (``date_from``,
``date_to``, ``book``), a copy of the definition's ``sections`` and ``options`` as they were, the
job status (queued → running → succeeded / failed with ``error_code`` / ``error``), the
**ledger snapshot** — ``snapshot_at`` (when the figures were read), ``ledger_version`` (K-07-T13
version they were read at) and ``content`` (every section's rendered content, JSON) — and the
PDF (``file_key`` in object storage, name, size, SHA-256, pages). ``state`` Draft → Published
(K-06-T07): a published run is **frozen** — its row and its file never change again
(``PackFrozen``).
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils.translation import gettext_lazy as _

from numo9.audit.mixins import AuditedModel
from numo9.tenancy.models import OrgOwnedModel


def default_pack_options() -> dict[str, Any]:
    return {"cover": True, "contents": True, "title": "", "subtitle": "", "branding": "practice"}


def default_pack_params() -> dict[str, Any]:
    return {"period": "last_financial_year", "book": "accounting"}


BRANDING = ("practice", "none")
BOOKS = ("accounting", "tax")


class RunStatus(models.TextChoices):
    QUEUED = "queued", _("Queued")
    RUNNING = "running", _("Generating")
    SUCCEEDED = "succeeded", _("Ready")
    FAILED = "failed", _("Failed")


class RunState(models.TextChoices):
    DRAFT = "draft", _("Draft")
    PUBLISHED = "published", _("Published")


class PackFrozen(ValidationError):
    """A published pack run can't change."""

    def __init__(self) -> None:
        super().__init__(
            _("This pack is published: it can't be changed. Generate a new run instead."),
            code="packs.run.published",
        )


class PackDefinition(AuditedModel, OrgOwnedModel):
    name = models.CharField(_("name"), max_length=120)
    description = models.CharField(_("description"), max_length=500, blank=True)
    sections = models.JSONField(_("sections"), default=list, blank=True)
    options = models.JSONField(_("pack options"), default=default_pack_options, blank=True)
    default_params = models.JSONField(
        _("default parameters"), default=default_pack_params, blank=True
    )

    class Meta:
        ordering = ("name",)
        verbose_name = _("pack definition")
        verbose_name_plural = _("pack definitions")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                "organisation",
                Lower("name"),
                condition=models.Q(deleted_at__isnull=True),
                name="packs_definition_name_unique",
            ),
            models.CheckConstraint(condition=~models.Q(name=""), name="packs_definition_name"),
        ]

    def __str__(self) -> str:
        return self.name

    def clean(self) -> None:
        from .sections import validate_sections

        self.sections = validate_sections(self.sections)
        options = {**default_pack_options(), **(self.options or {})}
        unknown = sorted(set(options) - set(default_pack_options()))
        if unknown or options["branding"] not in BRANDING:
            raise ValidationError(
                {"options": _("Pack options: cover, contents, title, subtitle, branding.")},
                code="packs.options.invalid",
            )
        options["cover"], options["contents"] = bool(options["cover"]), bool(options["contents"])
        options["title"] = str(options["title"] or "")[:200]
        options["subtitle"] = str(options["subtitle"] or "")[:200]
        self.options = options
        params = {**default_pack_params(), **(self.default_params or {})}
        if params.get("book") not in BOOKS:
            raise ValidationError(
                {"default_params": _("The book is accounting or tax.")},
                code="packs.params.invalid",
            )
        self.default_params = {"period": str(params["period"]), "book": params["book"]}


class PackRun(OrgOwnedModel):
    definition = models.ForeignKey(
        PackDefinition, on_delete=models.PROTECT, related_name="runs", verbose_name=_("pack")
    )
    status = models.CharField(
        _("status"), max_length=10, choices=RunStatus.choices, default=RunStatus.QUEUED
    )
    state = models.CharField(
        _("state"), max_length=10, choices=RunState.choices, default=RunState.DRAFT
    )
    params = models.JSONField(_("parameters"), default=dict)
    sections = models.JSONField(_("sections"), default=list, blank=True)
    options = models.JSONField(_("pack options"), default=dict, blank=True)
    content = models.JSONField(_("section content"), null=True, blank=True)
    snapshot_at = models.DateTimeField(_("ledger snapshot at"), null=True, blank=True)
    ledger_version = models.CharField(_("ledger version"), max_length=200, blank=True)
    file_key = models.CharField(_("file"), max_length=500, blank=True)
    file_name = models.CharField(_("file name"), max_length=200, blank=True)
    file_size = models.PositiveIntegerField(_("file size"), null=True, blank=True)
    sha256 = models.CharField(_("SHA-256"), max_length=64, blank=True)
    page_count = models.PositiveIntegerField(_("pages"), null=True, blank=True)
    duration_ms = models.PositiveIntegerField(_("duration (ms)"), null=True, blank=True)
    error_code = models.CharField(_("error code"), max_length=100, blank=True)
    error = models.TextField(_("error"), blank=True)
    job_run = models.ForeignKey(
        "jobs.JobRun",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("background job"),
    )
    published_at = models.DateTimeField(_("published at"), null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("published by"),
    )

    class Meta:
        ordering = ("-created_at", "-pk")
        verbose_name = _("pack run")
        verbose_name_plural = _("pack runs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=models.Q(status__in=RunStatus.values), name="packs_run_status_valid"
            ),
            models.CheckConstraint(
                condition=models.Q(state__in=RunState.values), name="packs_run_state_valid"
            ),
            # Published ⇒ a finished run with its file and snapshot.
            models.CheckConstraint(
                condition=~models.Q(state="published")
                | (
                    models.Q(status="succeeded", snapshot_at__isnull=False) & ~models.Q(file_key="")
                ),
                name="packs_run_published_complete",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.definition_id} · {self.created_at:%Y-%m-%d %H:%M}" if self.created_at else ""

    @property
    def is_published(self) -> bool:
        return self.state == RunState.PUBLISHED

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.pk is not None:
            stored = (
                PackRun._base_manager.filter(pk=self.pk).values_list("state", flat=True).first()
            )
            if stored == RunState.PUBLISHED:
                raise PackFrozen()
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Any:
        if self.is_published:
            raise PackFrozen()
        return super().delete(*args, **kwargs)


from .template_models import EngagementTemplate  # noqa: E402, F401  # K-06-T03 (platform model)
