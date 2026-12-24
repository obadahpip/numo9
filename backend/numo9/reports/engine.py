"""Report definition framework (K-01-T02): one engine for every report.

A report is a ``ReportDefinition`` subclass registered in the catalogue (``registry``):

    @register
    class TrialBalanceReport(ReportDefinition):
        id = "trial_balance"            # stable: layouts, notes and favourites point at it
        slug = "trial-balance"          # the URL (/o/<org>/reports/trial-balance)
        name = _("Trial balance")
        category = "financial"
        feature = "accounting.reports.read"
        params = (ParamSpec("as_of", "date"), ParamSpec("book", "choice", "accounting", BOOKS))

        def query(self, organisation, params): ...   # data from the ledger
        def rows(self, data, params): ...            # ReportRow list (sections, rows, text)
        def totals(self, rows, params): ...          # ReportRow list of totals

- **params schema** — ``ParamSpec(name, kind, default, choices)``; ``clean_params(raw)`` checks
  and converts what a request sends (unknown names refused, choices checked, dates parsed) and
  fills the defaults; kinds: ``date``, ``choice``, ``bool``, ``int``, ``text``;
- ``columns(params)`` — the value columns (key and label); one by default;
- ``run(organisation, raw_params)`` → ``ReportResult(definition, params, columns, rows, totals)``:
  ``query`` → ``rows`` → ``totals``, every value a ``Decimal`` or ``None`` per column; then
  ``alerts(organisation, result)`` (K-02-T05): an ``error`` alert is a red banner on the run and
  a ``reports.integrity_failed`` event (S-04 monitoring).

The registry refuses two reports with the same id or slug, finds one by id or slug, and lists
them by category (the report home, K-01-T12). Every registered report is also an entry of the
global search and the command palette (A-09, K-01-T18): its name and ``keywords`` find it, and it
opens the runner (``/o/<org>/reports/<slug>``), gated by its feature key like the API.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, ClassVar

import structlog
from django.utils.functional import Promise
from django.utils.translation import pgettext

PARAM_KINDS = ("date", "choice", "bool", "int", "text")
#: The book value that runs a report in both books, side by side (K-07-T14).
SIDE_BY_SIDE = "side_by_side"
ROW_KINDS = ("section", "row", "total", "text")
log = structlog.get_logger("numo9.reports")


class ReportError(ValueError):
    """A report or its parameters can't be used (``code`` names the problem)."""

    def __init__(self, message: str, *, code: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ParamSpec:
    name: str
    kind: str
    default: Any = None
    choices: tuple[str, ...] = ()
    required: bool = False

    def __post_init__(self) -> None:
        if self.kind not in PARAM_KINDS:
            raise ReportError(f"Unknown parameter kind {self.kind!r}.", code="reports.param.kind")

    def clean(self, value: Any) -> Any:
        if value is None or value == "":
            if self.required:
                raise ReportError(f"{self.name} is required.", code="reports.param.required")
            return self.default
        try:
            if self.kind == "date":
                return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))
            if self.kind == "bool":
                return value if isinstance(value, bool) else str(value).lower() in ("1", "true")
            if self.kind == "int":
                return int(value)
        except (TypeError, ValueError):
            raise ReportError(
                f"{self.name}: {value!r} isn't a valid {self.kind}.", code="reports.param.invalid"
            ) from None
        value = str(value)
        if self.kind == "choice" and value not in self.choices:
            raise ReportError(
                f"{self.name} must be one of {', '.join(self.choices)}.",
                code="reports.param.choice",
            )
        return value

    def as_dict(self) -> dict[str, Any]:
        default = self.default.isoformat() if isinstance(self.default, dt.date) else self.default
        return {
            "name": self.name,
            "kind": self.kind,
            "default": default,
            "choices": list(self.choices),
            "required": self.required,
        }


@dataclass(frozen=True)
class Column:
    key: str
    label: str
    #: How the screen prints the figures: "money" (default), "percent" or "number" (quantities).
    format: str = "money"
    #: False: total rows leave this column empty (a rate, a next payment) instead of $0.00.
    totals: bool = True

    def as_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"key": self.key, "label": self.label}
        if self.format != "money":
            out["format"] = self.format
        if not self.totals:
            out["totals"] = False
        return out


@dataclass
class ReportRow:
    key: str
    label: str
    kind: str = "row"
    values: list[Decimal | None] = field(default_factory=list)
    level: int = 0
    #: What the drill-down (K-01-T05) needs to list the figure's lines, per column.
    drill: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        if self.kind not in ROW_KINDS:
            raise ReportError(f"Unknown row kind {self.kind!r}.", code="reports.row.kind")

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "kind": self.kind,
            "level": self.level,
            "values": [None if v is None else f"{v:.2f}" for v in self.values],
            "drill": None
            if self.drill is None
            else {k: v.isoformat() if isinstance(v, dt.date) else v for k, v in self.drill.items()},
        }


