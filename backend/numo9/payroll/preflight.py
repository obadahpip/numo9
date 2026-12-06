"""Pre-flight checks of a pay run (N-02-T06) — wizard step 1's checklist (wireframe n02-440).

``run_preflight(run)`` → ``Preflight``: one ``Check`` per problem found and one *passed* check per
rule that found none. Every check has a stable ``code`` (``payroll.preflight.<rule>``), a
``severity``, a person-readable ``message`` and a ``fix_url`` — the screen that fixes it, with
``?return=`` back to the run (the frontend paths; never an API path):

- ``td1_missing`` (check) — an employee without a TD1 on file: the default claim (basic personal
  amount, M-04-T06) is used until it is entered → Tax tab;
- ``sin_missing`` (fix) — an employee without a SIN (slips, ROE, remittances) → Overview;
- ``sin_invalid`` (fix) — a SIN failing the CRA check digit, or a temporary SIN expired on the
  pay date → Overview;
- ``tables_missing`` (fix) — no payroll tables (CRA / Revenu Québec edition of the pay date's tax
  year) are in force on the pay date for a province of the run's lines: the statutory engine
  would leave those lines without deductions (``payroll.calc.no_edition``, N-04-T19) → Payroll
  settings › Tables in use;
- ``contractor`` (fix) — a worker determined a contractor on the pay date (N-11
  ``payroll_treatment``: a reclassification after they were added to the run): the engine
  withholds nothing for them and contractors aren't paid in pay runs (N-11-T06) → the run's grid;
- ``terminated_with_hours`` (fix) — a regular run paying someone terminated before the period
  starts (hours or earnings on the line) → the run's grid;
- ``negative_net`` (fix) — a line with a negative net pay (correction runs may) → the grid;
- ``gl_mapping`` (fix) — each missing GL mapping (``numo9.payroll.glmap.problems``) → Payroll
  settings › GL mapping;
- ``bank_missing`` (check) — paid by direct deposit without bank details (M-04) → Bank tab;
- ``province_change`` (check) — the province of employment changed during the period → Overview.

**fix** blocks the wizard's Next with the reason (``Preflight.blocking``); **check** informs.

**TD1 seam** — ``td1_on_file(worker, pay_date)`` asks the registered ``TD1_LOOKUP``; the payroll
app registers ``numo9.people.td1.has_td1`` (M-04-T04) at start-up (``PayrollConfig.ready``).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Literal
from urllib.parse import quote

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from numo9.people import pii
from numo9.people.models import PayMethod, Worker, WorkerProvinceHistory
from numo9.tenancy.context import org_context

from .models import PayRun, PayRunLine, PayRunType

Severity = Literal["fix", "check", "passed"]
FIX: Severity = "fix"
CHECK: Severity = "check"
PASSED: Severity = "passed"

#: The rules in the checklist's order (blocking rules first, like the wireframe).
RULES: tuple[str, ...] = (
    "td1_missing",
    "sin_missing",
    "sin_invalid",
    "tables_missing",
    "contractor",
    "terminated_with_hours",
    "negative_net",
    "gl_mapping",
    "bank_missing",
    "province_change",
)

# ---- TD1 seam (M-04-T04) -------------------------------------------------------------------

#: ``lookup(worker, pay_date) -> bool`` — the worker has TD1 claim amounts in force on the day.
TD1Lookup = Callable[[Worker, dt.date], bool]


def _no_td1_records(worker: Worker, day: dt.date) -> bool:
    """No TD1 records exist before M-04-T04: nobody has one."""
    return False


TD1_LOOKUP: list[TD1Lookup] = [_no_td1_records]


def register_td1_lookup(lookup: TD1Lookup) -> None:
    """M-04-T04 registers the TD1 record lookup here (it replaces the default)."""
    TD1_LOOKUP[:] = [lookup]


def td1_on_file(worker: Worker, day: dt.date) -> bool:
    return bool(TD1_LOOKUP[0](worker, day))


# ---- result ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Check:
    code: str
    severity: Severity
    message: str
    fix_url: str | None = None
    worker: dict[str, str] | None = None
    params: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Preflight:
    checks: list[Check]

    @property
    def blocking(self) -> list[Check]:
        return [c for c in self.checks if c.severity == FIX]

    @property
    def warnings(self) -> list[Check]:
        return [c for c in self.checks if c.severity == CHECK]

    @property
    def ok(self) -> bool:
        return not self.blocking

    def codes(self, severity: Severity | None = None) -> list[str]:
        return [c.code for c in self.checks if severity is None or c.severity == severity]

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "blocking": len(self.blocking),
            "warnings": len(self.warnings),
            "checks": [c.as_dict() for c in self.checks],
        }


# ---- fix links -----------------------------------------------------------------------------


def run_path(run: PayRun) -> str:
    return f"/o/{run.organisation.public_id}/payroll/runs/{run.public_id}"


def _back(run: PayRun) -> str:
    return "return=" + quote(run_path(run), safe="")


def worker_fix(run: PayRun, worker: Worker, tab: str) -> str:
    """The worker's profile on ``tab``, returning to the run."""
    return (
        f"/o/{run.organisation.public_id}/people/employees/{worker.public_id}"
        f"?tab={tab}&{_back(run)}"
    )


