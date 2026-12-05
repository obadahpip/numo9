"""Versions of the corporate tax computation, staleness and the diff (G-08-T11).

``compute(organisation, tax_year, user=…, loss_to_apply=KEEP)`` runs the computation
(``computation.gather``) and keeps the result as a **version**: a new *Draft* version numbered
after the last one when anything differs from the latest version (inputs snapshot or step
results); when nothing differs the latest version is kept (no duplicate versions). Either way the
computation records the ledger version and CCA data version it was computed at (``checked_*``)
and the out-of-date mark is cleared. ``loss_to_apply`` (a ``Decimal``, ``None`` = maximum, or
``KEEP``) is the year's one input stored on the computation. Versions are kept forever; a
confirmed one never changes (G-08-T04).

**Staleness** — ``staleness(computation)`` → reasons, empty when current:

- ``ledger`` — the ledger version (``numo9.reports.cache.ledger_version``: any posting, reversal,
  chart or settings change) differs from the one last checked;
- ``cca`` — I-03's claim set moved on (``cca_feed.is_stale``; the ``cca_claims_changed`` signal
  also marks the computation, ``on_cca_changed``);
- ``marked`` — an input changed (profile, allocations, instalments: ``mark_stale``).

A stale computation shows "out of date — recompute" and can't be confirmed (G-08-T12).

**Diff** — ``diff(old, new)`` lists the step figures that changed (``{key, step, label, old,
new, change}``, only changed lines, in step order) and the inputs that changed (``inputs``).
"""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import TaxComputation, TaxComputationVersion, VersionStatus

#: ``pg_advisory_xact_lock(namespace, organisation)``: one compute / confirm of an org at once.
LOCK_NAMESPACE = 7808  # "G-08"


class _Keep:
    pass


KEEP: Any = _Keep()


def serialise(organisation: Any) -> None:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, organisation.pk])


def computation_of(organisation: Any, tax_year: int) -> TaxComputation | None:
    with org_context(organisation):
        found: TaxComputation | None = TaxComputation.objects.filter(
            tax_year=tax_year, deleted_at__isnull=True
        ).first()
        return found


def latest(computation: TaxComputation) -> TaxComputationVersion | None:
    with org_context(computation.organisation):
        found: TaxComputationVersion | None = (
            TaxComputationVersion.objects.filter(computation=computation)
            .order_by("-number")
            .first()
        )
        return found


def version_of(computation: TaxComputation, number: int) -> TaxComputationVersion | None:
    with org_context(computation.organisation):
        found: TaxComputationVersion | None = TaxComputationVersion.objects.filter(
            computation=computation, number=number
        ).first()
        return found


def own_applied(computation: TaxComputation | None) -> dict[int, Decimal]:
    """What the confirmed version applied to each loss year (G-08-T06 ``own``)."""
    if computation is None or computation.confirmed_version_id is None:
        return {}
    with org_context(computation.organisation):
        confirmed = TaxComputationVersion.objects.get(pk=computation.confirmed_version_id)
    return {
        int(row["loss_year"]): Decimal(row["amount"])
        for row in confirmed.steps.get("loss", {}).get("allocation", [])
    }


def normal(value: Any) -> Any:
    """JSON round trip, so stored and fresh results compare equal."""
    return json.loads(json.dumps(value, sort_keys=True, default=str))


def ledger_version_now(organisation: Any) -> str:
    from numo9.reports.cache import ledger_version

    return ledger_version(organisation)


