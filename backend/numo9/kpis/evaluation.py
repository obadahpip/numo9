"""KPI evaluation service (H-13-T06): the KPIs of a group for a period, a compare period and a
trend, with n/a reasons, cached per period.

``evaluate_period(organisation, group, start, end)`` → one period's KPIs (cached): for each active
``KpiDefinition`` of the group, in order —

1. the formula that applies to the organisation on the **period's last day**
   (``formulas.services.resolve``: organisation → practices → platform; approved only); none →
   n/a ``kpis.no_formula``;
2. every formula variable must be bound to a data source (``bindings``) — a client formula with a
   new input and no binding is n/a ``kpis.unbound_input`` (a catalogue task, never free SQL);
3. the sources are resolved once per period (``sources.SourceContext``); a source without a value
   makes the KPI n/a with the source's reason, sentence and action (``kpis.fixed_costs_unmapped`` →
   ``map_costs``);
4. the safe evaluator runs (``formulas.services.evaluate_version``); a division by zero is n/a
   ``kpis.no_data`` when every input is 0 (a period with no data), otherwise
   ``kpis.division_by_zero`` naming the inputs that are 0 (0 ÷ 0, the evaluator's
   ``formulas.domain``, counts as a division by zero when an input is 0); any other refusal (a
   domain error, an input outside the formula's declared range) is n/a ``kpis.not_defined`` with
   the registry's sentence. Never 0 or ∞ in place of n/a;
5. the value is rounded half-up to the KPI's decimals (``value``); ``exact`` keeps every digit for
   the change against the compare period.

Each KPI carries its **explanation** (EXTRA X6): formula key, version, expression, source note and
default flag, and the inputs (symbol, data source, label, unit, value, link to the report behind).

**Cache** (``TIMEOUT``): a period's body is stored under (organisation, group, dates, book,
language, **data version**). The data version is read from the database on every call — the
ledger version (``reports.cache.ledger_version``: postings, reversals, chart, settings), the last
stock movement and sales fact ids, the sales-facts and snapshot states, the cost-account mapping,
the KPI definitions and the ``kpi.*`` formulas — so a posting, a movement, a rebuilt fact, a new
mapping or an approved client formula serves fresh figures at once; thresholds are applied after
the cache (they colour, they don't change values).

``evaluate(organisation, group, period, compare=None, trend=0)`` → the grid: per KPI the period's
value, the compare period's value, the **change** (exact difference rounded to the KPI's decimals;
percentage points for % KPIs; null when either side is n/a, with the compare reason), the
organisation's **threshold** and status (``on_target`` / ``watch`` / ``alert``) and, with
``trend`` > 0, the values of the last ``trend`` periods of the same length ending with the period
(``reports.parameters.comparison_ranges`` "previous").
"""

from __future__ import annotations

import datetime as dt
import hashlib
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.core.cache import cache
from django.db.models import Count, Max
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from numo9.formulas.evaluator import FormulaError
from numo9.reports.parameters import DateRange, comparison_ranges
from numo9.tenancy.context import org_context

from .models import KpiDefinition, KpiThreshold
from .registry import get_group
from .sources import SourceContext, get_source, pnl_batch, snapshot_batch

TIMEOUT = 60 * 60
MAX_TREND = 12


@dataclass(frozen=True)
class Period:
    start: dt.date
    end: dt.date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def as_dict(self) -> dict[str, str]:
        return {"from": self.start.isoformat(), "to": self.end.isoformat()}


def quantum(decimals: int) -> Decimal:
    return Decimal(1).scaleb(-decimals)


def rounded(value: Decimal | None, decimals: int) -> Decimal | None:
    return None if value is None else value.quantize(quantum(decimals), rounding=ROUND_HALF_UP)


def text(value: Decimal | None) -> str | None:
    return None if value is None else format(value, "f")


def definitions(group: str) -> list[KpiDefinition]:
    get_group(group)
    return list(KpiDefinition.objects.filter(group=group, active=True).order_by("position", "key"))


