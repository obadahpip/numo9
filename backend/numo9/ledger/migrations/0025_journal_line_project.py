"""Journal lines carry a project (J-01-T03): revenue and cost by project for the project P&L.

Designed for the partitioned ``ledger_journalline`` (hash partitions by organisation, C-02-T03) and
the staging check "no lock over 5 s on 1M rows":

- the column is **nullable without a default**: ``ADD COLUMN`` only changes the catalogue — no row
  is rewritten, the ACCESS EXCLUSIVE lock is held for milliseconds on the parent and partitions;
- the foreign key is added in the same step; PostgreSQL validates it with one scan per partition
  that finds only NULLs (no lookups in ``projects_project``). ``NOT VALID`` + ``VALIDATE`` isn't
  available for foreign keys on partitioned tables (PostgreSQL 16);
- the index is **partial** (``project_id IS NOT NULL``): building it scans the lines once under a
  SHARE lock (writes wait, reads don't) and stores no entry, since no existing line has a project.
  ``CREATE INDEX CONCURRENTLY`` isn't possible on a partitioned parent; this follows the contact
  index of 0009.

Reversible: the backward step drops the index, then the column (and its constraint). The 1M-row
timing is the staging performance check of the J-01 card; it was not measured in development.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("contacts", "0020_paymentterm_discount_tax_adjust"),
        ("ledger", "0024_tax_adjustment_category"),
        ("projects", "0001_projects"),
        ("tenancy", "0007_organisation_demo_fields"),
    ]

    operations = [
        migrations.AddField(
            model_name="journalline",
            name="project",
            field=models.ForeignKey(
                blank=True,
                db_index=False,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="journal_lines",
                to="projects.project",
                verbose_name="project",
            ),
        ),
        migrations.AddIndex(
            model_name="journalline",
            index=models.Index(
                condition=models.Q(("project__isnull", False)),
                fields=["organisation", "project", "date"],
                name="ledger_line_project_idx",
            ),
        ),
    ]
