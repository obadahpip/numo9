"""Migrations board (T-01-T52): the practice's client organisations moving from Xero — each
with its import's stage, the difference with Xero and how ready it is.

``migration_board(user, practice, mine=…)`` → one row per organisation the member reaches
through the practice (``payroll.practice_overview.practice_organisation_ids``: assigned, through
a group, or every client for practice-wide roles — never another organisation) that has an
import and where the member holds ``data.import``: its latest batch (the active one, else the
most recent), the **stage** (the batch status), the conversion date, the **difference** (the
last tie-out's, else the dry run's projected trial balance), the rejects, and **readiness** — the
share of the six milestones met: files read, every decision made, a clean dry run, imported,
difference 0.00, finalised. ``counts`` per stage feed the chips that filter the rows (a count
drills to its batches).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from numo9.rbac.resolver import has_perm
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation, Practice

from .models import BatchStatus, Decision, FileStatus, ImportBatch, ImportFile, MappingDecision
from .permissions import DATA_IMPORT

MILESTONES = ("files", "decisions", "dry_run", "imported", "tied_out", "finalised")


@dataclass
class BoardRow:
    organisation: Organisation
    batch: ImportBatch
    milestones: dict[str, bool]
    difference: str | None
    rejects: int

    @property
    def readiness(self) -> int:
        if self.milestones.get("finalised"):
            return 100
        return round(100 * sum(self.milestones.values()) / len(MILESTONES))

    def as_dict(self) -> dict[str, Any]:
        return {
            "organisation": {
                "id": str(self.organisation.public_id),
                "name": self.organisation.name,
            },
            "batch": str(self.batch.public_id),
            "stage": self.batch.status,
            "conversion_date": self.batch.conversion_date.isoformat(),
            "difference": self.difference,
            "rejects": self.rejects,
            "readiness": self.readiness,
            "milestones": self.milestones,
            "link": f"/o/{self.organisation.public_id}/settings/data/move-to-numo9",
        }


def row_for(organisation: Organisation) -> BoardRow | None:
    with org_context(organisation):
        batch = (
            ImportBatch.objects.active().order_by("-created_at").first()
            or ImportBatch.objects.filter(deleted_at__isnull=True)
            .exclude(status=BatchStatus.UNDONE)
            .order_by("-created_at")
            .first()
        )
        if batch is None:
            return None
        files = ImportFile.objects.filter(batch=batch, deleted_at__isnull=True)
        dry = batch.stats.get("dry_run") or {}
        tie = batch.stats.get("tieout") or {}
        imported = batch.status in (BatchStatus.IMPORTED, BatchStatus.FINALISED)
        difference = tie.get("difference") or (dry.get("projected_tb") or {}).get("difference")
        rejects = int(
            ((batch.stats.get("import") or {}).get("counts") or dry.get("counts") or {}).get(
                "reject", 0
            )
        )
        milestones = {
            "files": files.exists() and not files.exclude(status=FileStatus.PARSED).exists(),
            "decisions": MappingDecision.objects.filter(batch=batch).exists()
            and not MappingDecision.objects.filter(
                batch=batch, decision=Decision.PENDING, deleted_at__isnull=True
            ).exists(),
            "dry_run": bool(dry) and bool(dry.get("can_import")),
            "imported": imported,
            "tied_out": imported and tie.get("difference") == "0.00",
            "finalised": batch.status == BatchStatus.FINALISED,
        }
        return BoardRow(organisation, batch, milestones, difference, rejects)


def migration_board(user: Any, practice: Practice, *, mine: bool = False) -> list[BoardRow]:
    from numo9.payroll.practice_overview import practice_organisation_ids

    ids = practice_organisation_ids(user, practice, mine=mine)
    rows = []
    for organisation in Organisation.objects.filter(pk__in=ids).order_by("name", "pk"):
        if not has_perm(user, organisation, DATA_IMPORT.key):
            continue
        found = row_for(organisation)
        if found is not None:
            rows.append(found)
    return rows


def counts(rows: list[BoardRow]) -> dict[str, int]:
    found = {"all": len(rows)}
    for status in BatchStatus.values:
        found[status] = sum(1 for r in rows if r.batch.status == status)
    return found
