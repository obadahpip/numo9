"""Sheet templates and versions (L-03-T02): platform models (allow-listed in tenancy.checks).

Published versions are immutable at the database too: the row trigger
``sheets_templateversion_published_immutable`` (``BEFORE UPDATE OR DELETE``) refuses any change
to, or deletion of, a version stored as published (raw SQL and bulk ``update()`` included); draft →
published stays allowed. PostgreSQL only.
"""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.audit.pg import PostgresOnly

PUBLISHED_IMMUTABLE = """
CREATE FUNCTION sheets_templateversion_refuse_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.status = 'published' THEN
        RAISE EXCEPTION 'sheet template version % is published: % is not allowed', OLD.id, TG_OP
            USING ERRCODE = 'insufficient_privilege',
                  HINT = 'Published template versions are immutable: publish a new version.';
    END IF;
    IF TG_OP = 'DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER sheets_templateversion_published_immutable
    BEFORE UPDATE OR DELETE ON sheets_templateversion
    FOR EACH ROW EXECUTE FUNCTION sheets_templateversion_refuse_change();
"""

PUBLISHED_IMMUTABLE_REVERSE = """
DROP TRIGGER IF EXISTS sheets_templateversion_published_immutable ON sheets_templateversion;
DROP FUNCTION IF EXISTS sheets_templateversion_refuse_change();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("sheets", "0002_cell_change"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SheetTemplate",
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
                    "scope",
                    models.CharField(
                        choices=[
                            ("builtin", "Built-in"),
                            ("practice", "Practice"),
                            ("organisation", "Organisation"),
                        ],
                        max_length=12,
                        verbose_name="level",
                    ),
                ),
                (
                    "key",
                    models.SlugField(blank=True, max_length=60, verbose_name="key"),
                ),
                ("name", models.CharField(max_length=200, verbose_name="name")),
                (
                    "description",
                    models.CharField(blank=True, max_length=500, verbose_name="description"),
                ),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("lead_schedule", "Lead schedule"),
                            ("bank_rec", "Bank reconciliation"),
                            ("ar_rec", "AR reconciliation"),
                            ("ap_rec", "AP reconciliation"),
                            ("cca_continuity", "CCA continuity"),
                            ("loan_continuity", "Loan continuity"),
                            ("book_reconciliation", "Book reconciliation"),
                            ("other", "Other"),
                        ],
                        default="other",
                        max_length=24,
                        verbose_name="category",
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
                    "archived_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="archived at"),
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
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="tenancy.organisation",
                        verbose_name="organisation",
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
            ],
            options={
                "verbose_name": "sheet template",
                "verbose_name_plural": "sheet templates",
                "ordering": ("scope", "name"),
            },
        ),
        migrations.CreateModel(
            name="TemplateVersion",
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
                ("number", models.PositiveIntegerField(verbose_name="version")),
                (
                    "status",
                    models.CharField(
                        choices=[("draft", "Draft"), ("published", "Published")],
                        default="draft",
                        max_length=12,
                        verbose_name="status",
                    ),
                ),
                (
                    "content",
                    models.JSONField(
                        default=dict,
                        help_text='{"tabs": [{"name", "cells", …}]}',
                        verbose_name="content",
                    ),
                ),
                (
                    "notes",
                    models.CharField(blank=True, max_length=500, verbose_name="notes"),
                ),
                (
                    "created_at",
                    models.DateTimeField(auto_now_add=True, verbose_name="created at"),
                ),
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
                (
                    "template",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="versions",
                        to="sheets.sheettemplate",
                        verbose_name="template",
                    ),
                ),
            ],
            options={
                "verbose_name": "sheet template version",
                "verbose_name_plural": "sheet template versions",
                "ordering": ("template", "-number"),
            },
        ),
        migrations.AddConstraint(
            model_name="sheettemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(
                        ("organisation__isnull", True),
                        ("practice__isnull", True),
                        ("scope", "builtin"),
                        models.Q(("key", ""), _negated=True),
                    ),
                    models.Q(
                        ("organisation__isnull", True),
                        ("practice__isnull", False),
                        ("scope", "practice"),
                    ),
                    models.Q(
                        ("organisation__isnull", False),
                        ("practice__isnull", True),
                        ("scope", "organisation"),
                    ),
                    _connector="OR",
                ),
                name="sheets_template_one_owner",
            ),
        ),
        migrations.AddConstraint(
            model_name="sheettemplate",
            constraint=models.UniqueConstraint(
                condition=models.Q(("scope", "builtin")),
                fields=("key",),
                name="sheets_template_builtin_key_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="sheettemplate",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    (
                        "category__in",
                        [
                            "lead_schedule",
                            "bank_rec",
                            "ar_rec",
                            "ap_rec",
                            "cca_continuity",
                            "loan_continuity",
                            "book_reconciliation",
                            "other",
                        ],
                    )
                ),
                name="sheets_template_category_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="templateversion",
            constraint=models.UniqueConstraint(
                fields=("template", "number"),
                name="sheets_templateversion_number_unique",
            ),
        ),
        migrations.AddConstraint(
            model_name="templateversion",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["draft", "published"])),
                name="sheets_templateversion_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="templateversion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("status", "draft"),
                    ("published_at__isnull", False),
                    _connector="OR",
                ),
                name="sheets_templateversion_published_dated",
            ),
        ),
        PostgresOnly(sql=PUBLISHED_IMMUTABLE, reverse_sql=PUBLISHED_IMMUTABLE_REVERSE),
    ]
