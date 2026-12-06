"""The payroll compliance fixture runner (N-04-T22) — ``manage.py payroll_fixture_runner``.

Runs every scenario file (``tests/fixtures/compliance/payroll/*.json``, N-04-T21) through the
pure statutory engine (``statutory.engine.calculate_line`` with the constants of the edition in
force on the pay date, N-01 ``constants_for``) and compares the result with the expected values,
line by line, to the cent.

A scenario file:

- ``id``, ``title``, ``edition`` (the edition name the expected values were captured under; a
  different edition in force is a failure — the comparison would be meaningless);
- ``source`` — ``pdoc`` / ``rq_webras`` (captured; ``expected`` must hold every line of
  ``expected_lines``), ``pending_pdoc_capture`` (``expected`` must be empty: the scenario is run
  but **not compared**), or ``synthetic`` (hand-computed test scenarios — refused in the
  compliance directory itself);
- ``input`` — ``CalcInput.as_dict()`` output; a TD1 claim given as code ``"1"`` without an
  amount takes the edition's basic personal amount (``resolve_claims``);
- ``expected`` — ``{line: "amount"}`` with lines among the engine's item codes; a line the
  engine doesn't produce counts as 0.00.

Outcomes per scenario: ``pass``, ``fail`` (a cent difference, or another edition in force),
``not_compared`` (pending capture) and ``error`` (invalid file, no edition, engine error).
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from django.conf import settings

from numo9.payroll.constants import PayrollConstants

from .statutory.dto import CalcInput, ClaimInput
from .statutory.engine import OWNED_CODES, calculate_line

DEFAULT_DIR = Path(settings.BASE_DIR) / "tests" / "fixtures" / "compliance" / "payroll"
PENDING = "pending_pdoc_capture"
CAPTURED = frozenset({"pdoc", "rq_webras"})
SYNTHETIC = "synthetic"
LINES = OWNED_CODES - {"income_tax"}

PASSED = "pass"
FAIL = "fail"
NOT_COMPARED = "not_compared"
ERROR = "error"

ConstantsLookup = Callable[[Any, str], PayrollConstants]


class FixtureError(ValueError):
    """An invalid scenario file."""


@dataclass(frozen=True)
class Scenario:
    path: Path
    id: str
    title: str
    source: str
    edition: str
    input: CalcInput
    expected: dict[str, Decimal]
    lines: tuple[str, ...]


@dataclass(frozen=True)
class LineDiff:
    line: str
    expected: Decimal
    actual: Decimal

    @property
    def diff(self) -> Decimal:
        return self.actual - self.expected

    @property
    def ok(self) -> bool:
        return self.diff == 0


@dataclass(frozen=True)
class Outcome:
    id: str
    title: str
    source: str
    status: str
    rows: tuple[LineDiff, ...] = ()
    message: str = ""
    path: Path | None = None


@dataclass
class Report:
    outcomes: list[Outcome] = field(default_factory=list)

    def count(self, status: str) -> int:
        return sum(o.status == status for o in self.outcomes)

    @property
    def failed(self) -> bool:
        return any(o.status in (FAIL, ERROR) for o in self.outcomes)

    @property
    def pending(self) -> bool:
        return any(o.status == NOT_COMPARED for o in self.outcomes)


# ---- loading ------------------------------------------------------------------------------------


def _amount(value: Any, where: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise FixtureError(f"{where}: {value!r} is not an amount") from error
    if not amount.is_finite() or amount != amount.quantize(Decimal("0.01")):
        raise FixtureError(f"{where}: {value!r} is not an amount in cents")
    return amount


def _in_dir(path: Path, directory: Path) -> bool:
    try:
        path.resolve().relative_to(directory.resolve())
    except ValueError:
        return False
    return True


def load_scenario(path: Path) -> Scenario:
    """Read and validate one scenario file (module docstring)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise FixtureError(f"{path.name}: unreadable ({error})") from error
    if not isinstance(data, dict):
        raise FixtureError(f"{path.name}: not a JSON object")
    sid = str(data.get("id") or path.stem)
    source = str(data.get("source", ""))
    expected_raw = data.get("expected") or {}
    if not isinstance(expected_raw, dict):
        raise FixtureError(f"{sid}: expected must be an object")
    lines = tuple(data.get("expected_lines") or expected_raw)
    unknown = sorted(set(lines) - LINES)
    if unknown:
        raise FixtureError(f"{sid}: unknown line(s) {', '.join(unknown)}")
    if source == PENDING:
        if expected_raw:
            raise FixtureError(
                f"{sid}: pending PDOC capture but has expected values — a pending scenario "
                "carries none (docs/payroll/pdoc-capture.md)"
            )
    elif source in CAPTURED or source == SYNTHETIC:
        if source == SYNTHETIC and _in_dir(path, DEFAULT_DIR):
            raise FixtureError(f"{sid}: synthetic scenarios don't belong in the CRA fixture set")
        if not expected_raw:
            raise FixtureError(f"{sid}: source {source} but no expected values")
        missing = sorted(set(lines) - set(expected_raw))
        if missing:
            raise FixtureError(f"{sid}: expected value missing for {', '.join(missing)}")
        if source in CAPTURED:
            capture = data.get("capture") or {}
            for shot in capture.get("screenshots") or []:
                if not (path.parent / shot).is_file():
                    raise FixtureError(f"{sid}: screenshot {shot} missing")
    else:
        raise FixtureError(f"{sid}: unknown source {source!r}")
    expected = {
        line: _amount(value, f"{sid}: expected {line}") for line, value in expected_raw.items()
    }
    unknown = sorted(set(expected) - LINES)
    if unknown:
        raise FixtureError(f"{sid}: unknown line(s) {', '.join(unknown)}")
    try:
        inputs = CalcInput.from_dict(data["input"])
    except (KeyError, TypeError, ValueError, InvalidOperation) as error:
        raise FixtureError(f"{sid}: invalid input ({error})") from error
    return Scenario(
        path=path,
        id=sid,
        title=str(data.get("title", "")),
        source=source,
        edition=str(data.get("edition", "")),
        input=inputs,
        expected=expected,
        lines=lines,
    )