# ---- data version --------------------------------------------------------------------------------


#: Extra parts of the data version contributed by KPI groups (``fn(organisation) -> value``): what
#: a group's sources read besides the ledger and the figures above (FN-05: loan schedule versions).
VERSION_PARTS: list[Any] = []


def data_version(organisation: Any) -> str:
    """Everything a KPI value depends on (module docstring), as one string."""
    from numo9.formulas.models import Formula
    from numo9.inventory.analytics_models import SalesFactState, SalesItemFact, SnapshotState
    from numo9.inventory.models import StockMovement
    from numo9.reports.cache import ledger_version

    from .models import KpiCostAccount

    org = organisation.pk
    with org_context(organisation):
        parts: list[Any] = [ledger_version(organisation)]
        parts.append(
            StockMovement._base_manager.filter(organisation_id=org).aggregate(m=Max("pk"))["m"]
        )
        parts.append(
            SalesItemFact._base_manager.filter(organisation_id=org).aggregate(m=Max("id"))["m"]
        )
        parts.extend(
            SalesFactState._base_manager.filter(organisation_id=org)
            .values_list("built_at", "updated_at")
            .first()
            or ()
        )
        parts.extend(
            SnapshotState._base_manager.filter(organisation_id=org)
            .values_list("dirty_from", "first_date", "last_date")
            .first()
            or ()
        )
        mapping = KpiCostAccount._base_manager.filter(organisation_id=org).aggregate(
            n=Count("pk"), m=Max("updated_at")
        )
        parts.extend((mapping["n"], mapping["m"]))
    parts.append(KpiDefinition.objects.aggregate(m=Max("updated_at"))["m"])
    formulas = Formula.objects.filter(key__startswith="kpi.").aggregate(
        n=Count("pk"), m=Max("updated_at")
    )
    parts.extend((formulas["n"], formulas["m"]))
    parts.extend(part(organisation) for part in VERSION_PARTS)
    raw = "|".join("" if p is None else str(p) for p in parts)
    return hashlib.sha256(raw.encode()).hexdigest()[:24]


# ---- one period ----------------------------------------------------------------------------------


def _na(reason: str, message: str, action: str | None = None) -> dict[str, Any]:
    return {"value": None, "exact": None, "reason": reason, "message": message, "action": action}


def _formula_ref(formula: Any) -> dict[str, Any]:
    from numo9.formulas.services import version_ref

    return {
        **version_ref(formula),
        "expression": formula.expression,
        "name": formula.name,
        "source_note": formula.source_note,
        "output_unit": formula.output_unit,
    }


def _resolve(definition: KpiDefinition, ctx: SourceContext) -> Any:
    """``formulas.services.resolve`` for the period's last day, memoised per evaluation: the
    answer only changes at an approved version's ``effective_from``, so periods whose last days
    fall between the same two effective dates share one resolution."""
    from numo9.formulas.models import Formula
    from numo9.formulas.services import resolve

    if "formula_dates" not in ctx.shared:
        dates: dict[str, list[dt.date]] = {}
        keys = list(KpiDefinition.objects.values_list("formula_key", flat=True))
        for key, day in Formula.objects.filter(key__in=keys, status="approved").values_list(
            "key", "effective_from"
        ):
            dates.setdefault(key, []).append(day)
        ctx.shared["formula_dates"] = dates
    known: list[dt.date] = ctx.shared["formula_dates"].get(definition.formula_key, [])
    bucket = max((d for d in known if d <= ctx.end), default=None)
    memo = ctx.shared.setdefault("resolved", {})
    token = (definition.formula_key, bucket)
    if token not in memo:
        memo[token] = resolve(definition.formula_key, organisation=ctx.organisation, on=ctx.end)
    return memo[token]