@dataclass(frozen=True)
class ReportResult:
    definition: ReportDefinition
    params: dict[str, Any]
    columns: list[Column]
    rows: list[ReportRow]
    totals: list[ReportRow]
    #: Problems found while running (K-02-T05): ``{"code", "level", "message"}`` — an ``error``
    #: is the red banner on the statement.
    alerts: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "report": self.definition.id,
            "params": {
                k: v.isoformat() if isinstance(v, dt.date) else v for k, v in self.params.items()
            },
            "columns": [c.as_dict() for c in self.columns],
            "rows": [r.as_dict() for r in self.rows],
            "totals": [r.as_dict() for r in self.totals],
            "alerts": list(self.alerts),
        }


class ReportDefinition:
    id: ClassVar[str] = ""
    slug: ClassVar[str] = ""
    name: ClassVar[str | Promise] = ""
    description: ClassVar[str | Promise] = ""
    category: ClassVar[str] = "financial"
    #: The feature key a package needs (U-01) and the permission a person needs (A-03).
    feature: ClassVar[str] = "accounting.reports.read"
    permission: ClassVar[str] = "reports.reports.view"
    params: ClassVar[tuple[ParamSpec, ...]] = ()
    #: Other words people search the report by (K-01-T18): "TB", "income statement"…
    keywords: ClassVar[tuple[str | Promise, ...]] = ()
    #: Reads only the ledger and the chart: its runs may be cached by ledger version (K-07-T13).
    cacheable: ClassVar[bool] = False
    #: Takes ``book=side_by_side`` (K-07-T14, T16): every value column becomes Accounting ·
    #: Adjustments · Tax, from one run per book.
    side_by_side: ClassVar[bool] = False
    #: Figures that don't depend on a book or a basis (stock reports, H-07-T15): the header then
    #: names neither (no "Accounting book", no "Basis: Accrual").
    book_specific: ClassVar[bool] = True

    def clean_params(self, raw: Mapping[str, Any] | None) -> dict[str, Any]:
        raw = dict(raw or {})
        known = {spec.name for spec in self.params}
        unknown = sorted(set(raw) - known)
        if unknown:
            raise ReportError(
                f"Unknown parameter(s): {', '.join(unknown)}.", code="reports.param.unknown"
            )
        return {spec.name: spec.clean(raw.get(spec.name)) for spec in self.params}

    def columns(self, params: dict[str, Any]) -> list[Column]:
        return [Column("amount", str(self.name))]

    def query(self, organisation: Any, params: dict[str, Any]) -> Any:
        raise NotImplementedError

    def rows(self, data: Any, params: dict[str, Any]) -> list[ReportRow]:
        raise NotImplementedError

    def totals(self, rows: Sequence[ReportRow], params: dict[str, Any]) -> list[ReportRow]:
        return []

    def alerts(self, organisation: Any, result: ReportResult) -> list[dict[str, Any]]:
        """Checks on the finished run (K-02-T05 integrity); none by default."""
        return []

    def run(self, organisation: Any, raw: Mapping[str, Any] | None = None) -> ReportResult:
        from numo9.tenancy.context import org_context

        params = self.clean_params(raw)
        if self.side_by_side and params.get("book") == SIDE_BY_SIDE:
            return self._side_by_side(organisation, params)
        with org_context(organisation):
            data = self.query(organisation, params)
            rows = self.rows(data, params)
            totals = self.totals(rows, params)
            result = ReportResult(self, params, self.columns(params), rows, totals)
            alerts = self.alerts(organisation, result)
        for alert in alerts:
            if alert.get("level") == "error":
                log.error(
                    "reports.integrity_failed",
                    report=self.id,
                    organisation=str(getattr(organisation, "public_id", "")),
                    code=alert.get("code"),
                    detail=alert.get("detail"),
                )
        return dataclasses.replace(result, alerts=alerts) if alerts else result

    def _side_by_side(self, organisation: Any, params: dict[str, Any]) -> ReportResult:
        """One run per book merged column by column (ADR-0008 §6): Accounting · Adjustments (tax −
        accounting) · Tax, so each row reconciles by construction."""
        accounting = self.run(organisation, {**params, "book": "accounting"})
        tax = self.run(organisation, {**params, "book": "tax"})
        columns = [
            Column(f"{column.key}:{book}", label, column.format, column.totals)
            for column in accounting.columns
            for book, label in (
                ("accounting", f"{column.label} · {pgettext('book', 'Accounting')}"),
                ("adjustments", f"{column.label} · {pgettext('book', 'Adjustments')}"),
                ("tax", f"{column.label} · {pgettext('book', 'Tax')}"),
            )
        ]
        alerts = [*accounting.alerts, *(a for a in tax.alerts if a not in accounting.alerts)]
        return ReportResult(
            self,
            params,
            columns,
            merge_side_by_side(accounting.rows, tax.rows),
            merge_side_by_side(accounting.totals, tax.totals),
            alerts,
        )

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "slug": self.slug,
            "name": str(self.name),
            "description": str(self.description),
            "category": self.category,
            "feature": self.feature,
            "params": [spec.as_dict() for spec in self.params],
        }