def compute(
    organisation: Any, tax_year: int, *, user: Any = None, loss_to_apply: Any = KEEP
) -> TaxComputationVersion:
    """Compute the year and keep the result as a version (module docstring)."""
    from django.db import transaction
    from django.utils import timezone

    from .computation import gather

    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(organisation), transaction.atomic():
        serialise(organisation)
        computation = computation_of(organisation, tax_year)
        requested = (
            (computation.loss_to_apply if computation is not None else None)
            if loss_to_apply is KEEP
            else loss_to_apply
        )
        from numo9.orgsettings.service import get_settings

        get_settings(organisation)  # a first read creates the settings row (a ledger-version input)
        version_now = ledger_version_now(organisation)
        result = gather(
            organisation,
            tax_year,
            None if requested is None else Decimal(requested),
            own_applied(computation),
        )
        if computation is None:
            computation = TaxComputation(
                organisation=organisation,
                tax_year=tax_year,
                year_start=result.dates.start,
                year_end=result.dates.end,
                created_by=person,
            )
        computation.year_start, computation.year_end = result.dates.start, result.dates.end
        computation.loss_to_apply = None if requested is None else Decimal(requested)
        computation.save()
        computation = TaxComputation.objects.select_for_update().get(pk=computation.pk)
        inputs, steps = normal(result.inputs), normal(result.steps)
        current = latest(computation)
        if current is None or current.inputs != inputs or current.steps != steps:
            computation.last_number += 1
            current = TaxComputationVersion(
                organisation=organisation,
                computation=computation,
                number=computation.last_number,
                status=VersionStatus.DRAFT,
                inputs=inputs,
                steps=steps,
                net_income_for_tax=result.net_income_for_tax,
                taxable_income=result.taxable_income,
                federal_tax=result.federal_tax,
                provincial_tax=result.provincial_tax,
                total_tax=result.total_tax,
                paid=result.paid,
                balance=result.balance,
                loss_created=result.loss_created,
                ledger_version=version_now,
                cca_feed_version=result.cca_feed_version,
                computed_by=person,
                created_by=person,
            )
            current.save()
        computation.checked_ledger_version = version_now
        computation.checked_cca_version = result.cca_feed_version
        computation.checked_at = timezone.now()
        computation.stale_reason = ""
        computation.marked_stale_at = None
        computation.save()
        return current


def staleness(computation: TaxComputation) -> list[str]:
    """Why the computation is out of date (module docstring); empty when current."""
    from numo9.assets.cca_feed import is_stale as cca_is_stale

    reasons: list[str] = []
    if computation.checked_ledger_version != ledger_version_now(computation.organisation):
        reasons.append("ledger")
    if cca_is_stale(
        computation.organisation, computation.tax_year, computation.checked_cca_version
    ):
        reasons.append("cca")
    if computation.marked_stale_at is not None:
        reasons.append("marked")
    return reasons


def mark_stale(organisation: Any, tax_year: int | None, reason: str) -> int:
    """Mark the year's computation (every year when ``tax_year`` is None) out of date because
    ``reason`` changed; returns how many were marked."""
    from django.utils import timezone

    with org_context(organisation):
        rows = TaxComputation.objects.filter(deleted_at__isnull=True)
        if tax_year is not None:
            rows = rows.filter(tax_year=tax_year)
        return int(rows.update(stale_reason=reason[:200], marked_stale_at=timezone.now()))


def on_cca_changed(sender: Any, organisation: Any, tax_year: int, **kwargs: Any) -> None:
    """``cca_claims_changed`` receiver (I-03-T17 hook): the CCA claim of the year moved on."""
    mark_stale(organisation, tax_year, "cca")


# ---- diff ----------------------------------------------------------------------------------