def _kpi(definition: KpiDefinition, ctx: SourceContext) -> dict[str, Any]:
    from numo9.formulas.services import evaluate_version

    formula = _resolve(definition, ctx)
    if formula is None:
        return {
            **_na("kpis.no_formula", _("No approved formula applies to this period.")),
            "formula": None,
            "inputs": [],
        }
    inputs: list[dict[str, Any]] = []
    missing: dict[str, Any] | None = None
    values: dict[str, Decimal] = {}
    labels = {str(row.get("name")): str(row.get("label") or "") for row in formula.inputs or []}
    for name in formula.variables:
        code = (definition.bindings or {}).get(name)
        if code is None:
            missing = missing or _na(
                "kpis.unbound_input",
                _("The formula's input %(name)s isn't bound to a data source.") % {"name": name},
            )
            inputs.append({"name": name, "source": None, "label": labels.get(name, name),
                           "unit": "", "value": None, "href": None})  # fmt: skip
            continue
        source = get_source(code)
        found = ctx.value(code)
        inputs.append(
            {
                "name": name,
                "source": code,
                "label": str(source.label),
                "unit": source.unit,
                "value": text(found.value),
                "href": source.link(ctx),
            }
        )
        if found.value is None:
            missing = missing or _na(found.reason or "kpis.source_unavailable", found.message,
                                     found.action)  # fmt: skip
        else:
            values[name] = found.value
    body: dict[str, Any] = {"formula": _formula_ref(formula), "inputs": inputs}
    if missing is not None:
        return {**missing, **body}
    try:
        exact = evaluate_version(formula, values).value
    except FormulaError as error:
        zero = [row for row in inputs if values.get(row["name"]) == 0]
        # 0 ÷ 0 is an invalid operation (formulas.domain) in Decimal, x ÷ 0 a division by zero.
        if zero and error.code in ("formulas.division_by_zero", "formulas.domain"):
            if len(zero) == len(inputs):
                return {**_na("kpis.no_data", _("No data for this period.")), **body}
            names = ", ".join(row["label"].lower() for row in zero) or _("an input")
            return {
                **_na(
                    "kpis.division_by_zero",
                    _("Can't be calculated: %(inputs)s is 0 for this period.") % {"inputs": names},
                ),
                **body,
            }
        return {**_na("kpis.not_defined", error.message), **body}
    value = rounded(exact, definition.decimals)
    return {"value": text(value), "exact": text(exact), "reason": None, "message": "",
            "action": None, **body}  # fmt: skip


def prepare(organisation: Any, periods: list[Period]) -> None:
    """Complete the stock snapshots the periods read (and the day before each) **before** the
    data version is read, so building them doesn't change the version of the figures cached."""
    from numo9.inventory import snapshots

    start = min(p.start for p in periods) - dt.timedelta(days=1)
    snapshots.ensure(organisation, start, max(p.end for p in periods))


def _cache_key(organisation: Any, group: str, period: Period, book: str, version: str) -> str:
    language = translation.get_language() or ""
    return (
        f"kpis:period:{organisation.pk}:{group}:{period.start.isoformat()}:"
        f"{period.end.isoformat()}:{book}:{language}:{version}"
    )


