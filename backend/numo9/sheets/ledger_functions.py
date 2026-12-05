"""The ledger functions of the server formula engine (L-02-T04; spec: sheets-ledger-functions.md).

``GL``, ``GLBAL``, ``TB``, ``GLTAX`` and ``ASSETNBV`` are registered as **server-only**
functions of the formula registry (the browser shows the value the server stored). They read the
ledger through the **ledger scope** of the evaluation — ``ledger_scope(organisation, user)``, a
context the API opens for the person reading or saving the sheet (``recalc.formula_values``
opens a system scope when none is open):

- ``LedgerScope.chart`` — the accounts (``numo9.sheets.ledger.Chart``), loaded once;
- ``LedgerScope.queries`` — balances and movements (``numo9.sheets.ledger.LedgerQueries``, one
  grouped query per book, prefetched before the evaluation — T05);
- ``LedgerScope.remember`` — results of this evaluation, also cached across requests under
  (organisation, function, arguments, book, **ledger version**) (T05); on the first miss the
  accounts every pending formula names are prefetched (``collect_accounts``: one grouped query per
  book). ASSETNBV is memoised only (the register and the CCA pools change without a posting).
- the person's permissions (L-02-T06), checked **before** the cache: GL / GLBAL / TB need
  ``accounting.accounts.view`` and every account visible (``register_visibility`` rules), GLTAX
  ``tax.returns.view``, ASSETNBV ``assets.view`` (accounting) / ``tax.cca.view`` (tax); otherwise
  the value is ``#NOACCESS``. A system scope (internal recalculations) sees everything.

Arguments (spec §2): account text (a number is its text form) — a code, ``"low:high"`` or ``"*"``
(TB); dates as serials or ISO text; book accounting (default, also blank) / tax / both. A code
written in the formula resolves through the cell's stored ``a`` (L-02-T03) first.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import math
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from decimal import Decimal
from typing import Any

from django.core.cache import cache

from .accounts import ACCOUNT_FUNCTIONS, ledger_calls, resolve
from .cells import address
from .formula.evaluator import Arg
from .formula.functions import FunctionSpec, register
from .formula.parser import Empty, Str
from .formula.values import (
    BLANK,
    NA,
    VALUE,
    ErrorValue,
    finite,
    from_json,
    number_to_text,
    to_json,
)
from .ledger import FUNCTION_BOOKS, Chart, ChartAccount, LedgerQueries

NOACCESS = "#NOACCESS"
EXCEL_EPOCH = dt.date(1899, 12, 30)
MAX_SERIAL = (dt.date(9999, 12, 31) - EXCEL_EPOCH).days
MIN_SERIAL = (dt.date(1900, 1, 1) - EXCEL_EPOCH).days
TAX_KINDS = {"gst_hst": ("gst", "hst"), "qst": ("qst",), "pst": ("pst",)}
ACCOUNTS_VIEW = "accounting.accounts.view"
#: Cross-request cache of results; the key holds the ledger version, so this only bounds memory.
CACHE_SECONDS = 60 * 60


class LedgerScope:
    """What the ledger functions of one evaluation read (module docstring)."""

    def __init__(self, organisation: Any, user: Any = None, *, system: bool = False) -> None:
        self.organisation = organisation
        self.user = user
        self.system = system
        self._chart: Chart | None = None
        self._version: str | None = None
        self.queries = LedgerQueries(organisation)
        self.memo: dict[tuple[Any, ...], Any] = {}
        #: The workbook's cells being evaluated: their accounts are prefetched at the first miss.
        self.pending: Mapping[str, Mapping[str, Any]] | None = None
        self.cache_hits = 0
        self._shared: dict[str, Any] | None = None
        self._dirty = False
        self._permissions: frozenset[str] | None = None

    @property
    def chart(self) -> Chart:
        if self._chart is None:
            self._chart = Chart(self.organisation)
        return self._chart

    @property
    def ledger_version(self) -> str:
        """The organisation's ledger version (``numo9.reports.cache.ledger_version``), once."""
        if self._version is None:
            from numo9.reports.cache import ledger_version

            self._version = ledger_version(self.organisation)
        return self._version

    def _cache_key(self) -> str:
        return f"sheets:ledger:{self.organisation.pk}:{self.ledger_version}"

    @staticmethod
    def _digest(key: tuple[Any, ...]) -> str:
        return hashlib.sha256(repr(key).encode()).hexdigest()[:24]

    def remember(
        self, key: tuple[Any, ...], compute: Callable[[], Any], *, shared: bool = True
    ) -> Any:
        """``compute()`` once per evaluation; with ``shared`` also cached across requests under
        the ledger version (T05) — any posting makes a new version, so nothing stale is served.
        The organisation's results at one version are one cache entry, read once and written
        once per evaluation (``flush``). Permission checks happen before (T06): a cached figure
        is the organisation's, never a person's."""
        if key in self.memo:
            return self.memo[key]
        digest = self._digest(key) if shared else ""
        if shared:
            if self._shared is None:
                self._shared = dict(cache.get(self._cache_key()) or {})
            if digest in self._shared:
                self.cache_hits += 1
                self.memo[key] = from_json(self._shared[digest])
                return self.memo[key]
        self.prefetch()
        value = compute()
        self.memo[key] = value
        if shared and self._shared is not None:
            self._shared[digest] = to_json(value)
            self._dirty = True
        return value

    def flush(self) -> None:
        """Write this evaluation's new results to the cache (one entry per ledger version)."""
        if self._dirty and self._shared is not None:
            cache.set(self._cache_key(), self._shared, CACHE_SECONDS)
            self._dirty = False

    def prefetch(self) -> None:
        """Load the lines of every account the pending formulas name, one query per book."""
        if self.pending is None:
            return
        sheets, self.pending = self.pending, None
        for book, ids in collect_accounts(sheets, self.chart).items():
            self.queries.prefetch(book, ids)

    # ---- permissions (L-02-T06) ---------------------------------------------------------------
    @property
    def permissions(self) -> frozenset[str]:
        if self._permissions is None:
            from numo9.rbac.resolver import organisation_permissions

            if self.user is None or not getattr(self.user, "is_authenticated", False):
                self._permissions = frozenset()
            else:
                self._permissions = organisation_permissions(self.user, self.organisation)
        return self._permissions

    def can(self, key: str) -> bool:
        """Whether the person holds permission ``key`` here (a system scope holds every one)."""
        return self.system or key in self.permissions

    def can_see_accounts(self, accounts: list[ChartAccount]) -> bool:
        """Every account visible to the person: ``accounting.accounts.view`` and no registered
        visibility rule hiding one of them (spec §3)."""
        if self.system:
            return True
        if not self.can(ACCOUNTS_VIEW):
            return False
        return all(rule(self, account) for rule in _VISIBILITY for account in accounts)


