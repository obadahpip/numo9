"""Worker-classification factor sets (N-11-T02): versioned platform data — set, factor,
Yes / No / Not sure question with weighted indicators."""

from decimal import Decimal

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("people", "0009_worker_assignment"),
    ]

    operations = [
        migrations.CreateModel(
            name="ClassificationFactorSet",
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
                    "code",
                    models.SlugField(default="cra", max_length=40, verbose_name="code"),
                ),
                ("version", models.PositiveSmallIntegerField(verbose_name="version")),
                ("name", models.CharField(max_length=200, verbose_name="name")),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("published", "Published"),
                            ("retired", "Retired"),
                        ],
                        default="draft",
                        max_length=10,
                        verbose_name="status",
                    ),
                ),
                ("effective_from", models.DateField(verbose_name="effective from")),
                (
                    "lean_threshold",
                    models.DecimalField(
                        decimal_places=3,
                        default=Decimal("0.650"),
                        help_text="Share of the points one side needs for a leaning suggestion, e.g. 0.650.",
                        max_digits=4,
                        verbose_name="leaning threshold",
                    ),
                ),
                (
                    "quebec_note",
                    models.TextField(blank=True, verbose_name="Québec note"),
                ),
                (
                    "source",
                    models.CharField(
                        help_text="The guide or ruling the questions follow.",
                        max_length=300,
                        verbose_name="source",
                    ),
                ),
                (
                    "note",
                    models.CharField(blank=True, max_length=500, verbose_name="note"),
                ),
                (
                    "client_confirmed",
                    models.BooleanField(
                        default=False,
                        help_text="Seeded sets stay unconfirmed until the client confirms them.",
                        verbose_name="confirmed by the client",
                    ),
                ),
                (
                    "published_at",
                    models.DateTimeField(blank=True, null=True, verbose_name="published at"),
                ),
            ],
            options={
                "verbose_name": "classification factor set",
                "verbose_name_plural": "classification factor sets",
                "ordering": ("code", "-version"),
                "constraints": [
                    models.UniqueConstraint(
                        fields=("code", "version"), name="people_factor_set_version"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("status__in", ["draft", "published", "retired"])),
                        name="people_factor_set_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("lean_threshold__gt", Decimal("0.5")),
                            ("lean_threshold__lte", Decimal("1")),
                        ),
                        name="people_factor_set_threshold",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("version__gte", 1)),
                        name="people_factor_set_v1",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="Factor",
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
                ("code", models.SlugField(max_length=40, verbose_name="code")),
                ("position", models.PositiveSmallIntegerField(verbose_name="position")),
                ("title", models.CharField(max_length=120, verbose_name="title")),
                ("guidance", models.TextField(verbose_name="guidance")),
                (
                    "quebec_note",
                    models.TextField(blank=True, verbose_name="Québec note"),
                ),
                (
                    "factor_set",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="factors",
                        to="people.classificationfactorset",
                        verbose_name="factor set",
                    ),
                ),
            ],
            options={
                "verbose_name": "classification factor",
                "verbose_name_plural": "classification factors",
                "ordering": ("factor_set", "position"),
            },
        ),
        migrations.CreateModel(
            name="FactorQuestion",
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
                ("code", models.SlugField(max_length=60, verbose_name="code")),
                ("position", models.PositiveSmallIntegerField(verbose_name="position")),
                ("text", models.CharField(max_length=300, verbose_name="question")),
                ("help", models.TextField(blank=True, verbose_name="help")),
                (
                    "weight",
                    models.PositiveSmallIntegerField(
                        default=1,
                        help_text="Multiplies the answer's weight (1–5).",
                        verbose_name="question weight",
                    ),
                ),
                (
                    "yes_indicates",
                    models.CharField(
                        choices=[
                            ("employee", "Employee"),
                            ("contractor", "Contractor"),
                            ("neither", "Neither"),
                        ],
                        max_length=10,
                        verbose_name="Yes indicates",
                    ),
                ),
                (
                    "yes_weight",
                    models.PositiveSmallIntegerField(default=1, verbose_name="Yes weight"),
                ),
                (
                    "yes_rationale",
                    models.CharField(blank=True, max_length=300, verbose_name="Yes rationale"),
                ),
                (
                    "no_indicates",
                    models.CharField(
                        choices=[
                            ("employee", "Employee"),
                            ("contractor", "Contractor"),
                            ("neither", "Neither"),
                        ],
                        max_length=10,
                        verbose_name="No indicates",
                    ),
                ),
                (
                    "no_weight",
                    models.PositiveSmallIntegerField(default=1, verbose_name="No weight"),
                ),
                (
                    "no_rationale",
                    models.CharField(blank=True, max_length=300, verbose_name="No rationale"),
                ),
                (
                    "factor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="questions",
                        to="people.factor",
                        verbose_name="factor",
                    ),
                ),
            ],
            options={
                "verbose_name": "classification question",
                "verbose_name_plural": "classification questions",
                "ordering": ("factor", "position"),
            },
        ),
        migrations.AddConstraint(
            model_name="factor",
            constraint=models.UniqueConstraint(
                fields=("factor_set", "code"), name="people_factor_code"
            ),
        ),
        migrations.AddConstraint(
            model_name="factor",
            constraint=models.UniqueConstraint(
                fields=("factor_set", "position"), name="people_factor_position"
            ),
        ),
        migrations.AddConstraint(
            model_name="factorquestion",
            constraint=models.UniqueConstraint(
                fields=("factor", "code"), name="people_question_code"
            ),
        ),
        migrations.AddConstraint(
            model_name="factorquestion",
            constraint=models.UniqueConstraint(
                fields=("factor", "position"), name="people_question_position"
            ),
        ),
        migrations.AddConstraint(
            model_name="factorquestion",
            constraint=models.CheckConstraint(
                condition=models.Q(("weight__gte", 1), ("weight__lte", 5)),
                name="people_question_weight",
            ),
        ),
        migrations.AddConstraint(
            model_name="factorquestion",
            constraint=models.CheckConstraint(
                condition=models.Q(("no_weight__lte", 5), ("yes_weight__lte", 5)),
                name="people_question_answer_weight",
            ),
        ),
        migrations.AddConstraint(
            model_name="factorquestion",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("yes_indicates__in", ["employee", "contractor", "neither"]),
                    ("no_indicates__in", ["employee", "contractor", "neither"]),
                ),
                name="people_question_indicates_valid",
            ),
        ),
    ]
