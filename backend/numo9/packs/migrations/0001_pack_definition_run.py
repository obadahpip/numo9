"""Pack definitions and pack runs (K-06-T02), with organisation row-level security."""

import uuid

import django.db.models.deletion
import django.db.models.functions.text
from django.conf import settings
from django.db import migrations, models

import numo9.packs.models
from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    initial = True

    dependencies = [
        ("jobs", "0002_outbox_event"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="PackDefinition",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                ("name", models.CharField(max_length=120, verbose_name="name")),
                (
                    "description",
                    models.CharField(blank=True, max_length=500, verbose_name="description"),
                ),
                (
                    "sections",
                    models.JSONField(blank=True, default=list, verbose_name="sections"),
                ),
                (
                    "options",
                    models.JSONField(
                        blank=True,
                        default=numo9.packs.models.default_pack_options,
                        verbose_name="pack options",
                    ),
                ),
                (
                    "default_params",
                    models.JSONField(
                        blank=True,
                        default=numo9.packs.models.default_pack_params,
                        verbose_name="default parameters",
                    ),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
            ],
            options={
                "verbose_name": "pack definition",
                "verbose_name_plural": "pack definitions",
                "ordering": ("name",),
            },
        ),
        migrations.CreateModel(
            name="PackRun",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "public_id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        unique=True,
                        verbose_name="public ID",
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
                (
                    "updated_at",
                    models.DateTimeField(auto_now=True, verbose_name="updated at"),
                ),
                (
                    "deleted_at",
                    models.DateTimeField(
                        blank=True, editable=False, null=True, verbose_name="deleted at"
                    ),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("queued", "Queued"),
                            ("running", "Generating"),
                            ("succeeded", "Ready"),
                            ("failed", "Failed"),
                        ],
                        default="queued",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "state",
                    models.CharField(
                        choices=[("draft", "Draft"), ("published", "Published")],
                        default="draft",
                        max_length=10,
                        verbose_name="state",
                    ),
                ),
                ("params", models.JSONField(default=dict, verbose_name="parameters")),
                (
                    "sections",
                    models.JSONField(blank=True, default=list, verbose_name="sections"),
                ),
                (
                    "options",
                    models.JSONField(blank=True, default=dict, verbose_name="pack options"),
                ),
                (
                    "content",
                    models.JSONField(blank=True, null=True, verbose_name="section content"),
                ),
                (
                    "snapshot_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="ledger snapshot at"),
                ),
                (
                    "ledger_version",
                    models.CharField(blank=True, max_length=200, verbose_name="ledger version"),
                ),
                (
                    "file_key",
                    models.CharField(blank=True, max_length=500, verbose_name="file"),
                ),
                (
                    "file_name",
                    models.CharField(blank=True, max_length=200, verbose_name="file name"),
                ),
                (
                    "file_size",
                    models.PositiveIntegerField(blank=True, null=True, verbose_name="file size"),
                ),
                (
                    "sha256",
                    models.CharField(blank=True, max_length=64, verbose_name="SHA-256"),
                ),
                (
                    "page_count",
                    models.PositiveIntegerField(blank=True, null=True, verbose_name="pages"),
                ),
                (
                    "duration_ms",
                    models.PositiveIntegerField(
                        blank=True, null=True, verbose_name="duration (ms)"
                    ),
                ),
                (
                    "error_code",
                    models.CharField(blank=True, max_length=100, verbose_name="error code"),
                ),
                ("error", models.TextField(blank=True, verbose_name="error")),
                (
                    "published_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="published at"),
                ),
                (
                    "created_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="created by",
                    ),
                ),
                (
                    "definition",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="runs",
                        to="packs.packdefinition",
                        verbose_name="pack",
                    ),
                ),
                (
                    "job_run",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="+",
                        to="jobs.jobrun",
                        verbose_name="background job",
                    ),
                ),
                (
                    "organisation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="%(app_label)s_%(class)s_set",
                        to="tenancy.organisation",
                        verbose_name="organisation",
                    ),
                ),
                (
                    "published_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="published by",
                    ),
                ),
            ],
            options={
                "verbose_name": "pack run",
                "verbose_name_plural": "pack runs",
                "ordering": ("-created_at", "-pk"),
            },
        ),
        migrations.AddConstraint(
            model_name="packdefinition",
            constraint=models.UniqueConstraint(
                models.F("organisation"),
                django.db.models.functions.text.Lower("name"),
                condition=models.Q(("deleted_at__isnull", True)),
                name="packs_definition_name_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="packdefinition",
            constraint=models.CheckConstraint(
                condition=models.Q(("name", ""), _negated=True),
                name="packs_definition_name",
            ),
        ),
        migrations.AddConstraint(
            model_name="packrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["queued", "running", "succeeded", "failed"])),
                name="packs_run_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="packrun",
            constraint=models.CheckConstraint(
                condition=models.Q(("state__in", ["draft", "published"])),
                name="packs_run_state_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="packrun",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("state", "published"), _negated=True),
                    models.Q(
                        ("snapshot_at__isnull", False),
                        ("status", "succeeded"),
                        models.Q(("file_key", ""), _negated=True),
                    ),
                    _connector="OR",
                ),
                name="packs_run_published_complete",
            ),
        ),
        EnableOrgRLS("packs_packdefinition"),
        EnableOrgRLS("packs_packrun"),
    ]