def evaluate_period(
    organisation: Any,
    group: str,
    start: dt.date,
    end: dt.date,
    *,
    book: str = "accounting",
    version: str | None = None,
    use_cache: bool = True,
    shared: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """One period's KPIs of ``group`` (module docstring); ``version`` = ``data_version`` when the
    caller already read it (several periods in one request)."""
    period = Period(start, end)
    key = None
    if use_cache:
        if version is None:
            prepare(organisation, [period])
        key = _cache_key(organisation, group, period, book, version or data_version(organisation))
        found = cache.get(key)
        if found is not None:
            return dict(found)
    ctx = SourceContext(organisation, start, end, book, shared if shared is not None else {})
    with org_context(organisation):
        body = {
            **period.as_dict(),
            "computed_at": timezone.now().isoformat(),
            "kpis": {d.key: _kpi(d, ctx) for d in definitions(group)},
        }
    if key is not None:
        cache.set(key, body, TIMEOUT)
    return body


# ---- the grid ------------------------------------------------------------------------------------


def thresholds(organisation: Any, group: str) -> dict[str, KpiThreshold]:
    with org_context(organisation):
        rows = KpiThreshold.objects.filter(
            kpi__group=group, deleted_at__isnull=True
        ).select_related("kpi")
        return {row.kpi.key: row for row in rows}


def trend_periods(period: Period, count: int) -> list[Period]:
    """The last ``count`` periods of the same length, oldest first, ending with ``period``."""
    count = max(1, min(count, MAX_TREND))
    base = DateRange(period.start, period.end)
    earlier = comparison_ranges(base, "previous", count - 1) if count > 1 else []
    return [*(Period(r.start, r.end) for r in reversed(earlier)), period]


def _change(now: dict[str, Any], before: dict[str, Any] | None, decimals: int) -> str | None:
    if before is None or now.get("exact") is None or before.get("exact") is None:
        return None
    return text(rounded(Decimal(now["exact"]) - Decimal(before["exact"]), decimals))


def evaluate(
    organisation: Any,
    group: str,
    period: Period,
    compare: Period | None = None,
    *,
    trend: int = 0,
    book: str = "accounting",
    keys: list[str] | None = None,
) -> dict[str, Any]:
    """The KPI grid of a group (module docstring)."""
    rows = [d for d in definitions(group) if keys is None or d.key in keys]
    spans = trend_periods(period, trend) if trend > 0 else []
    prepare(organisation, [period, *([compare] if compare else []), *spans])
    version = data_version(organisation)
    # Periods not in the cache share one evaluation context: the chart, the cost mapping and the
    # formula resolutions are read once; their P&L figures come from one ledger query and their
    # stock figures from one transaction.
    wanted = list(dict.fromkeys([period, *([compare] if compare else []), *spans]))
    cache_keys = {p: _cache_key(organisation, group, p, book, version) for p in wanted}
    cached = cache.get_many(list(cache_keys.values()))
    shared: dict[str, Any] = {}
    missing = [p for p in wanted if cache_keys[p] not in cached]
    if missing:
        context = SourceContext(organisation, period.start, period.end, book, shared)
        pnl_batch(context, [(p.start, p.end) for p in missing])
        snapshot_batch(context, [(p.start, p.end) for p in missing])

    def body_of(p: Period) -> dict[str, Any]:
        found = cached.get(cache_keys[p])
        if found is not None:
            return dict(found)
        return evaluate_period(
            organisation, group, p.start, p.end, book=book, version=version, shared=shared
        )

    current = body_of(period)
    previous = body_of(compare) if compare is not None else None
    history = [(p, current if p == period else body_of(p)) for p in spans]
    limits = thresholds(organisation, group)
    out = []
    for definition in rows:
        now = current["kpis"][definition.key]
        before = previous["kpis"][definition.key] if previous is not None else None
        limit = limits.get(definition.key)
        value = Decimal(now["value"]) if now["value"] is not None else None
        out.append(
            {
                "key": definition.key,
                "definition": definition,
                **now,
                "compare": None
                if before is None
                else {k: before[k] for k in ("value", "exact", "reason", "message", "action")},
                "change": _change(now, before, definition.decimals),
                "threshold": None
                if limit is None
                else {
                    "id": str(limit.public_id),
                    "target": text(rounded(Decimal(limit.target), definition.decimals)),
                    "alert": text(rounded(Decimal(limit.alert), definition.decimals)),
                },
                "status": limit.status(value) if limit is not None else None,
                "trend": [
                    {**p.as_dict(), "value": body["kpis"][definition.key]["value"]}
                    for p, body in history
                ],
            }
        )
    return {
        "group": group,
        "period": period.as_dict(),
        "compare": compare.as_dict() if compare is not None else None,
        "computed_at": current["computed_at"],
        "kpis": out,
    }
