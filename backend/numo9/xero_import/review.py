"""Building and answering a batch's mapping decisions (T-01-T24).

``build_decisions(batch)`` runs, for the organisation's home province (G-01 ``home_province``,
Ontario when it isn't set yet), every mapper on the batch's parsed rows (T-01-T15 … T23) —
accounts with their retype / renumber / pair proposals, the 820 split, GIFI, tax codes, the
exempt-account defaults, contacts and duplicate pairs, items, fixed assets — and returns the
counts per kind plus the GIFI unmapped count and the register vs chart differences. Building again
refreshes the proposals; answered decisions keep their answers unless their suggestion changed
(``decisions.propose``).

``bulk_decide(batch, action, …)`` answers many decisions in one call, each its own audited save
(A-04). Bulk **accept** never covers account decisions that retype, renumber or split — those
are confirmed one by one (phase plan §3.1-5); they are returned as ``left``.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from django.db import transaction
from django.db.models import QuerySet

from numo9.tax.defaults import home_province

from .decisions import decide
from .mappers.assets import propose_assets
from .mappers.base import parsed_rows
from .mappers.coa import map_chart, propose_accounts
from .mappers.contacts import propose_contacts
from .mappers.exempt import propose_defaults
from .mappers.gifi import propose_gifi
from .mappers.items import propose_items
from .mappers.retype import apply_rules
from .mappers.salestax import propose_split
from .mappers.taxcodes import map_rates, propose_tax_codes
from .models import BatchStatus, Decision, DecisionKind, ExportType, ImportBatch, MappingDecision


def build_decisions(batch: ImportBatch) -> dict[str, Any]:
    province = home_province(batch.organisation) or "ON"
    chart_rows = parsed_rows(batch, ExportType.CHART_OF_ACCOUNTS)
    mappings = apply_rules(map_chart(chart_rows))
    with transaction.atomic():
        propose_accounts(batch, chart_rows)
        if chart_rows:
            propose_split(batch)
        _gifi, unmapped = propose_gifi(batch, mappings)
        propose_tax_codes(batch, province)
        propose_defaults(batch, mappings, chart_rows, province)
        propose_contacts(batch)
        taxes = {
            m.name.casefold(): m
            for m in map_rates(parsed_rows(batch, ExportType.TAX_RATES), province)
        }
        propose_items(batch, mappings, taxes)
        _assets, differences = propose_assets(batch, mappings)
    counts = summary(batch)
    batch.stats = {
        **batch.stats,
        "decisions": counts,
        "gifi_unmapped": unmapped,
        "register_differences": [
            {
                "account": d.account,
                "register": format(d.register, "f"),
                "chart": format(d.chart, "f"),
            }
            for d in differences
        ],
    }
    batch.save(update_fields=["stats", "updated_at"])
    return dict(batch.stats)


def summary(batch: ImportBatch) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for kind in DecisionKind.values:
        rows = MappingDecision.objects.filter(batch=batch, kind=kind, deleted_at__isnull=True)
        found = {d: rows.filter(decision=d).count() for d in Decision.values}
        if sum(found.values()):
            result[kind] = found
    return result


def one_by_one(decision: MappingDecision) -> bool:
    """Account decisions that retype, renumber or split are never bulk-accepted."""
    if decision.kind != DecisionKind.ACCOUNT:
        return False
    suggestion = decision.suggestion or {}
    return bool(suggestion.get("split") or suggestion.get("proposals"))


def bulk_decide(
    decisions: QuerySet[MappingDecision] | Iterable[MappingDecision],
    action: str,
    *,
    user: Any = None,
) -> tuple[list[MappingDecision], list[MappingDecision]]:
    """(answered, left for one-by-one review)."""
    done: list[MappingDecision] = []
    left: list[MappingDecision] = []
    with transaction.atomic():
        for decision in decisions:
            if action == Decision.ACCEPTED and one_by_one(decision):
                left.append(decision)
                continue
            done.append(decide(decision, action, user=user))
    return done, left


def all_decided(batch: ImportBatch) -> bool:
    return not MappingDecision.objects.filter(
        batch=batch, decision=Decision.PENDING, deleted_at__isnull=True
    ).exists()


def mark_mapped(batch: ImportBatch) -> None:
    if all_decided(batch) and batch.status in (BatchStatus.DRAFT, BatchStatus.CHECKED):
        batch.status = BatchStatus.MAPPED
        batch.save(update_fields=["status", "updated_at"])
