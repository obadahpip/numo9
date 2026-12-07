"""UAT sign-off sheet (T-02-T01): runs, rows and evidence — platform data (no organisation).

``UATRun`` — one user-acceptance run of a delivery phase in an environment (Phase 5 on
staging…): when the phase was delivered to the client (``delivered_at``: Agreement 7.4, deemed
acceptance after 10 business days of silence is counted from it), its status and the
decision-maker's signature (typed name, user, time; Agreement 7.5 minor-defect list).

``UATRow`` — one line of the sheet: a Plan §3 acceptance criterion (``ref`` ``D-03b-AC1``) or a
§4 gap row (``gap-27``) of a component, the criterion text quoted from the Plan, the UAT script
that tests it (``script_ref`` into ``docs/uat/``, with the script's steps, test data and expected
result copied by ``uat_seed``), the tester's result (not started / passed / failed / blocked),
who tested it and when, the defect link of a failed row and notes.

``UATEvidence`` — what proves a row's result: a file (screenshot, export, PDF in the files
bucket under ``uat/…``), pasted text or a link. Business rules enforced by the services (T-02-T03):
a row is passed only with evidence; a failed row carries a defect link; a blocked row names why
(client input does not count against GMA).

Only platform staff holding ``uat.test`` / ``uat.sign`` reach these records (platform-owner
scoped, see ``numo9.tenancy.checks`` allow-list).
"""

from __future__ import annotations

import re
import uuid
from typing import ClassVar

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

#: ``D-03b-AC1`` (criterion of deliverable D-03b), ``FN-01-AC2``, ``gap-27`` (Plan §4 row 27).
REF = re.compile(
    r"^(?:(?P<deliverable>[A-Z]{1,2}-\d{2}[a-z]?)-AC(?P<n>\d{1,2})|gap-(?P<gap>\d{2}))$"
)
ref_validator = RegexValidator(REF, _("Use a criterion reference like D-03b-AC1 or gap-27."))


class RunStatus(models.TextChoices):
    OPEN = "open", _("In progress")
    SIGNED = "signed", _("Accepted and signed")
    ACCEPTED_MINOR = "accepted_minor", _("Accepted with minor defects listed")
    DEEMED = "deemed", _("Deemed accepted (no response in 10 business days)")


class Environment(models.TextChoices):
    STAGING = "staging", _("Staging")
    PRODUCTION = "production", _("Production")
    LOCAL = "local", _("Local / demo")


class RowKind(models.TextChoices):
    CRITERION = "criterion", _("Acceptance criterion")
    GAP = "gap", _("Gap row")


class RowSource(models.TextChoices):
    PLAN = "plan", _("Project Plan")
    SCRIPT = "script", _("UAT script")


class RowStatus(models.TextChoices):
    NOT_STARTED = "not_started", _("Not started")
    PASSED = "passed", _("Passed")
    FAILED = "failed", _("Failed")
    BLOCKED = "blocked", _("Blocked")


class BlockedReason(models.TextChoices):
    CLIENT_INPUT = "client_input", _("Waiting for client input")
    ENVIRONMENT = "environment", _("Environment problem")
    DEPENDENCY = "dependency", _("Depends on a failed row")
    OTHER = "other", _("Other")


class EvidenceKind(models.TextChoices):
    FILE = "file", _("File")
    TEXT = "text", _("Pasted text")
    LINK = "link", _("Link")