def lines(steps: dict[str, Any]) -> list[tuple[str, str, str, str]]:
    """``(key, step, label, amount)`` of every figure of a version's steps, in step order."""
    found: list[tuple[str, str, str, str]] = []
    income = steps.get("income", {})
    found.append(
        (
            "income.accounting_net_income",
            "1",
            _("Accounting net income"),
            income.get("accounting_net_income", "0.00"),
        )
    )
    for kind in ("additions", "deductions"):
        for item in income.get(kind, []):
            amount = Decimal(item["amount"]) * (1 if item["kind"] == "addition" else -1)
            found.append(
                (
                    f"income.{item['key']}",
                    "2",
                    _("Schedule 1 — %(label)s") % {"label": item["label"]},
                    f"{amount:.2f}",
                )
            )
    found.append(
        (
            "income.net_income_for_tax",
            "3",
            _("Net income for tax"),
            income.get("net_income_for_tax", "0.00"),
        )
    )
    loss = steps.get("loss", {})
    found.append(("loss.applied", "4", _("Non-capital loss applied"), loss.get("applied", "0.00")))
    found.append(
        (
            "loss.loss_created",
            "4",
            _("Non-capital loss of the year"),
            loss.get("loss_created", "0.00"),
        )
    )
    found.append(
        ("loss.taxable_income", "4", _("Taxable income"), loss.get("taxable_income", "0.00"))
    )
    federal = steps.get("federal", {})
    found.append(
        ("federal.business_limit", "5", _("Business limit"), federal.get("business_limit", "0.00"))
    )
    found.append(
        (
            "federal.small_business",
            "5",
            _("Federal tax — small business"),
            federal.get("small_business", {}).get("tax", "0.00"),
        )
    )
    found.append(
        (
            "federal.general",
            "5",
            _("Federal tax — general"),
            federal.get("general", {}).get("tax", "0.00"),
        )
    )
    found.append(("federal.total", "5", _("Federal tax"), federal.get("total", "0.00")))
    for province in steps.get("provincial", {}).get("provinces", []):
        found.append(
            (
                f"provincial.{province['province']}",
                "6",
                _("Provincial tax — %(province)s") % {"province": province["province"]},
                province["total"],
            )
        )
    balance = steps.get("balance", {})
    found.append(("balance.total_tax", "7", _("Total tax"), balance.get("total_tax", "0.00")))
    found.append(("balance.paid", "7", _("Instalments paid"), balance.get("paid", "0.00")))
    found.append(
        ("balance.balance", "7", _("Balance owing (refund)"), balance.get("balance", "0.00"))
    )
    found.append(
        (
            "instalments.total",
            "8",
            _("Next-year instalments"),
            steps.get("instalments", {}).get("total", "0.00"),
        )
    )
    return found


def changed_inputs(old: dict[str, Any], new: dict[str, Any]) -> list[dict[str, Any]]:
    keys = ("profile", "loss_to_apply", "payments", "losses", "rates", "cca")
    return [
        {"key": key, "old": old.get(key), "new": new.get(key)}
        for key in keys
        if normal(old.get(key)) != normal(new.get(key))
    ]


def diff(old: TaxComputationVersion | None, new: TaxComputationVersion) -> dict[str, Any]:
    """What changed from ``old`` to ``new`` (module docstring); ``old`` None → everything new."""
    before = (
        {key: (step, label, amount) for key, step, label, amount in lines(old.steps)} if old else {}
    )
    changes: list[dict[str, Any]] = []
    seen: set[str] = set()
    for key, step, label, amount in lines(new.steps):
        seen.add(key)
        previous = before.get(key, (step, label, "0.00"))[2]
        if Decimal(previous) != Decimal(amount):
            changes.append(
                {
                    "key": key,
                    "step": step,
                    "label": label,
                    "old": previous,
                    "new": amount,
                    "change": f"{Decimal(amount) - Decimal(previous):.2f}",
                }
            )
    for key, (step, label, amount) in before.items():
        if key not in seen and Decimal(amount) != 0:
            changes.append(
                {
                    "key": key,
                    "step": step,
                    "label": label,
                    "old": amount,
                    "new": "0.00",
                    "change": f"{-Decimal(amount):.2f}",
                }
            )
    changes.sort(key=lambda row: row["step"])
    return {
        "from": None if old is None else old.number,
        "to": new.number,
        "changes": changes,
        "inputs": changed_inputs(old.inputs, new.inputs) if old else [],
    }


__all__ = [
    "KEEP",
    "compute",
    "computation_of",
    "diff",
    "latest",
    "mark_stale",
    "on_cca_changed",
    "own_applied",
    "staleness",
    "version_of",
]