def discover(paths: Sequence[Path | str] = ()) -> list[Path]:
    """The scenario files of ``paths`` (files, or directories read for ``*.json``), sorted;
    the compliance directory when none is given."""
    found: list[Path] = []
    for raw in paths or [DEFAULT_DIR]:
        path = Path(raw)
        if path.is_dir():
            found.extend(sorted(path.glob("*.json")))
        else:
            found.append(path)
    return found


# ---- running ------------------------------------------------------------------------------------


def resolve_claims(inputs: CalcInput, constants: PayrollConstants) -> CalcInput:
    """A provincial TD1 claim given as code ``"1"`` with no amount → the edition's basic personal
    amount (what ``td1.claim_for`` gives a code-1 form). The federal code 1 is the engine's own
    rule (*BPAF* for *NI*)."""
    claim = inputs.td1.provincial
    if claim.code == "1" and claim.tc == 0 and not claim.exempt:
        bpa = constants.provincial_bpa
        filled: ClaimInput = dataclasses.replace(claim, tc=bpa, total=claim.total or bpa)
        return dataclasses.replace(inputs, td1=dataclasses.replace(inputs.td1, provincial=filled))
    return inputs


def actual_lines(result: Any, lines: Iterable[str]) -> dict[str, Decimal]:
    """The engine's amount per line (0.00 when it writes no item of that code)."""
    produced = {code: amount for _kind, code, amount in result.items()}
    return {line: produced.get(line, Decimal("0.00")) for line in lines}


def run_scenario(scenario: Scenario, lookup: ConstantsLookup) -> Outcome:
    def outcome(status: str, rows: tuple[LineDiff, ...] = (), message: str = "") -> Outcome:
        return Outcome(
            scenario.id, scenario.title, scenario.source, status, rows, message, scenario.path
        )

    try:
        constants = lookup(scenario.input.pay_date, scenario.input.province)
        result = calculate_line(resolve_claims(scenario.input, constants), constants)
    except Exception as error:  # noqa: BLE001 — reported per scenario, the run goes on
        messages = getattr(error, "messages", None)
        text = " ".join(str(m) for m in messages) if messages else str(error)
        return outcome(ERROR, message=f"{type(error).__name__}: {text}")
    if scenario.source == PENDING:
        return outcome(NOT_COMPARED, message="pending PDOC capture")
    if scenario.edition and constants.edition_name != scenario.edition:
        return outcome(
            FAIL,
            message=(
                f"captured under {scenario.edition}, but {constants.edition_name} is in force "
                f"on {scenario.input.pay_date.isoformat()}"
            ),
        )
    actual = actual_lines(result, scenario.lines)
    rows = tuple(LineDiff(line, scenario.expected[line], actual[line]) for line in scenario.lines)
    return outcome(PASSED if all(r.ok for r in rows) else FAIL, rows)


def run(paths: Sequence[Path | str] = (), *, lookup: ConstantsLookup | None = None) -> Report:
    """Run every scenario of ``paths`` (module docstring)."""
    if lookup is None:
        from numo9.payroll.constants import constants_for

        lookup = constants_for
    report = Report()
    for path in discover(paths):
        try:
            scenario = load_scenario(path)
        except FixtureError as error:
            report.outcomes.append(Outcome(path.stem, "", "", ERROR, message=str(error), path=path))
            continue
        report.outcomes.append(run_scenario(scenario, lookup))
    return report


# ---- the diff table -----------------------------------------------------------------------------


def _money(value: Decimal) -> str:
    return f"{value:,.2f}"


def render(report: Report, *, verbose: bool = False) -> list[str]:
    """The diff table: per compared scenario, expected vs actual per line (all lines with
    ``verbose`` or when the scenario fails); pending and error scenarios on one line each."""
    out: list[str] = []
    header = f"  {'line':<16}{'expected':>14}{'actual':>14}{'diff':>12}  "
    for o in report.outcomes:
        label = f"{o.id} — {o.title}" if o.title else o.id
        if o.status == NOT_COMPARED:
            out.append(f"[not compared] {label} ({o.message})")
            continue
        if o.status == ERROR:
            out.append(f"[ERROR] {label}: {o.message}")
            continue
        out.append(f"[{'ok' if o.status == PASSED else 'FAIL'}] {label} ({o.source})")
        if o.message:
            out.append(f"  {o.message}")
        if o.rows and (verbose or o.status == FAIL):
            out.append(header.rstrip())
            for r in o.rows:
                out.append(
                    f"  {r.line:<16}{_money(r.expected):>14}{_money(r.actual):>14}"
                    f"{_money(r.diff):>12}  {'ok' if r.ok else 'DIFF'}"
                )
    out.append(
        f"{len(report.outcomes)} scenario(s): {report.count(PASSED)} passed, "
        f"{report.count(FAIL)} failed, {report.count(ERROR)} error(s), "
        f"{report.count(NOT_COMPARED)} not compared (pending PDOC capture)."
    )
    return out
