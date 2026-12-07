"""Import orchestrator (T-01-T44): run the loaders for real — in dependency order, one
transaction per loader, resumable, idempotent, every record attributed to its source.

``run_import(batch, user=…)``:

1. **refuses** a batch that can't be imported (``ImportRefused``, code + message): not active;
   no dry run yet, or its dry run had rejects (``xero_import.import.dry_run_required`` /
   ``…dry_run_rejects`` — the dry run shows exactly what the import does, so it comes first);
2. moves the batch to ``importing`` and runs each registered loader (``dryrun.LOADERS``, the
   order the dry run used) **in its own transaction** inside one audit batch per loader
   ("Xero import — <loader>"), every event of it carrying ``import_source=xero_import`` and the
   file / row (``loaders.common.attributed``);
3. records each finished loader **in the same transaction** as what it wrote
   (``stats["import"]["done"]``): a worker killed mid-run leaves whole loaders done or not
   started — never half a loader — and the next run (``resume``) carries on with the first one
   not done. Loaders are idempotent anyway (``ExternalRef``: a re-run creates 0, updates 0);
4. ends ``imported`` with each loader's report (``stats["import"]["steps"]``) and the counts,
   then runs the exceptions check (T-01-T47, ``exceptions.check_import``).

A loader that raises is rolled back alone; the batch stays ``importing`` with the error
(``stats["import"]["error"]``) and the next run retries it. ``stop_after`` (tests, the chaos
check) raises ``ImportInterrupted`` right after the named loader committed — as a lost worker
would.
"""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.batch import audit_batch

from .dryrun import ACTIONS, LOADERS, LoaderReport
from .models import BatchStatus, ImportBatch

logger = logging.getLogger("numo9.xero_import")
#: Statuses an import may start or resume from.
STARTABLE = frozenset({BatchStatus.DRY_RUN, BatchStatus.IMPORTING, BatchStatus.IMPORTED})


class ImportRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class ImportInterrupted(Exception):
    """The run stopped after a loader (a lost worker, or ``stop_after``)."""


def check_can_import(batch: ImportBatch) -> None:
    dry = batch.stats.get("dry_run")
    if batch.is_active and not dry:
        raise ImportRefused(
            "xero_import.import.dry_run_required",
            _("Run the dry run first: it shows exactly what the import will do."),
        )
    if not batch.is_active or batch.status not in STARTABLE:
        raise ImportRefused(
            "xero_import.import.status",
            _("This import is %(status)s: it can't be run now.")
            % {"status": batch.get_status_display().lower()},
        )
    if not dry:
        raise ImportRefused(
            "xero_import.import.dry_run_required",
            _("Run the dry run first: it shows exactly what the import will do."),
        )
    if not dry.get("can_import"):
        rejected = int((dry.get("counts") or {}).get("reject", 0))
        raise ImportRefused(
            "xero_import.import.dry_run_rejects",
            _(
                "The dry run rejected %(count)s rows: fix or skip them, run the dry run again, "
                "then import."
            )
            % {"count": rejected},
        )


def _state(batch: ImportBatch) -> dict[str, Any]:
    state = dict(batch.stats.get("import") or {})
    state.setdefault("done", [])
    state.setdefault("steps", {})
    return state


def _save_state(batch: ImportBatch, state: dict[str, Any], **fields: Any) -> None:
    batch.stats = {**batch.stats, "import": state}
    for name, value in fields.items():
        setattr(batch, name, value)
    batch.save(update_fields=["stats", "updated_at", *fields])


def run_import(
    batch: ImportBatch, *, user: Any = None, stop_after: str | None = None
) -> dict[str, Any]:
    check_can_import(batch)
    state = _state(batch)
    if batch.status == BatchStatus.IMPORTED:
        state["done"] = []  # a re-run: every loader again (each one changes nothing)
    state.update({"started_at": state.get("started_at") or timezone.now().isoformat()})
    state.pop("error", None)
    _save_state(batch, state, status=BatchStatus.IMPORTING)
    context: dict[str, Any] = {"user": user, "dry_run": False}
    for loader in sorted(LOADERS.values(), key=lambda item: item.order):
        if loader.name in state["done"]:
            continue  # resumed: this loader committed before the interruption
        try:
            with (
                transaction.atomic(),
                audit_batch(
                    _("Xero import — %(step)s") % {"step": loader.name},
                    organisation=batch.organisation,
                    meta={"import_source": "xero_import", "import_batch": str(batch.public_id)},
                ),
            ):
                report: LoaderReport = loader.run(batch, context)
                state["steps"][loader.name] = asdict(report)
                state["done"] = [*state["done"], loader.name]
                _save_state(batch, state)  # with what the loader wrote: all or nothing
        except Exception as error:
            logger.exception("xero_import.import.loader_failed", extra={"loader": loader.name})
            batch.refresh_from_db()
            state = _state(batch)
            state["error"] = {"loader": loader.name, "detail": str(error)}
            _save_state(batch, state)
            raise
        if stop_after == loader.name:
            raise ImportInterrupted(loader.name)
    reports = [state["steps"][name] for name in state["done"]]
    state["counts"] = {
        action: sum(int(r["counts"].get(action, 0)) for r in reports) for action in ACTIONS
    }
    state["finished_at"] = timezone.now().isoformat()
    _save_state(batch, state, status=BatchStatus.IMPORTED)
    # T-01-T47: the exceptions engine runs for the organisation once the import is in.
    from .exceptions import check_import

    try:
        check_import(batch, user=user)
    except Exception:  # noqa: BLE001 - the import is done; the list can be run again
        logger.exception("xero_import.import.exceptions_failed")
    return state