def settings_fix(run: PayRun, section: str) -> str:
    return f"/o/{run.organisation.public_id}/payroll/settings?{_back(run)}#{section}"


def grid_fix(run: PayRun, worker: Worker) -> str:
    return f"{run_path(run)}?step=2&worker={worker.public_id}"


def _who(worker: Worker) -> dict[str, str]:
    return {"id": str(worker.public_id), "name": worker.display_name}


# ---- the rules -----------------------------------------------------------------------------


def _lines(run: PayRun) -> list[PayRunLine]:
    return list(run.lines.select_related("worker").order_by("id"))


def _td1(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    found = []
    for line in lines:
        if not td1_on_file(line.worker, run.pay_date):
            found.append(
                Check(
                    "payroll.preflight.td1_missing",
                    CHECK,
                    _(
                        "%(worker)s has no TD1 on file. The basic personal amounts are used until "
                        "their federal and provincial TD1 are entered."
                    )
                    % {"worker": line.worker.display_name},
                    worker_fix(run, line.worker, "tax"),
                    _who(line.worker),
                )
            )
    return found


def _sin(run: PayRun, lines: list[PayRunLine]) -> tuple[list[Check], list[Check]]:
    from numo9.people.sin import check_number, is_temporary

    missing: list[Check] = []
    invalid: list[Check] = []
    for line in lines:
        worker = line.worker
        if not pii.has_sin(worker):
            missing.append(
                Check(
                    "payroll.preflight.sin_missing",
                    FIX,
                    _("%(worker)s has no SIN. Slips, the ROE and remittances need it.")
                    % {"worker": worker.display_name},
                    worker_fix(run, worker, "overview"),
                    _who(worker),
                )
            )
            continue
        sin = pii.plain_sin(worker)
        try:
            check_number(sin)
        except ValidationError:
            invalid.append(
                Check(
                    "payroll.preflight.sin_invalid",
                    FIX,
                    _("%(worker)s's SIN doesn't pass the CRA check digit. Re-check the number.")
                    % {"worker": worker.display_name},
                    worker_fix(run, worker, "overview"),
                    _who(worker),
                )
            )
            continue
        if is_temporary(sin) and worker.sin_expiry is not None and worker.sin_expiry < run.pay_date:
            invalid.append(
                Check(
                    "payroll.preflight.sin_invalid",
                    FIX,
                    _(
                        "%(worker)s's temporary SIN expired on %(expiry)s. Ask for their new SIN "
                        "or a renewed permit."
                    )
                    % {"worker": worker.display_name, "expiry": worker.sin_expiry.isoformat()},
                    worker_fix(run, worker, "overview"),
                    _who(worker),
                    {"expiry": worker.sin_expiry.isoformat()},
                )
            )
    return missing, invalid


def _tables(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    """One blocking check per province of the lines without an edition in force on the pay date
    (``constants_for`` refuses: none in force, or only last year's)."""
    from .models import PayrollError
    from .statutory.inputs import province_of, run_constants

    if run.run_type == PayRunType.REVERSAL:
        return []  # a reversal negates the original's figures: nothing is calculated
    found: list[Check] = []
    counts: dict[str, int] = {}
    for line in lines:
        province = province_of(run, line)
        counts[province] = counts.get(province, 0) + 1
    for province, employees in sorted(counts.items()):
        try:
            run_constants(run, province)
        except PayrollError:
            found.append(
                Check(
                    "payroll.preflight.tables_missing",
                    FIX,
                    ngettext(
                        "No payroll tables are in force for %(province)s on %(date)s: CPP, EI and "
                        "income tax can't be calculated for %(count)d employee. The Platform Owner "
                        "loads and activates the edition for that date.",
                        "No payroll tables are in force for %(province)s on %(date)s: CPP, EI and "
                        "income tax can't be calculated for %(count)d employees. The Platform "
                        "Owner loads and activates the edition for that date.",
                        employees,
                    )
                    % {
                        "province": province,
                        "date": run.pay_date.isoformat(),
                        "count": employees,
                    },
                    settings_fix(run, "tables-in-use"),
                    None,
                    {"province": province, "date": run.pay_date.isoformat()},
                )
            )
    return found


def _contractor(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    from numo9.people.classification import payroll_treatment

    if run.run_type == PayRunType.REVERSAL:
        return []
    return [
        Check(
            "payroll.preflight.contractor",
            FIX,
            _(
                "%(worker)s is a contractor on %(date)s: no CPP, EI or income tax is withheld "
                "and contractors aren't paid in pay runs. Remove them from this run and pay their "
                "fees through a bill (T4A box 048)."
            )
            % {"worker": line.worker.display_name, "date": run.pay_date.isoformat()},
            grid_fix(run, line.worker),
            _who(line.worker),
            {"date": run.pay_date.isoformat()},
        )
        for line in lines
        if not payroll_treatment(line.worker, run.pay_date).regular_run_allowed
    ]


def _terminated(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    if run.run_type != PayRunType.REGULAR:
        return []  # a termination or correction run pays people after they leave
    found = []
    for line in lines:
        ended = line.worker.termination_date
        if ended is None or ended >= run.period_start:
            continue
        if line.hours or line.gross:
            found.append(
                Check(
                    "payroll.preflight.terminated_with_hours",
                    FIX,
                    _(
                        "%(worker)s was terminated on %(date)s, before this period, but has hours "
                        "or earnings in it. Remove them, or pay them in a termination run."
                    )
                    % {"worker": line.worker.display_name, "date": ended.isoformat()},
                    grid_fix(run, line.worker),
                    _who(line.worker),
                    {"date": ended.isoformat()},
                )
            )
    return found


def _negative(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    if run.run_type in (PayRunType.CORRECTION, PayRunType.REVERSAL):
        return []
    return [
        Check(
            "payroll.preflight.negative_net",
            FIX,
            _("%(worker)s's net pay is negative (%(net)s). Reduce the deductions or add earnings.")
            % {"worker": line.worker.display_name, "net": f"{line.net:.2f}"},
            grid_fix(run, line.worker),
            _who(line.worker),
            {"net": f"{line.net:.2f}"},
        )
        for line in lines
        if line.net < 0
    ]


def _gl(run: PayRun) -> list[Check]:
    from .glmap import problems

    found = []
    for problem in problems(run):
        message = problem.message % problem.params if problem.params else problem.message
        found.append(
            Check(
                "payroll.preflight.gl_mapping",
                FIX,
                str(message),
                settings_fix(run, "gl-mapping"),
                None,
                {"reason": problem.code},
            )
        )
    return found


def _bank(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    return [
        Check(
            "payroll.preflight.bank_missing",
            CHECK,
            _("%(worker)s is paid by direct deposit but has no bank details.")
            % {"worker": line.worker.display_name},
            worker_fix(run, line.worker, "bank"),
            _who(line.worker),
        )
        for line in lines
        if line.worker.pay_method == PayMethod.DIRECT_DEPOSIT and not pii.has_bank(line.worker)
    ]


def _province(run: PayRun, lines: list[PayRunLine]) -> list[Check]:
    found = []
    for line in lines:
        rows = list(
            WorkerProvinceHistory.objects.filter(worker=line.worker).order_by("effective_from")
        )
        for before, after in zip(rows, rows[1:], strict=False):
            if run.period_start < after.effective_from <= run.period_end:
                found.append(
                    Check(
                        "payroll.preflight.province_change",
                        CHECK,
                        _(
                            "%(worker)s's province of employment changed on %(date)s "
                            "(%(before)s → %(after)s). This run uses %(used)s, the province on "
                            "the pay date."
                        )
                        % {
                            "worker": line.worker.display_name,
                            "date": after.effective_from.isoformat(),
                            "before": before.province,
                            "after": after.province,
                            "used": line.province or after.province,
                        },
                        worker_fix(run, line.worker, "overview"),
                        _who(line.worker),
                        {
                            "date": after.effective_from.isoformat(),
                            "before": before.province,
                            "after": after.province,
                        },
                    )
                )
    return found


def _passed(rule: str, employees: int) -> Check:
    messages = {
        "td1_missing": ngettext(
            "TD1 claim amounts are on file (%(count)d employee).",
            "TD1 claim amounts are on file (%(count)d employees).",
            employees,
        ),
        "sin_missing": ngettext(
            "Every employee has a SIN (%(count)d employee).",
            "Every employee has a SIN (%(count)d employees).",
            employees,
        ),
        "sin_invalid": ngettext(
            "SINs pass the CRA check digit (%(count)d employee).",
            "SINs pass the CRA check digit (%(count)d employees).",
            employees,
        ),
        "tables_missing": _("Payroll tables are in force on the pay date for every province."),
        "contractor": _("Everyone in the run is an employee on the pay date."),
        "terminated_with_hours": _("No terminated employee has hours in this period."),
        "negative_net": _("No employee has a negative net pay."),
        "gl_mapping": _("Every account the payroll journal needs is mapped."),
        "bank_missing": _("Everyone paid by direct deposit has bank details."),
        "province_change": _("No province of employment changed during the period."),
    }
    return Check(f"payroll.preflight.{rule}", PASSED, messages[rule] % {"count": employees})


def run_preflight(run: PayRun) -> Preflight:
    """Every check of the run (module docstring), problems first in rule order, then passes."""
    with org_context(run.organisation):
        lines = _lines(run)
        missing, invalid = _sin(run, lines)
        found: dict[str, list[Check]] = {
            "td1_missing": _td1(run, lines),
            "sin_missing": missing,
            "sin_invalid": invalid,
            "tables_missing": _tables(run, lines),
            "contractor": _contractor(run, lines),
            "terminated_with_hours": _terminated(run, lines),
            "negative_net": _negative(run, lines),
            "gl_mapping": _gl(run) if lines else [],
            "bank_missing": _bank(run, lines),
            "province_change": _province(run, lines),
        }
    problems = [c for rule in RULES for c in found[rule] if c.severity == FIX]
    problems += [c for rule in RULES for c in found[rule] if c.severity == CHECK]
    passed = [_passed(rule, len(lines)) for rule in RULES if not found[rule]]
    return Preflight(problems + passed)
