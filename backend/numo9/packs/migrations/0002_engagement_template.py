"""Engagement report templates (K-06-T03): a platform model (Numo9 wording and practice
versions; no organisation rows, so no row-level security)."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("packs", "0001_pack_definition_run"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="EngagementTemplate",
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
                    "type",
                    models.CharField(
                        choices=[
                            ("ntr", "Notice to Reader (legacy)"),
                            (
                                "compilation",
                                "Compilation engagement report (CSRS 4200)",
                            ),
                            ("review", "Review engagement report"),
                        ],
                        max_length=12,
                        verbose_name="engagement type",
                    ),
                ),
                (
                    "scope",
                    models.CharField(
                        choices=[("numo9", "Numo9"), ("practice", "Practice")],
                        max_length=10,
                        verbose_name="level",
                    ),
                ),
                (
                    "language",
                    models.CharField(default="en-ca", max_length=5, verbose_name="language"),
                ),
                (
                    "version",
                    models.PositiveIntegerField(default=1, verbose_name="version"),
                ),
                ("name", models.CharField(max_length=200, verbose_name="name")),
                ("body", models.TextField(verbose_name="text")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("published", "Published"),
                            ("superseded", "Superseded"),
                        ],
                        default="draft",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                (
                    "review_status",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("", "Not applicable"),
                            ("pending_client_review", "Pending client review"),
                            ("approved", "Approved by the client"),
                        ],
                        default="",
                        max_length=24,
                        verbose_name="review",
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
                    "published_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="published at"),
                ),
                (
                    "based_on",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="packs.engagementtemplate",
                        verbose_name="based on",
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
                    "practice",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="tenancy.practice",
                        verbose_name="practice",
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
                "verbose_name": "engagement template",
                "verbose_name_plural": "engagement templates",
                "ordering": ("type", "language", "scope", "-version"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            models.Q(("practice__isnull", True), ("scope", "numo9")),
                            models.Q(("practice__isnull", False), ("scope", "practice")),
                            _connector="OR",
                        ),
                        name="packs_template_one_owner",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("type__in", ["ntr", "compilation", "review"])),
                        name="packs_template_type",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["draft", "published", "superseded"])),
                        name="packs_template_status",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("language__in", ("en-ca", "fr-ca"))),
                        name="packs_template_language",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            (
                                "review_status__in",
                                ["", "pending_client_review", "approved"],
                            )
                        ),
                        name="packs_template_review_status",
                    ),
                    models.UniqueConstraint(
                        fields=("scope", "practice", "type", "language", "version"),
                        name="packs_template_version_unique",
                        nulls_distinct=False,
                    ),
                    models.UniqueConstraint(
                        condition=models.Q(("status", "published")),
                        fields=("scope", "practice", "type", "language"),
                        name="packs_template_one_published",
                        nulls_distinct=False,
                    ),
                ],
            },
        ),
    ]