def _three(accounting: Decimal | None, tax: Decimal | None) -> list[Decimal | None]:
    if accounting is None and tax is None:
        return [None, None, None]
    a, t = accounting or Decimal("0.00"), tax or Decimal("0.00")
    return [a, t - a, t]


def merge_side_by_side(
    accounting: Sequence[ReportRow], tax: Sequence[ReportRow]
) -> list[ReportRow]:
    """Rows of the two runs matched by key: the accounting run's order, a row only in the tax book
    after its predecessor there; values Accounting · Adjustments · Tax per column; the drill per
    column in its book (``_side_drill``)."""
    by_key = {row.key: row for row in tax}
    order = [row.key for row in accounting]
    known = set(order)
    previous: str | None = None
    for row in tax:
        if row.key not in known:
            at = order.index(previous) + 1 if previous is not None else 0
            order.insert(at, row.key)
            known.add(row.key)
        previous = row.key
    mine = {row.key: row for row in accounting}
    out = []
    for key in order:
        a, t = mine.get(key), by_key.get(key)
        base = a if a is not None else by_key[key]
        width = max(len(a.values) if a else 0, len(t.values) if t else 0)
        values: list[Decimal | None] = []
        for i in range(width):
            av = a.values[i] if a is not None and i < len(a.values) else None
            tv = t.values[i] if t is not None and i < len(t.values) else None
            values += _three(av, tv)
        out.append(dataclasses.replace(base, values=values, drill=_side_drill(base.drill, width)))
    return out


def _side_drill(drill: dict[str, Any] | None, width: int) -> dict[str, Any] | None:
    """The drill of a merged row: per column, the accounting figure drills into the accounting
    book, the tax figure into the tax book; an adjustment (a difference) has no drill (``None``)."""
    if drill is None:
        return None
    base = drill.get("columns") or [{} for _ in range(width)]
    columns: list[dict[str, Any] | None] = []
    for column in base:
        columns += [{**column, "book": "accounting"}, None, {**column, "book": "tax"}]
    return {**drill, "columns": columns}


class ReportRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, ReportDefinition] = {}
        self._by_slug: dict[str, ReportDefinition] = {}

    def register(self, definition: type[ReportDefinition]) -> type[ReportDefinition]:
        report = definition()
        if not report.id or not report.slug:
            raise ReportError("A report needs an id and a slug.", code="reports.registry.id")
        if report.id in self._by_id:
            raise ReportError(f"Report id {report.id!r} is taken.", code="reports.registry.id")
        if report.slug in self._by_slug:
            raise ReportError(
                f"Report slug {report.slug!r} is taken.", code="reports.registry.slug"
            )
        self._by_id[report.id] = report
        self._by_slug[report.slug] = report
        _register_search(report)
        return definition

    def unregister(self, report_id: str) -> None:
        """Tests only."""
        report = self._by_id.pop(report_id, None)
        if report is not None:
            self._by_slug.pop(report.slug, None)
            from numo9.search.static import unregister_static

            unregister_static(f"reports.{report.id}")

    def get(self, key: str) -> ReportDefinition:
        found = self._by_id.get(key) or self._by_slug.get(key)
        if found is None:
            raise ReportError(f"There's no report {key!r}.", code="reports.unknown")
        return found

    def by_category(self) -> dict[str, list[ReportDefinition]]:
        grouped: dict[str, list[ReportDefinition]] = {}
        for report in sorted(self._by_id.values(), key=lambda r: str(r.name)):
            grouped.setdefault(report.category, []).append(report)
        return grouped

    def __iter__(self) -> Iterator[ReportDefinition]:
        return iter(sorted(self._by_id.values(), key=lambda r: r.id))

    def __contains__(self, key: object) -> bool:
        return key in self._by_id or key in self._by_slug


def _register_search(report: ReportDefinition) -> None:
    """The report as a global-search entry (A-09 static entries, group ``reports``)."""
    from numo9.search.static import REPORTS, StaticEntry, register_static

    register_static(
        StaticEntry(
            f"reports.{report.id}",
            REPORTS,
            report.name,
            f"reports/{report.slug}",
            tuple(report.keywords),
            permission_key=report.permission,
            feature_key=report.feature,
        )
    )


registry = ReportRegistry()
register = registry.register
