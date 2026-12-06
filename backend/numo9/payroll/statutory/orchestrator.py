"""The run orchestrator (N-04-T19): calculate a whole pay run — in a background job for a large
run — with its constants snapshot (N-01-T04).

``calculate_run(run, user=None, progress=None)`` — what "Calculate" does:

1. a regular draft or calculated run is (re)populated first (``population.populate``: newly
   eligible workers, generated regular pay — N-02-T07), and every line's province is taken again
   on the pay date (``jurisdiction.refresh_provinces``, N-04-T20);
2. ``runs.calculate`` runs the calculators on every line (pay items → employer contributions →
   bases → the statutory engine ``engine.apply_statutory``), sums each line and the run, clears
   ``stale``, stamps who and when, and calls ``progress(done, total)`` every
   ``runs.PROGRESS_CHUNK`` lines; the constants of a province are looked up once per run
   (``inputs.run_constants``), not once per line;
3. inside the same transaction, ``store_snapshot`` (a ``runs.CALCULATED_HOOKS`` hook, so every
   path that calculates a run stores it) writes ``PayRun.constants_snapshot`` — the editions and
   figures the calculation used, per province of the lines.

``start_calculation(run, user)`` starts the A-08 organisation job ``numo9.payroll.calculate_run``
(queue ``reports``; idempotency key = the run and its last change, so a double click starts one
job), which runs ``calculate_run`` reporting progress to the job tray in chunks of
``runs.PROGRESS_CHUNK`` lines, its result link the run. The API calculates a run of up to
``ASYNC_LINES`` employees at once and starts the job for a larger one (202 with the job).

**Snapshot** (JSON, version 1)::

    {"version": 1, "pay_date": "2026-12-11", "tax_year": 2026, "calculated_at": "…",
     "editions": {"ON": {"id": 12, "public_id": "…", "name": "T4127 July 2026",
                         "tax_year": 2026, "effective_from": "2026-07-01", "lines": 41}},
     "constants": {"ON": {…PayrollConstants.as_dict()…}},
     "missing": {"QC": "payroll.edition.none"}, "lines": 42, "calculated": 41}

``missing`` names a province whose lines could not be calculated (no edition in force — the
pre-flight ``payroll.preflight.tables_missing`` blocks such a run before it gets here).
"""

from __future__ import annotations

from typing import Any

from django.utils import timezone

from numo9.payroll.models import PayrollError, PayRun, PayRunLine, PayRunType

from .inputs import province_of, run_constants

SNAPSHOT_VERSION = 1
#: Runs with more lines than this are calculated by the background job (API).
ASYNC_LINES = 100
JOB = "numo9.payroll.calculate_run"


def error_code(error: PayrollError) -> str:
    """The stable code of a ``PayrollError`` (``payroll.edition.none``, ``…constants.tax_year``)."""
    for errors in getattr(error, "error_dict", {}).values():
        for item in errors:
            if item.code:
                return str(item.code)
    return "payroll.edition.none"


def snapshot(run: PayRun, lines: list[PayRunLine]) -> dict[str, Any]:
    """The constants snapshot of a calculation (module docstring)."""
    editions: dict[str, dict[str, Any]] = {}
    constants: dict[str, Any] = {}
    missing: dict[str, str] = {}
    calculated = 0
    for line in lines:
        province = province_of(run, line)
        if province in missing:
            continue
        try:
            found = run_constants(run, province)
        except PayrollError as error:
            missing[province] = error_code(error)
            continue
        calculated += 1
        if province not in editions:
            editions[province] = {
                "id": found.edition_id,
                "public_id": found.edition_public_id,
                "name": found.edition_name,
                "tax_year": found.tax_year,
                "effective_from": found.effective_from.isoformat(),
                "lines": 0,
            }
            constants[province] = found.as_dict()
        editions[province]["lines"] += 1
    return {
        "version": SNAPSHOT_VERSION,
        "pay_date": run.pay_date.isoformat(),
        "tax_year": run.pay_date.year,
        "calculated_at": timezone.now().isoformat(),
        "editions": editions,
        "constants": constants,
        "missing": missing,
        "lines": len(lines),
        "calculated": calculated,
    }


def store_snapshot(run: PayRun, lines: list[PayRunLine]) -> None:
    """``runs.CALCULATED_HOOKS`` hook: the snapshot goes on the run (saved with the transition).
    A reversal run keeps none: it negates the original's figures."""
    if run.run_type == PayRunType.REVERSAL:
        return
    run.constants_snapshot = snapshot(run, lines)


def edition_ids(run: PayRun) -> dict[str, int]:
    """Province → the edition id the run's last calculation used (from the snapshot)."""
    editions = (run.constants_snapshot or {}).get("editions") or {}
    return {province: int(row["id"]) for province, row in editions.items()}


def calculate_run(run: PayRun, user: Any = None, *, progress: Any = None) -> PayRun:
    """(Re)populate a regular run, then calculate every line (module docstring)."""
    from numo9.payroll import runs
    from numo9.payroll.population import populate

    from .jurisdiction import refresh_provinces

    if run.run_type == PayRunType.REGULAR and run.status in runs.EDITABLE:
        populate(run)
    refresh_provinces(run)  # the province on the pay date (N-04-T20)
    return runs.calculate(run, user, progress=progress)


def calculation_key(run: PayRun) -> str:
    """The job's idempotency key: the run and its last change (a new change → a new job)."""
    changed = run.updated_at.isoformat() if run.updated_at else ""
    return f"{run.public_id}:{changed}:{int(run.stale)}"


def start_calculation(run: PayRun, user: Any = None) -> Any:
    """Start the background calculation job (module docstring) — the ``JobRun``."""
    from numo9.jobs.runtime import start_job
    from numo9.payroll.runs import EDITABLE, PayRunRefused, _label
    from numo9.payroll.tasks import calculate_run_job

    if run.status not in EDITABLE:
        from django.utils.translation import gettext as _

        raise PayRunRefused(
            _("%(run)s is %(status)s: only a draft or calculated run can be calculated."),
            code="payroll.run.illegal_transition",
            params={"run": str(run), "status": _label(run.status)},
        )
    return start_job(
        calculate_run_job,
        organisation=run.organisation,
        key=calculation_key(run),
        created_by=user if getattr(user, "is_authenticated", False) else None,
        run_id=str(run.public_id),
    )


def run_job_body(organisation: Any, run_id: str, user: Any = None) -> dict[str, Any]:
    """The job's work: ``calculate_run`` with progress to the job tray; the result names the run
    and its totals."""
    from numo9.jobs.runtime import report_progress, set_result_url
    from numo9.payroll.preflight import run_path

    run = PayRun.objects.get(public_id=run_id, organisation=organisation)
    result = calculate_run(run, user, progress=report_progress)
    set_result_url(run_path(result))
    return {
        "run": str(result.public_id),
        "number": result.number,
        "status": str(result.status),
        "employees": result.lines.count(),
        "gross": f"{result.gross:.2f}",
        "net": f"{result.net:.2f}",
        "editions": {p: row["name"] for p, row in result.constants_snapshot["editions"].items()},
    }
