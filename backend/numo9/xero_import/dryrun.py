"""Dry-run engine (T-01-T29): run every loader, roll everything back, keep the report.

``run_dry_run(batch, user=…)`` opens **one transaction that is always rolled back** and runs the
loaders in dependency order, each inside its own **savepoint** (one per export type): a loader
that fails is rolled back to its savepoint and reported (its rows rejected with the reason) while
the others still run against what the earlier ones wrote — exactly what the import would do,
and nothing of it is kept. Afterwards — outside the rolled-back transaction — the report is
stored on the batch (``stats["dry_run"]``) and the batch moves to ``dry_run``.

**Loaders** register with ``register_loader(name, export_types, order, run)`` (the T-01-T31 …
T43 loaders plug in here): ``run(batch, context)`` writes through the real services and returns
a ``LoaderReport`` — would create / update / skip / reject counts, totals and rejected rows
(file, row, reason). A type without a registered loader is **planned** from its parsed rows: a
rejected row → reject, a skipped row (voided, report totals) → skip, otherwise update when its
source ID already has an ``ExternalRef`` (a re-import) and create when not.

The report also has the **totals** per type (documents, journal debits, bank movements) and the
**projected trial balance**: the TB export's accounts under their mapped Numo9 codes (renumber
decisions followed), debit / credit totals and the difference — the figure the tie-out
(T-01-T45) must bring to 0.00. ``can_import`` is false while any row is rejected.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from .decisions import final_values
from .models import (
    BatchStatus,
    DecisionKind,
    ExportType,
    ExternalRef,
    ImportBatch,
    ImportFile,
    ImportRow,
    MappingDecision,
    RowStatus,
)

logger = logging.getLogger("numo9.xero_import")
ZERO = Decimal("0")
ACTIONS = ("create", "update", "skip", "reject")
#: Rejected rows kept in the stored report per loader (the full list stays in ImportRow).
REJECTS_KEPT = 500


@dataclass
class LoaderReport:
    name: str
    counts: dict[str, int] = field(default_factory=lambda: dict.fromkeys(ACTIONS, 0))
    totals: dict[str, str] = field(default_factory=dict)
    rejects: list[dict[str, Any]] = field(default_factory=list)
    planned: bool = False

    def add(self, action: str, count: int = 1) -> None:
        self.counts[action] = self.counts.get(action, 0) + count

    def reject(self, file: str, row: int | None, reason: str) -> None:
        self.add("reject")
        if len(self.rejects) < REJECTS_KEPT:
            self.rejects.append({"file": file, "row": row, "reason": reason})


Context = dict[str, Any]
LoaderRun = Callable[[ImportBatch, Context], LoaderReport]


@dataclass(frozen=True)
class Loader:
    name: str
    export_types: tuple[str, ...]
    order: int
    run: LoaderRun


LOADERS: dict[str, Loader] = {}

#: The order types are loaded in when they have no loader yet (dependencies first).
PLAN_ORDER: tuple[str, ...] = (
    ExportType.CHART_OF_ACCOUNTS,
    ExportType.TAX_RATES,
    ExportType.CONTACTS,
    ExportType.ITEMS,
    ExportType.TRIAL_BALANCE,
    ExportType.AGED_RECEIVABLES,
    ExportType.AGED_PAYABLES,
    ExportType.SALES_INVOICES,
    ExportType.BILLS,
    ExportType.MANUAL_JOURNALS,
    ExportType.ACCOUNT_TRANSACTIONS,
    ExportType.FIXED_ASSETS,
)

#: Parsed field holding each type's source ID (the ExternalRef key) and the ref's type.
SOURCE_KEYS: dict[str, tuple[str, str]] = {
    ExportType.CHART_OF_ACCOUNTS: ("code", "account"),
    ExportType.CONTACTS: ("contact_id", "contact"),
    ExportType.ITEMS: ("code", "item"),
    ExportType.SALES_INVOICES: ("number", "sales_invoice"),
    ExportType.BILLS: ("number", "bill"),
    ExportType.MANUAL_JOURNALS: ("journal_number", "manual_journal"),
    ExportType.FIXED_ASSETS: ("number", "asset"),
    ExportType.TAX_RATES: ("name", "tax_rate"),
}


def register_loader(name: str, export_types: Iterable[str], order: int, run: LoaderRun) -> Loader:
    loader = Loader(name, tuple(export_types), order, run)
    LOADERS[name] = loader
    return loader


def unregister_loader(name: str) -> None:
    LOADERS.pop(name, None)


# ---- planning a type without a loader ------------------------------------------


def _rows(batch: ImportBatch, export_type: str) -> Iterable[tuple[ImportFile, ImportRow]]:
    for file in ImportFile.objects.filter(
        batch=batch, export_type=export_type, deleted_at__isnull=True
    ):
        for row in (
            ImportRow.objects.filter(batch_id=batch.pk, file=file).order_by("row_no").iterator(2000)
        ):
            yield file, row


def plan_type(batch: ImportBatch, export_type: str) -> LoaderReport:
    report = LoaderReport(export_type, planned=True)
    key, ref_type = SOURCE_KEYS.get(export_type, ("", ""))
    known: set[str] = set()
    if key:
        known = {
            ref.external_id
            for ref in ExternalRef.objects.filter(external_type=ref_type).only("external_id")
        }
    seen: set[str] = set()
    for file, row in _rows(batch, export_type):
        if row.status == RowStatus.REJECTED:
            reason = "; ".join(m.get("message", "") for m in row.messages) or _("Rejected.")
            report.reject(file.name, row.row_no, reason)
            continue
        if row.status == RowStatus.SKIPPED:
            report.add("skip")
            continue
        source = str(row.parsed.get(key, "")).strip().lower() if key else ""
        if source and source in seen:
            continue  # another line of the same document / journal
        if source:
            seen.add(source)
        report.add("update" if source and source in known else "create")
    return report


# ---- totals and the projected trial balance ------------------------------------------


def _decimal(value: Any) -> Decimal:
    try:
        return Decimal(str(value or "0"))
    except ArithmeticError:
        return ZERO


def totals(batch: ImportBatch) -> dict[str, str]:
    sums: dict[str, Decimal] = defaultdict(lambda: ZERO)
    documents: dict[str, Decimal] = {}
    for export_type in (ExportType.SALES_INVOICES, ExportType.BILLS):
        for _file, row in _rows(batch, export_type):
            if row.status in (RowStatus.OK, RowStatus.WARNING):
                documents[f"{export_type}:{row.parsed.get('number')}"] = _decimal(
                    row.parsed.get("total")
                )
    for name, total in documents.items():
        sums[name.split(":", 1)[0]] += total
    for _file, row in _rows(batch, ExportType.MANUAL_JOURNALS):
        amount = _decimal(row.parsed.get("amount"))
        if row.status in (RowStatus.OK, RowStatus.WARNING) and amount > 0:
            sums[ExportType.MANUAL_JOURNALS] += amount
    for _file, row in _rows(batch, ExportType.ACCOUNT_TRANSACTIONS):
        if row.status in (RowStatus.OK, RowStatus.WARNING):
            sums["bank_debits"] += _decimal(row.parsed.get("debit"))
            sums["bank_credits"] += _decimal(row.parsed.get("credit"))
    return {name: format(value, "f") for name, value in sums.items()}


def code_map(batch: ImportBatch) -> dict[str, str]:
    """Xero code → Numo9 code after the account decisions (accepted / changed renumbers)."""
    codes: dict[str, str] = {}
    for decision in MappingDecision.objects.filter(
        batch=batch, kind=DecisionKind.ACCOUNT, deleted_at__isnull=True
    ).exclude(source_key__contains=":"):
        chosen = final_values(decision) or decision.suggestion
        codes[decision.source_key] = str(chosen.get("code") or decision.source_key)
    return codes


def projected_tb(batch: ImportBatch) -> dict[str, Any]:
    codes = code_map(batch)
    lines: dict[str, dict[str, Decimal]] = defaultdict(lambda: {"debit": ZERO, "credit": ZERO})
    names: dict[str, str] = {}
    for _file, row in _rows(batch, ExportType.TRIAL_BALANCE):
        if row.status not in (RowStatus.OK, RowStatus.WARNING):
            continue
        xero = str(row.parsed.get("account_code") or "")
        code = codes.get(xero, xero) or str(row.parsed.get("account", ""))
        names[code] = str(row.parsed.get("account", ""))
        lines[code]["debit"] += _decimal(row.parsed.get("debit"))
        lines[code]["credit"] += _decimal(row.parsed.get("credit"))
    debit = sum((v["debit"] for v in lines.values()), ZERO)
    credit = sum((v["credit"] for v in lines.values()), ZERO)
    return {
        "lines": [
            {
                "code": code,
                "name": names[code],
                "debit": format(v["debit"], "f"),
                "credit": format(v["credit"], "f"),
            }
            for code, v in sorted(lines.items())
        ],
        "debit": format(debit, "f"),
        "credit": format(credit, "f"),
        "difference": format(debit - credit, "f"),
    }


# ---- the run ------------------------------------------


def _steps(batch: ImportBatch, user: Any = None) -> list[tuple[str, Callable[[], LoaderReport]]]:
    present = set(
        ImportFile.objects.filter(batch=batch, deleted_at__isnull=True).values_list(
            "export_type", flat=True
        )
    )
    # The person who runs it: the loaders write as them (approval limits, lock dates for
    # advisers…), exactly as the import will (T-01-T44).
    context: Context = {"dry_run": True, "user": user}
    covered: set[str] = set()
    steps: list[tuple[int, str, Callable[[], LoaderReport]]] = []
    for loader in sorted(LOADERS.values(), key=lambda item: item.order):
        covered |= set(loader.export_types)
        steps.append((loader.order, loader.name, lambda loader=loader: loader.run(batch, context)))  # type: ignore[misc]
    for index, export_type in enumerate(PLAN_ORDER):
        if export_type in present and export_type not in covered:
            steps.append((index * 10, export_type, lambda t=export_type: plan_type(batch, t)))  # type: ignore[misc]
    return [(name, run) for _order, name, run in sorted(steps, key=lambda s: s[0])]


class _RollBack(Exception):
    pass


def run_dry_run(batch: ImportBatch, *, user: Any = None) -> dict[str, Any]:
    reports: list[LoaderReport] = []
    try:
        with transaction.atomic():
            for name, run in _steps(batch, user):
                try:
                    with transaction.atomic():  # one savepoint per type
                        reports.append(run())
                except Exception as error:  # noqa: BLE001 - reported, never kept
                    logger.warning("xero_import.dry_run.loader_failed", extra={"loader": name})
                    failed = LoaderReport(name)
                    failed.reject(
                        "", None, _("This part couldn't be loaded: %(error)s") % {"error": error}
                    )
                    reports.append(failed)
            raise _RollBack
    except _RollBack:
        pass  # everything the loaders wrote is gone
    counts = {action: sum(r.counts.get(action, 0) for r in reports) for action in ACTIONS}
    report = {
        "ran_at": timezone.now().isoformat(),
        "by_type": [asdict(r) for r in reports],
        "counts": counts,
        "totals": totals(batch),
        "projected_tb": projected_tb(batch),
        "can_import": counts["reject"] == 0,
    }
    batch.stats = {**batch.stats, "dry_run": report}
    fields = ["stats", "updated_at"]
    if batch.status in (
        BatchStatus.DRAFT,
        BatchStatus.CHECKED,
        BatchStatus.MAPPED,
        BatchStatus.DRY_RUN,
    ):
        batch.status = BatchStatus.DRY_RUN
        fields.append("status")
    batch.save(update_fields=fields)
    return report