_SCOPE: ContextVar[LedgerScope | None] = ContextVar("numo9_sheets_ledger_scope", default=None)

#: Rules that hide single accounts from a person: ``rule(scope, account)`` → visible.
VisibilityRule = Callable[[LedgerScope, ChartAccount], bool]
_VISIBILITY: list[VisibilityRule] = []


def register_visibility(rule: VisibilityRule) -> VisibilityRule:
    """Hide accounts from some people (e.g. payroll accounts once payroll permissions exist):
    a ledger function over a hidden account shows ``#NOACCESS``."""
    _VISIBILITY.append(rule)
    return rule


def unregister_visibility(rule: VisibilityRule) -> None:
    if rule in _VISIBILITY:
        _VISIBILITY.remove(rule)


def open_scope(organisation: Any, user: Any = None) -> Token[LedgerScope | None]:
    """Open a scope for the rest of a request (the API's ``LedgerScoped`` views)."""
    return _SCOPE.set(LedgerScope(organisation, user))


def close_scope(token: Token[LedgerScope | None]) -> None:
    _SCOPE.reset(token)


def collect_accounts(sheets: Mapping[str, Mapping[str, Any]], chart: Chart) -> dict[str, set[int]]:
    """``{book: account ids}`` the ledger formulas of ``sheets`` name: text-literal codes,
    ranges and ``"*"``, and the codes in referenced cells (static, before evaluation; a book
    that isn't a text literal prefetches both books)."""
    from .formula.parser import Ref

    names = {name.lower(): name for name in sheets}
    found: dict[str, set[int]] = {}
    for tab, cells in sheets.items():
        for cell in cells.values():
            if not isinstance(cell, dict) or "f" not in cell:
                continue
            for call in ledger_calls(str(cell["f"])):
                if call.name not in ACCOUNT_FUNCTIONS or not call.args:
                    continue
                first = call.args[0]
                text: Any = None
                if isinstance(first, Str):
                    text = first.value
                elif isinstance(first, Ref):
                    other = tab if first.sheet is None else names.get(first.sheet.lower())
                    stored = sheets.get(other or "", {}).get(address(first.row, first.col))
                    text = stored.get("v") if isinstance(stored, dict) else stored
                if isinstance(text, float | int) and not isinstance(text, bool):
                    text = number_to_text(float(text))
                if not isinstance(text, str) or not text.strip():
                    continue
                text = text.strip()
                if text == "*":
                    ids = {a.id for a in chart.accounts}
                elif ":" in text:
                    low, _, high = text.partition(":")
                    ids = {a.id for a in chart.within(low, high)}
                else:
                    refs = cell.get("a") if isinstance(first, Str) else None
                    hit = resolve(text, refs, chart)
                    ids = {hit.id} if hit else set()
                at = 3 if call.name == "GL" else 2
                book_node = call.args[at] if len(call.args) > at else None
                if book_node is None or isinstance(book_node, Empty):
                    books = ["accounting"]
                elif (
                    isinstance(book_node, Str) and book_node.value.strip().lower() in FUNCTION_BOOKS
                ):
                    books = [book_node.value.strip().lower()]
                else:
                    books = ["accounting", "tax"]
                for book in books:
                    found.setdefault(book, set()).update(ids)
    return found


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

    # the register and the CCA pools change without a posting: not cached across requests
    return scope.remember(("ASSETNBV", kind.casefold(), day, book), compute, shared=False)


register(FunctionSpec("GL", 3, 4, _gl, server=True))
register(FunctionSpec("GLBAL", 2, 3, _glbal, server=True))
register(FunctionSpec("TB", 2, 3, _tb, server=True))
register(FunctionSpec("GLTAX", 3, 3, _gltax, server=True))
register(FunctionSpec("ASSETNBV", 2, 3, _assetnbv, server=True))
