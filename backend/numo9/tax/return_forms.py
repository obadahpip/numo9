"""Return forms as data (G-04-T01): each edition of a sales-tax return form and its lines,
from ``data/return_forms_ca.json`` — the CRA GST34 (GST/HST, RT registrations) and Revenu
Québec's FPZ-500 (QST part, QST registrations). The QST line set and its assumptions are
``docs/specs/qst-return-line-mapping.md``.

**Formulas** — a ``total`` line's ``formula`` refers to other lines as ``{line}`` and combines
them with ``+ - *``, parentheses, decimal numbers, ``max(a, b, …)`` and ``min(a, b, …)``:
``{205} - {208}``, ``max(0, -{213})``. ``parse`` turns one into a small tree (no ``eval``);
``references`` lists the lines it reads.

**Validation** — ``validate_form(definition)`` checks one edition of the file before it is
stored: unique line numbers, an ``amount`` line names its calculator (``source``), a ``total``
line has a formula that parses and only reads lines of the same edition, and the formulas have
no cycle. ``seed_return_forms`` refuses a file that fails.

**Seed** — ``seed_return_forms(apps)`` inserts the editions missing from the table (matched on
form code and first day). An edition already stored keeps its row; its end date and
``confirmed`` flag follow the file (ending an edition is how a new one takes over), and while it
is **unconfirmed** its lines are replaced from the file — a correction before the client's
sign-off is a data change. Once confirmed, its lines are frozen (filed returns use them): a
change is a new edition. It runs after every ``migrate`` (``post_migrate``, like the CCA
classes) and from ``manage.py seed_return_forms``.

**Use** — ``form_for(registration_type, day)``: the edition in force on ``day`` (a period's last
day); ``form_for_period(period)`` for a filing period. ``evaluate(form, values)`` → every line's
figure in form order: ``amount`` and ``entry`` lines from ``values`` (0 when absent), totals by
their formulas in dependency order. ``definitions(form)`` — the lines with their labels in the
active language, for the worksheet.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any

SEED_PATH = Path(__file__).parent / "data" / "return_forms_ca.json"
ZERO = Decimal("0.00")
KINDS = ("amount", "entry", "total")
FUNCTIONS = ("max", "min")
_TOKEN = re.compile(
    r"\s*(?:(?P<ref>\{[0-9A-Za-z]+\})|(?P<num>\d+(?:\.\d+)?)|(?P<name>[a-z]+)|(?P<op>[-+*(),]))"
)


class FormulaError(ValueError):
    """A formula that doesn't parse."""


class FormDefinitionError(ValueError):
    """An edition of the return-forms file that can't be stored (the problems listed)."""

    def __init__(self, code: str, problems: Sequence[str]) -> None:
        self.problems = list(problems)
        super().__init__(f"{code}: " + "; ".join(self.problems))


# ---- formulas -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Node:
    op: str  # "num", "ref", "neg", "+", "-", "*", "max", "min"
    args: tuple[Any, ...] = ()


