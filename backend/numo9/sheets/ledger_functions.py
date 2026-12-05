"""The ledger functions of the server formula engine (L-02-T04; spec: sheets-ledger-functions.md).

``GL``, ``GLBAL``, ``TB``, ``GLTAX`` and ``ASSETNBV`` are registered as **server-only**
functions of the formula registry (the browser shows the value the server stored). They read the
ledger through the **ledger scope** of the evaluation — ``ledger_scope(organisation, user)``, a
context the API opens for the person reading or saving the sheet (``recalc.formula_values``
opens a system scope when none is open):

- ``LedgerScope.chart`` — the accounts (``numo9.sheets.ledger.Chart``), loaded once;
- ``LedgerScope.queries`` — balances and movements (``numo9.sheets.ledger.LedgerQueries``, one
  grouped query per book, prefetched before the evaluation — T05);
- ``LedgerScope.memo`` — results of this evaluation; T05 adds the cache across requests keyed by
  the ledger version, T06 the person's permissions (``#NOACCESS``).

Arguments (spec §2): account text (a number is its text form) — a code, ``"low:high"`` or ``"*"``
(TB); dates as serials or ISO text; book accounting (default, also blank) / tax / both. A code
written in the formula resolves through the cell's stored ``a`` (L-02-T03) first.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Any

from .accounts import resolve
from .formula.evaluator import Arg
from .formula.functions import FunctionSpec, register
from .formula.parser import Str
from .formula.values import BLANK, NA, VALUE, ErrorValue, finite, number_to_text
from .ledger import FUNCTION_BOOKS, Chart, ChartAccount, LedgerQueries

NOACCESS = "#NOACCESS"
EXCEL_EPOCH = dt.date(1899, 12, 30)
MAX_SERIAL = (dt.date(9999, 12, 31) - EXCEL_EPOCH).days
MIN_SERIAL = (dt.date(1900, 1, 1) - EXCEL_EPOCH).days
TAX_KINDS = {"gst_hst": ("gst", "hst"), "qst": ("qst",), "pst": ("pst",)}


class LedgerScope:
    """What the ledger functions of one evaluation read (module docstring)."""

    def __init__(self, organisation: Any, user: Any = None, *, system: bool = False) -> None:
        self.organisation = organisation
        self.user = user
        self.system = system
        self._chart: Chart | None = None
        self.queries = LedgerQueries(organisation)
        self.memo: dict[tuple[Any, ...], Any] = {}

    @property
    def chart(self) -> Chart:
        if self._chart is None:
            self._chart = Chart(self.organisation)
        return self._chart

    def remember(self, key: tuple[Any, ...], compute: Callable[[], Any]) -> Any:
        if key not in self.memo:
            self.memo[key] = compute()
        return self.memo[key]

    # ---- permissions (L-02-T06 fills these in) -----------------------------------------------
    def can_see_accounts(self, accounts: list[ChartAccount]) -> bool:
        return True

    def can(self, key: str) -> bool:
        return True


_SCOPE: ContextVar[LedgerScope | None] = ContextVar("numo9_sheets_ledger_scope", default=None)


@contextmanager
def ledger_scope(organisation: Any, user: Any = None, *, system: bool = False) -> Iterator[Any]:
    """Evaluate ledger functions for ``user`` of ``organisation`` inside the block."""
    token = _SCOPE.set(LedgerScope(organisation, user, system=system))
    try:
        yield _SCOPE.get()
    finally:
        _SCOPE.reset(token)


@contextmanager
def ensure_scope(organisation: Any) -> Iterator[Any]:
    """The open scope, or a system scope of ``organisation`` for internal recalculations."""
    current = _SCOPE.get()
    if current is not None and current.organisation.pk == organisation.pk:
        yield current
        return
    with ledger_scope(organisation, None, system=True) as scope:
        yield scope


def current_scope() -> LedgerScope | None:
    return _SCOPE.get()


# ---- arguments ---------------------------------------------------------------------------------


def text_of(arg: Arg) -> str | ErrorValue:
    value = arg.scalar()
    if isinstance(value, ErrorValue):
        return value
    if value is BLANK:
        return ""
    if isinstance(value, bool):
        return ErrorValue(VALUE)
    if isinstance(value, float):
        return number_to_text(value)
    return str(value)


def date_of(arg: Arg) -> dt.date | ErrorValue:
    value = arg.scalar()
    if isinstance(value, ErrorValue):
        return value
    if isinstance(value, float) and not isinstance(value, bool):
        if not math.isfinite(value) or not MIN_SERIAL <= value <= MAX_SERIAL:
            return ErrorValue(VALUE)
        return EXCEL_EPOCH + dt.timedelta(days=math.floor(value))
    if isinstance(value, str):
        try:
            day = dt.date.fromisoformat(value.strip())
        except ValueError:
            return ErrorValue(VALUE)
        if len(value.strip()) != 10 or day.year < 1900:
            return ErrorValue(VALUE)
        return day
    return ErrorValue(VALUE)


def book_of(args: list[Arg], at: int) -> str | ErrorValue:
    if len(args) <= at or args[at].is_empty:
        return "accounting"
    text = text_of(args[at])
    if isinstance(text, ErrorValue):
        return text
    text = text.strip().lower() or "accounting"
    return text if text in FUNCTION_BOOKS else ErrorValue(VALUE)


def accounts_of(
    arg: Arg, scope: LedgerScope, *, allow_all: bool = False
) -> list[ChartAccount] | ErrorValue:
    text = text_of(arg)
    if isinstance(text, ErrorValue):
        return text
    text = text.strip()
    if not text:
        return ErrorValue(VALUE)
    chart = scope.chart
    if text == "*":
        return list(chart.accounts) if allow_all else ErrorValue(VALUE)
    if ":" in text:
        low, _, high = text.partition(":")
        if not low.strip() or not high.strip():
            return ErrorValue(VALUE)
        return chart.within(low, high)
    refs = None
    if isinstance(arg.node, Str):
        cell = arg.cell
        refs = cell.get("a") if isinstance(cell, dict) else None
    found = resolve(text, refs, chart)
    return [found] if found is not None else ErrorValue(NA)


def money(amount: Decimal) -> Any:
    return finite(float(amount.quantize(Decimal("0.01"))))


def _scope() -> LedgerScope | ErrorValue:
    scope = _SCOPE.get()
    return scope if scope is not None else ErrorValue(NA)


def _first_error(*values: Any) -> ErrorValue | None:
    for value in values:
        if isinstance(value, ErrorValue):
            return value
    return None


# ---- the functions -----------------------------------------------------------------------------


def _ledger_amount(
    args: list[Arg], *, dates: int, allow_all: bool, movement: bool
) -> Any:  # GL / GLBAL / TB
    scope = _scope()
    if isinstance(scope, ErrorValue):
        return scope
    accounts = accounts_of(args[0], scope, allow_all=allow_all)
    if isinstance(accounts, ErrorValue):
        return accounts
    days = [date_of(args[1 + i]) for i in range(dates)]
    book = book_of(args, 1 + dates)
    error = _first_error(*days, book)
    if error is not None:
        return error
    assert isinstance(book, str)  # noqa: S101 — narrowed by _first_error
    picked: list[dt.date] = [d for d in days if isinstance(d, dt.date)]
    if movement and picked[0] > picked[1]:
        return ErrorValue(VALUE)
    if not scope.can_see_accounts(accounts):
        return ErrorValue(NOACCESS)
    ids = tuple(sorted(a.id for a in accounts))
    if movement:
        return scope.remember(
            ("GL", ids, picked[0], picked[1], book),
            lambda: money(scope.queries.movement(book, ids, picked[0], picked[1])),
        )
    return scope.remember(
        ("BAL", ids, picked[0], book),
        lambda: money(scope.queries.balance(book, ids, picked[0])),
    )


def _gl(args: list[Arg]) -> Any:
    return _ledger_amount(args, dates=2, allow_all=False, movement=True)


def _glbal(args: list[Arg]) -> Any:
    return _ledger_amount(args, dates=1, allow_all=False, movement=False)


def _tb(args: list[Arg]) -> Any:
    return _ledger_amount(args, dates=1, allow_all=True, movement=False)


def tax_total(organisation: Any, code: str, start: dt.date, end: dt.date) -> Decimal:
    """Σ tax of the posted tax lines with ``code`` (or of one tax) dated in the range."""
    from django.db.models import Sum

    from numo9.replica import using_replica
    from numo9.tax.models import TaxLine

    rows = TaxLine._base_manager.filter(organisation=organisation, date__gte=start, date__lte=end)
    kinds = TAX_KINDS.get(code.lower())
    rows = rows.filter(kind__in=kinds) if kinds else rows.filter(code__iexact=code)
    with using_replica():
        total = rows.aggregate(total=Sum("tax"))["total"]
    return Decimal(total or 0)


def _gltax(args: list[Arg]) -> Any:
    scope = _scope()
    if isinstance(scope, ErrorValue):
        return scope
    code = text_of(args[0])
    start, end = date_of(args[1]), date_of(args[2])
    error = _first_error(code, start, end)
    if error is not None:
        return error
    assert isinstance(code, str) and isinstance(start, dt.date) and isinstance(end, dt.date)  # noqa: S101
    code = code.strip()
    if not code or start > end:
        return ErrorValue(VALUE)
    if not scope.can("tax.returns.view"):
        return ErrorValue(NOACCESS)
    return scope.remember(
        ("GLTAX", code.lower(), start, end),
        lambda: money(tax_total(scope.organisation, code, start, end)),
    )


def register_nbv(organisation: Any, kind: str, day: dt.date) -> Decimal | None:
    """The register NBV of an asset type (``"*"`` = all) at ``day`` (I-02 continuity)."""
    from numo9.assets.continuity import continuity

    report = continuity(organisation, day, day)
    if kind == "*":
        return report.total.nbv
    for row in report.rows:
        if row.name.strip().casefold() == kind.casefold():
            return row.roll.nbv
    from numo9.assets.models import AssetType

    exists = AssetType._base_manager.filter(
        organisation=organisation, deleted_at__isnull=True, name__iexact=kind
    ).exists()
    return Decimal("0.00") if exists else None


def class_ucc(organisation: Any, kind: str, day: dt.date) -> Decimal | None:
    """The closing UCC of a CCA class (or of an asset type's default class; ``"*"`` = every
    class) for the last tax year that ended on or before ``day``."""
    import re

    from numo9.assets.cca_claims import year_dates
    from numo9.assets.cca_models import CCAPool
    from numo9.assets.models import AssetType

    text = re.sub(r"^class\s+", "", kind.strip(), flags=re.IGNORECASE)
    if text != "*" and not re.match(r"^[0-9]{1,2}(\.[0-9]{1,2})?$", text):
        found = (
            AssetType._base_manager.filter(
                organisation=organisation, deleted_at__isnull=True, name__iexact=kind.strip()
            )
            .values_list("default_cca_class_no", flat=True)
            .first()
        )
        if not found:
            return None
        text = found
    pools = CCAPool._base_manager.filter(organisation=organisation, deleted_at__isnull=True)
    if text != "*":
        pools = pools.filter(class_no=text)
    years = sorted({p.tax_year for p in pools}, reverse=True)
    for year in years:
        if year_dates(organisation, year)[1] <= day:
            return sum((p.closing_ucc for p in pools if p.tax_year == year), Decimal("0.00"))
    return None


def _assetnbv(args: list[Arg]) -> Any:
    scope = _scope()
    if isinstance(scope, ErrorValue):
        return scope
    kind = text_of(args[0])
    day = date_of(args[1])
    book = book_of(args, 2)
    error = _first_error(kind, day, book)
    if error is not None:
        return error
    assert isinstance(kind, str) and isinstance(day, dt.date)  # noqa: S101
    kind = kind.strip()
    if not kind or book == "both":
        return ErrorValue(VALUE)
    if not scope.can("assets.view" if book == "accounting" else "tax.cca.view"):
        return ErrorValue(NOACCESS)

    def compute() -> Any:
        found = (register_nbv if book == "accounting" else class_ucc)(scope.organisation, kind, day)
        return ErrorValue(NA) if found is None else money(found)

    return scope.remember(("ASSETNBV", kind.casefold(), day, book), compute)


register(FunctionSpec("GL", 3, 4, _gl, server=True))
register(FunctionSpec("GLBAL", 2, 3, _glbal, server=True))
register(FunctionSpec("TB", 2, 3, _tb, server=True))
register(FunctionSpec("GLTAX", 3, 3, _gltax, server=True))
register(FunctionSpec("ASSETNBV", 2, 3, _assetnbv, server=True))
