"""Worker-classification assessments and answers (N-11-T03): one draft per worker, one
determination per worker and day, a determination is complete (check), forced RLS."""

import uuid

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

from numo9.tenancy.rls import EnableOrgRLS


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0011_seed_classification_factor_sets"),
        ("tenancy", "0007_organisation_demo_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ClassificationAssessment",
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
                        choices=[("draft", "Draft"), ("determined", "Determined")],
                        default="draft",
                        max_length=12,
                        verbose_name="status",
                    ),
                ),
                (
                    "suggestion",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("employee_leaning", "Employee-leaning"),
                            ("contractor_leaning", "Contractor-leaning"),
                            ("inconclusive", "Inconclusive"),
                        ],
                        max_length=20,
                        verbose_name="suggestion",
                    ),
                ),
                (
                    "employee_points",
                    models.PositiveIntegerField(default=0, verbose_name="employee points"),
                ),
                (
                    "contractor_points",
                    models.PositiveIntegerField(default=0, verbose_name="contractor points"),
                ),
                (
                    "rationale",
                    models.JSONField(
                        blank=True,
                        default=list,
                        help_text="The answers that counted: factor, question, side, points, reason.",
                        verbose_name="rationale",
                    ),
                ),
                (
                    "suggested_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="suggested at"),
                ),
                (
                    "determination",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("employee", "Employee"),
                            ("contractor", "Contractor"),
                        ],
                        max_length=12,
                        verbose_name="determination",
                    ),
                ),
                (
                    "treatment",
                    models.CharField(
                        blank=True,
                        choices=[
                            (
                                "statutory",
                                "Statutory deductions — CPP/QPP, EI, income tax; T4",
                            ),
                            (
                                "no_withholding",
                                "No withholding — payments on a T4A (box 048)",
                            ),
                        ],
                        max_length=16,
                        verbose_name="treatment",
                    ),
                ),
                (
                    "effective_from",
                    models.DateField(blank=True, null=True, verbose_name="effective from"),
                ),
                ("reason", models.TextField(blank=True, verbose_name="reason")),
                (
                    "determined_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="determined at"),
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
                    "determined_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to=settings.AUTH_USER_MODEL,
                        verbose_name="determined by",
                    ),
                ),
                (
                    "factor_set",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="assessments",
                        to="people.classificationfactorset",
                        verbose_name="factor set",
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
                    "worker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="classification_assessments",
                        to="people.worker",
                        verbose_name="worker",
                    ),
                ),
            ],
            options={
                "verbose_name": "classification assessment",
                "verbose_name_plural": "classification assessments",
                "ordering": ("worker", "-created_at"),
            },
        ),
        migrations.CreateModel(
            name="FactorAnswer",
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
                    "answer",
                    models.CharField(
                        choices=[
                            ("yes", "Yes"),
                            ("no", "No"),
                            ("not_sure", "Not sure"),
                        ],
                        max_length=10,
                        verbose_name="answer",
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=1000, verbose_name="note"),
                ),
                (
                    "assessment",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="answers",
                        to="people.classificationassessment",
                        verbose_name="assessment",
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
                (
                    "question",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="+",
                        to="people.factorquestion",
                        verbose_name="question",
                    ),
                ),
            ],
            options={
                "verbose_name": "classification answer",
                "verbose_name_plural": "classification answers",
                "ordering": (
                    "assessment",
                    "question__factor__position",
                    "question__position",
                ),
            },
        ),
        migrations.AddIndex(
            model_name="classificationassessment",
            index=models.Index(
                fields=["organisation", "worker", "status"],
                name="people_assessment_worker",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["draft", "determined"])),
                name="people_assessment_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("suggestion", ""),
                    (
                        "suggestion__in",
                        ["employee_leaning", "contractor_leaning", "inconclusive"],
                    ),
                    _connector="OR",
                ),
                name="people_assessment_suggestion_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("determination", ""),
                    ("determination__in", ["employee", "contractor"]),
                    _connector="OR",
                ),
                name="people_assessment_determination_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("treatment", ""),
                    ("treatment__in", ["statutory", "no_withholding"]),
                    _connector="OR",
                ),
                name="people_assessment_treatment_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    models.Q(("status", "determined"), _negated=True),
                    models.Q(
                        models.Q(("determination", ""), _negated=True),
                        models.Q(("treatment", ""), _negated=True),
                        ("effective_from__isnull", False),
                        models.Q(("reason", ""), _negated=True),
                        ("determined_at__isnull", False),
                    ),
                    _connector="OR",
                ),
                name="people_assessment_determination_complete",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True), ("status", "draft")),
                fields=("worker",),
                name="people_assessment_one_draft",
            ),
        ),
        migrations.AddConstraint(
            model_name="classificationassessment",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True), ("status", "determined")),
                fields=("worker", "effective_from"),
                name="people_assessment_one_per_day",
            ),
        ),
        migrations.AddConstraint(
            model_name="factoranswer",
            constraint=models.UniqueConstraint(
                condition=models.Q(("deleted_at__isnull", True)),
                fields=("assessment", "question"),
                name="people_answer_once",
            ),
        ),
        migrations.AddConstraint(
            model_name="factoranswer",
            constraint=models.CheckConstraint(
                condition=models.Q(("answer__in", ["yes", "no", "not_sure"])),
                name="people_answer_valid",
            ),
        ),
        EnableOrgRLS("people_classificationassessment"),
        EnableOrgRLS("people_factoranswer"),
    ]