class UATRun(models.Model):
    """A user-acceptance test run (T-02): the sign-off sheet of one delivery phase on one
    environment, with its delivery date (starts the deemed-acceptance period) and sign-off."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    name = models.CharField(_("name"), max_length=120, unique=True)
    phase = models.PositiveSmallIntegerField(_("delivery phase"))
    environment = models.CharField(
        _("environment"), max_length=12, choices=Environment.choices, default=Environment.STAGING
    )
    environment_url = models.URLField(
        _("environment address"),
        blank=True,
        help_text=_("Base address for the rows' deep links, e.g. https://staging.numo9.ca."),
    )
    delivered_at = models.DateField(
        _("delivered to the client on"),
        null=True,
        blank=True,
        help_text=_("Starts the 10-business-day deemed-acceptance period (Agreement 7.4)."),
    )
    status = models.CharField(
        _("status"), max_length=16, choices=RunStatus.choices, default=RunStatus.OPEN
    )
    signed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("signed by"),
    )
    signed_name = models.CharField(_("typed name of the signatory"), max_length=120, blank=True)
    signed_at = models.DateTimeField(_("signed at"), null=True, blank=True)
    minor_defects = models.TextField(
        _("minor defects agreed"),
        blank=True,
        help_text=_("Remaining defects the client lists as minor (Agreement 7.5)."),
    )
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("created by"),
    )

    class Meta:
        ordering = ("-created_at",)
        verbose_name = _("UAT run")
        verbose_name_plural = _("UAT runs")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(condition=models.Q(phase__lte=9), name="uat_run_phase_range"),
            # Signed (or accepted with minor defects): a person, their typed name and the time.
            models.CheckConstraint(
                condition=~models.Q(status__in=("signed", "accepted_minor"))
                | (
                    models.Q(signed_by__isnull=False)
                    & models.Q(signed_at__isnull=False)
                    & ~models.Q(signed_name="")
                ),
                name="uat_run_signature_complete",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="accepted_minor") | ~models.Q(minor_defects=""),
                name="uat_run_minor_defects_listed",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="deemed") | models.Q(delivered_at__isnull=False),
                name="uat_run_deemed_needs_delivery",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class UATRow(models.Model):
    """One acceptance criterion of a UAT run (T-02): plan component, deliverable, reference,
    criterion, test script, result and tester."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    run = models.ForeignKey(
        UATRun, on_delete=models.CASCADE, related_name="rows", verbose_name=_("run")
    )
    component = models.CharField(
        _("component"), max_length=8, help_text=_("Plan component: A, U, D, FN… or GAP.")
    )
    deliverable = models.CharField(_("deliverable"), max_length=12, blank=True)
    ref = models.CharField(_("reference"), max_length=24, validators=[ref_validator])
    kind = models.CharField(_("kind"), max_length=10, choices=RowKind.choices)
    source = models.CharField(
        _("criterion source"), max_length=8, choices=RowSource.choices, default=RowSource.PLAN
    )
    criterion = models.TextField(_("criterion"))
    position = models.PositiveIntegerField(_("order"), default=0)
    # The UAT script (docs/uat/…) that tests the row; copied by uat_seed (T-02-T02).
    script_ref = models.CharField(_("script"), max_length=200, blank=True)
    steps = models.TextField(_("steps"), blank=True)
    test_data = models.TextField(_("test data"), blank=True)
    expected = models.TextField(_("expected result"), blank=True)
    gap_refs = models.CharField(_("gap rows"), max_length=120, blank=True)
    deep_link = models.CharField(
        _("deep link"), max_length=300, blank=True, help_text=_("Path in the environment.")
    )
    # Result.
    status = models.CharField(
        _("status"), max_length=12, choices=RowStatus.choices, default=RowStatus.NOT_STARTED
    )
    blocked_reason = models.CharField(
        _("blocked because"), max_length=16, choices=BlockedReason.choices, blank=True
    )
    tester = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("tester"),
    )
    tested_at = models.DateTimeField(_("tested at"), null=True, blank=True)
    defect_url = models.URLField(_("defect link"), blank=True, max_length=500)
    notes = models.TextField(_("notes"), blank=True)
    updated_at = models.DateTimeField(_("updated at"), auto_now=True)

    class Meta:
        ordering = ("run", "position", "ref")
        verbose_name = _("UAT row")
        verbose_name_plural = _("UAT rows")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(fields=("run", "ref"), name="uat_row_ref_unique_in_run"),
            models.CheckConstraint(
                condition=~models.Q(status="blocked") | ~models.Q(blocked_reason=""),
                name="uat_row_blocked_has_reason",
            ),
            models.CheckConstraint(
                condition=models.Q(status="blocked") | models.Q(blocked_reason=""),
                name="uat_row_reason_only_when_blocked",
            ),
            models.CheckConstraint(
                condition=~models.Q(status__in=("passed", "failed", "blocked"))
                | (models.Q(tester__isnull=False) & models.Q(tested_at__isnull=False)),
                name="uat_row_result_has_tester",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="failed") | ~models.Q(defect_url=""),
                name="uat_row_failed_has_defect",
            ),
            models.CheckConstraint(
                condition=(models.Q(kind="gap") & models.Q(component="GAP"))
                | (models.Q(kind="criterion") & ~models.Q(component="GAP")),
                name="uat_row_gap_component",
            ),
        ]
        indexes: ClassVar[list[models.Index]] = [
            models.Index(fields=("run", "component", "position"), name="uat_row_component_idx"),
            models.Index(fields=("run", "status"), name="uat_row_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.run} · {self.ref}"


class UATEvidence(models.Model):
    """Evidence attached to a UAT row (T-02): a stored file, pasted text or a link, with who
    added it."""

    public_id = models.UUIDField(_("public ID"), default=uuid.uuid4, unique=True, editable=False)
    row = models.ForeignKey(
        UATRow, on_delete=models.CASCADE, related_name="evidence", verbose_name=_("row")
    )
    kind = models.CharField(_("kind"), max_length=8, choices=EvidenceKind.choices)
    # A file in the files bucket under uat/<run>/<row>/… (A-06 storage).
    file_key = models.CharField(_("storage key"), max_length=500, blank=True)
    filename = models.CharField(_("file name"), max_length=255, blank=True)
    content_type = models.CharField(_("type"), max_length=100, blank=True)
    size = models.PositiveBigIntegerField(_("size (bytes)"), default=0)
    sha256 = models.CharField(_("SHA-256"), max_length=64, blank=True)
    text = models.TextField(_("pasted text"), blank=True)
    url = models.URLField(_("link"), blank=True, max_length=500)
    created_at = models.DateTimeField(_("added at"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
        verbose_name=_("added by"),
    )

    class Meta:
        ordering = ("row", "created_at")
        verbose_name = _("UAT evidence")
        verbose_name_plural = _("UAT evidence")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.CheckConstraint(
                condition=(models.Q(kind="file") & ~models.Q(file_key="") & ~models.Q(filename=""))
                | (models.Q(kind="text") & ~models.Q(text=""))
                | (models.Q(kind="link") & ~models.Q(url="")),
                name="uat_evidence_matches_kind",
            ),
        ]

    def __str__(self) -> str:
        return self.filename or self.url or self.text[:40]


class TestSource(models.TextChoices):
    PYTEST = "pytest", _("pytest (backend)")
    PLAYWRIGHT = "playwright", _("Playwright (browser)")


class TestOutcome(models.TextChoices):
    PASSED = "passed", _("Passed")
    FAILED = "failed", _("Failed")
    SKIPPED = "skipped", _("Skipped")
    ERROR = "error", _("Error")


class UATTestResult(models.Model):
    """The latest CI result of one automated test linked to a row (T-02-T28): the test named in
    the row's script ("Automated: `backend/tests/test_x.py`") or a test tagged with the row's
    ref (``@pytest.mark.gap("gap-27")``, ``@pytest.mark.uat("D-03b-AC1")``, ``@gap-27`` in a
    Playwright title). One row per (row, source, test); a newer CI run replaces the result."""

    __test__ = False  # not a pytest test class

    row = models.ForeignKey(
        UATRow, on_delete=models.CASCADE, related_name="test_results", verbose_name=_("row")
    )
    source = models.CharField(_("source"), max_length=12, choices=TestSource.choices)
    test_id = models.CharField(_("test"), max_length=500)
    file = models.CharField(_("test file"), max_length=300, blank=True)
    outcome = models.CharField(_("outcome"), max_length=8, choices=TestOutcome.choices)
    duration = models.FloatField(_("duration (s)"), default=0)
    matched_by = models.CharField(_("matched by"), max_length=8)  # "file" | "tag"
    run_url = models.URLField(_("CI run"), blank=True, max_length=500)
    commit = models.CharField(_("commit"), max_length=40, blank=True)
    recorded_at = models.DateTimeField(_("recorded at"))

    class Meta:
        ordering = ("row", "source", "test_id")
        verbose_name = _("UAT automated test result")
        verbose_name_plural = _("UAT automated test results")
        constraints: ClassVar[list[models.BaseConstraint]] = [
            models.UniqueConstraint(
                fields=("row", "source", "test_id"), name="uat_test_result_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.row.ref} · {self.test_id} · {self.outcome}"