def _tokens(formula: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    pos = 0
    text = formula.rstrip()
    while pos < len(text):
        match = _TOKEN.match(text, pos)
        if match is None or match.end() == pos:
            raise FormulaError(f"Unexpected text at {pos + 1} in {formula!r}.")
        kind = match.lastgroup or ""
        out.append((kind, match.group(kind)))
        pos = match.end()
    return out


class _Parser:
    def __init__(self, formula: str) -> None:
        self.formula = formula
        self.tokens = _tokens(formula)
        self.pos = 0

    def peek(self) -> tuple[str, str] | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def take(self, value: str | None = None) -> tuple[str, str]:
        token = self.peek()
        if token is None or (value is not None and token[1] != value):
            raise FormulaError(f"Expected {value or 'a value'} in {self.formula!r}.")
        self.pos += 1
        return token

    def parse(self) -> Node:
        if not self.tokens:
            raise FormulaError("Empty formula.")
        node = self.expression()
        if self.peek() is not None:
            raise FormulaError(f"Unexpected {self.peek()[1]!r} in {self.formula!r}.")  # type: ignore[index]
        return node

    def expression(self) -> Node:
        node = self.term()
        while (token := self.peek()) is not None and token[1] in "+-":
            self.pos += 1
            node = Node(token[1], (node, self.term()))
        return node

    def term(self) -> Node:
        node = self.unary()
        while (token := self.peek()) is not None and token[1] == "*":
            self.pos += 1
            node = Node("*", (node, self.unary()))
        return node

    def unary(self) -> Node:
        token = self.peek()
        if token is not None and token[1] in "+-":
            self.pos += 1
            inner = self.unary()
            return Node("neg", (inner,)) if token[1] == "-" else inner
        return self.atom()

    def atom(self) -> Node:
        kind, value = self.take()
        if kind == "ref":
            return Node("ref", (value[1:-1],))
        if kind == "num":
            return Node("num", (Decimal(value),))
        if kind == "name":
            if value not in FUNCTIONS:
                raise FormulaError(f"Unknown function {value!r} in {self.formula!r}.")
            self.take("(")
            args = [self.expression()]
            while self.peek() == ("op", ","):
                self.pos += 1
                args.append(self.expression())
            self.take(")")
            return Node(value, tuple(args))
        if value == "(":
            node = self.expression()
            self.take(")")
            return node
        raise FormulaError(f"Unexpected {value!r} in {self.formula!r}.")


@cache
def parse(formula: str) -> Node:
    """The formula's tree (``FormulaError`` when it doesn't parse)."""
    return _Parser(formula).parse()


def references(formula: str) -> set[str]:
    """The lines a formula reads."""
    found: set[str] = set()

    def walk(node: Node) -> None:
        if node.op == "ref":
            found.add(node.args[0])
        elif node.op != "num":
            for arg in node.args:
                walk(arg)

    walk(parse(formula))
    return found


def compute(formula: str, values: Mapping[str, Decimal]) -> Decimal:
    """The formula over ``values`` (a missing line reads 0)."""

    def run(node: Node) -> Decimal:
        if node.op == "num":
            return Decimal(node.args[0])
        if node.op == "ref":
            return Decimal(values.get(node.args[0], ZERO))
        if node.op == "neg":
            return -run(node.args[0])
        args = [run(a) for a in node.args]
        if node.op == "+":
            return args[0] + args[1]
        if node.op == "-":
            return args[0] - args[1]
        if node.op == "*":
            return args[0] * args[1]
        return max(args) if node.op == "max" else min(args)

    return run(parse(formula)).quantize(Decimal("0.01"))


# ---- validation ---------------------------------------------------------------------------------


def _order(lines: Sequence[Mapping[str, Any]]) -> list[str]:
    """The total lines in an order where each comes after the lines it reads (``ValueError``
    naming the lines of a cycle)."""
    formulas = {str(r["line"]): str(r["formula"]) for r in lines if r["kind"] == "total"}
    needs = {line: references(f) & set(formulas) for line, f in formulas.items()}
    done: list[str] = []
    while needs:
        ready = sorted(line for line, deps in needs.items() if not deps - set(done))
        if not ready:
            raise ValueError("Formulas form a cycle: " + ", ".join(sorted(needs)))
        for line in ready:
            done.append(line)
            del needs[line]
    return done


def validate_form(definition: Mapping[str, Any]) -> None:
    """Refuse an edition of the file that can't be stored (module docstring)."""
    code = str(definition.get("code") or "?")
    problems: list[str] = []
    for key in ("code", "registration_type", "authority", "edition", "effective_from"):
        if not definition.get(key):
            problems.append(f"missing {key}")
    lines = list(definition.get("lines") or [])
    if not lines:
        problems.append("no lines")
    seen: set[str] = set()
    for row in lines:
        line = str(row.get("line") or "")
        kind = row.get("kind")
        if not line:
            problems.append("a line without a number")
            continue
        if line in seen:
            problems.append(f"line {line} twice")
        seen.add(line)
        if kind not in KINDS:
            problems.append(f"line {line}: unknown kind {kind!r}")
        if not row.get("label_en") or not row.get("label_fr"):
            problems.append(f"line {line}: English and French labels are required")
        if kind == "amount" and not row.get("source"):
            problems.append(f"line {line}: an amount line names its calculator (source)")
        if kind == "total":
            try:
                refs = references(str(row.get("formula") or ""))
            except FormulaError as error:
                problems.append(f"line {line}: {error}")
                continue
            if line in refs:
                problems.append(f"line {line}: reads itself")
    for row in lines:
        if row.get("kind") == "total":
            try:
                unknown = references(str(row.get("formula") or "")) - seen
            except FormulaError:
                continue
            if unknown:
                problems.append(
                    f"line {row.get('line')}: unknown line(s) {', '.join(sorted(unknown))}"
                )
    if not problems:
        try:
            _order(lines)
        except ValueError as error:
            problems.append(str(error))
    start, end = definition.get("effective_from"), definition.get("effective_to")
    if start and end and str(end) < str(start):
        problems.append("effective_to before effective_from")
    if problems:
        raise FormDefinitionError(code, problems)


# ---- seed ---------------------------------------------------------------------------------------


@cache
def load_seed() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return data


def _day(value: str | None) -> dt.date | None:
    return dt.date.fromisoformat(value) if value else None


def _line_rows(model: Any, form: Any, lines: Sequence[Mapping[str, Any]]) -> list[Any]:
    return [
        model(
            form=form,
            line=str(row["line"]),
            position=index,
            kind=row["kind"],
            source=row.get("source") or "",
            formula=row.get("formula") or "",
            accepts_entry=bool(row.get("entry")),
            drill=bool(row.get("drill")),
            label_en=row["label_en"],
            label_fr=row["label_fr"],
        )
        for index, row in enumerate(lines, start=1)
    ]


def _line_values(row: Any) -> tuple[Any, ...]:
    return (
        row.line,
        row.position,
        row.kind,
        row.source,
        row.formula,
        row.accepts_entry,
        row.drill,
        row.label_en,
        row.label_fr,
    )


def _sync(found: Any, definition: Mapping[str, Any], line_model: Any) -> None:
    """A stored edition follows the file: its end date always; ``confirmed`` and its lines
    while it is unconfirmed (a confirmed edition stays confirmed and keeps its lines)."""
    end = _day(definition.get("effective_to"))
    if found.confirmed:
        if found.effective_to != end:
            found.effective_to = end
            found.save(update_fields=["effective_to"])
        return
    confirmed = bool(definition.get("confirmed"))
    if (found.effective_to, found.confirmed) != (end, confirmed):
        found.effective_to, found.confirmed = end, confirmed
        found.save(update_fields=["effective_to", "confirmed"])
    wanted = _line_rows(line_model, found, definition["lines"])
    stored = list(line_model.objects.filter(form=found).order_by("position"))
    if [_line_values(r) for r in stored] != [_line_values(r) for r in wanted]:
        line_model.objects.filter(form=found).delete()
        line_model.objects.bulk_create(wanted)


def seed_return_forms(apps: Any = None, data: Mapping[str, Any] | None = None) -> int:
    """Store the file's editions (module docstring); returns how many editions were added.

    ``apps`` — an app registry (the historical one in ``post_migrate``); ``data`` — the file's
    content (default: ``data/return_forms_ca.json``)."""
    if apps is None:
        from django.apps import apps as global_apps

        apps = global_apps
    form_model = apps.get_model("tax", "ReturnForm")
    line_model = apps.get_model("tax", "ReturnLine")
    forms = list((data or load_seed())["forms"])
    for definition in forms:
        validate_form(definition)
    existing = {(f.code, f.effective_from): f for f in form_model.objects.all()}
    added = 0
    # Stored editions first: ending one lets the edition that replaces it be inserted.
    for definition in forms:
        found = existing.get((definition["code"], _day(definition["effective_from"])))
        if found is not None:
            _sync(found, definition, line_model)
    for definition in forms:
        start = _day(definition["effective_from"])
        if (definition["code"], start) in existing:
            continue
        form = form_model.objects.create(
            code=definition["code"],
            registration_type=definition["registration_type"],
            authority=definition["authority"],
            edition=definition["edition"],
            title_en=definition["title_en"],
            title_fr=definition["title_fr"],
            effective_from=start,
            effective_to=_day(definition.get("effective_to")),
            confirmed=bool(definition.get("confirmed")),
        )
        line_model.objects.bulk_create(_line_rows(line_model, form, definition["lines"]))
        added += 1
    return added


# ---- use ----------------------------------------------------------------------------------------


def form_for(registration_type: str, day: dt.date) -> Any:
    """The form edition a ``registration_type`` return uses for a period ending ``day`` (None
    when no edition is in force)."""
    from .models import ReturnForm

    return ReturnForm.objects.on(day).filter(registration_type=registration_type).first()


def form_for_period(period: Any) -> Any:
    """The form edition of a filing period's return: by its registration's type, on its end."""
    return form_for(period.registration.type, period.end)


def evaluate(form: Any, values: Mapping[str, Any]) -> dict[str, Decimal]:
    """Every line's figure, in form order (module docstring)."""
    lines = list(form.lines.order_by("position"))
    out: dict[str, Decimal] = {}
    for row in lines:
        if row.kind != "total":
            out[row.line] = Decimal(str(values.get(row.line) or "0")).quantize(Decimal("0.01"))
    rows = [{"line": r.line, "kind": r.kind, "formula": r.formula} for r in lines]
    formulas = {r.line: r.formula for r in lines if r.kind == "total"}
    for line in _order(rows):
        out[line] = compute(formulas[line], out)
    return {row.line: out[row.line] for row in lines}


def definitions(form: Any) -> list[dict[str, Any]]:
    """The edition's lines for the worksheet, labels in the active language."""
    return [
        {
            "line": row.line,
            "label": row.label,
            "kind": row.kind,
            "source": row.source,
            "formula": row.formula,
            "accepts_entry": row.accepts_entry,
            "drill": row.drill,
        }
        for row in form.lines.order_by("position")
    ]
