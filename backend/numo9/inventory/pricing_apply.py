"""Applying a price scenario to a price list (H-12-T08): the only step that changes prices.

``apply_preview(scenario, price_list, effective_from)`` — one row per line, nothing written:
the price in force on the date (quantity 1), the new price and what will happen;
``apply_scenario(scenario, price_list, effective_from, user)`` — the same rows applied.

Per line (``plan``): the scenario's projected price becomes a **new effective-dated**
``PriceListItem`` (quantity 1) from ``effective_from``:

- the price in force that day (if any) **ends the day before** (its ``valid_to`` set) — history
  is never overwritten; the new price runs to that price's own end (or open);
- a price that only starts later (a future price) is kept: the new price ends the day before it;
- a price already **starting on** the date is left alone and the line skipped ("a price already
  starts on …") — applying never edits a price in place; an unchanged price is skipped too, and
  so is a line without a projected price;
- quantity-break prices (minimum quantity above 1) are not touched.

Rules: the scenario is a draft; the user holds ``inventory.pricing.apply`` (refused with 403
otherwise); the list belongs to the organisation and is in the scenario's currency (another
currency is refused — the scenario's prices are in its own currency); the date is today or later
(the organisation's today). Every price change is saved through the model (validated, audited)
inside one audit batch "Price scenario … applied to … from …"; each line runs in its own savepoint,
so a refused line (e.g. a constraint) is reported as **failed** with the reason and leaves its old
price in force while the others apply. The scenario becomes ``applied`` with the list, date, time
and user. Result: counts (changed, new, skipped, failed), one row per line and the audit batch id
(the audit log filtered on it shows every price change of the apply).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit.batch import audit_batch
from numo9.tenancy.context import org_context

from .models import InventoryError
from .pricing_models import PriceScenario, PriceScenarioLine, ScenarioStatus

APPLY_PERMISSION = "inventory.pricing.apply"
ONE = Decimal(1)
_DAY = dt.timedelta(days=1)
OUTCOMES = ("changed", "new", "skipped", "failed")


class PricingForbidden(InventoryError):
    status_code = 403


@dataclass
class Planned:
    line: PriceScenarioLine
    outcome: str  # changed | new | skipped
    old_price: Decimal | None = None
    new_price: Decimal | None = None
    current: Any = None  # the PriceListItem ending the day before
    valid_to: dt.date | None = None
    reason: str = ""


def _today(organisation: Any) -> dt.date:
    from numo9.contacts.models import organisation_today

    return organisation_today(organisation)


def check(scenario: PriceScenario, price_list: Any, effective_from: dt.date, user: Any) -> None:
    """Refuse an apply that breaks a rule (module docstring)."""
    from numo9.rbac.resolver import has_perm

    organisation = scenario.organisation
    if user is not None and not has_perm(user, organisation, APPLY_PERMISSION):
        raise PricingForbidden(
            _("Applying price scenarios needs the permission %(key)s.") % {"key": APPLY_PERMISSION},
            code="inventory.pricing.apply_forbidden",
        )
    if scenario.status != ScenarioStatus.DRAFT:
        raise InventoryError.on(
            "status",
            _("This scenario is %(status)s: only a draft can be applied.")
            % {"status": scenario.get_status_display().lower()},
            "inventory.scenario.not_draft",
        )
    if price_list is None or price_list.organisation_id != organisation.pk or price_list.deleted_at:
        raise InventoryError.on(
            "price_list",
            _("Choose a price list of this organisation."),
            "inventory.scenario.price_list",
        )
    if price_list.currency != scenario.currency:
        raise InventoryError.on(
            "price_list",
            _(
                "%(list)s is in %(list_currency)s but the scenario's prices are in %(currency)s: "
                "choose a list in %(currency)s."
            )
            % {"list": price_list.name, "list_currency": price_list.currency,
               "currency": scenario.currency},
            "inventory.scenario.currency",
        )  # fmt: skip
    today = _today(organisation)
    if effective_from is None or effective_from < today:
        raise InventoryError.on(
            "effective_from",
            _(
                "Choose an effective date of today (%(today)s) or later: past prices stay as "
                "they were."
            )
            % {"today": today.isoformat()},
            "inventory.scenario.effective_from",
        )


def plan(scenario: PriceScenario, price_list: Any, effective_from: dt.date) -> list[Planned]:
    """What applying would do, line by line (module docstring)."""
    from numo9.items.models import PriceListItem

    lines = list(scenario.lines.select_related("item").order_by("item__code", "id"))
    entries: dict[int, list[Any]] = {}
    for entry in PriceListItem._base_manager.filter(
        price_list_id=price_list.pk,
        item_id__in=[line.item_id for line in lines],
        min_qty=ONE,
        deleted_at__isnull=True,
    ).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=effective_from)):
        entries.setdefault(entry.item_id, []).append(entry)
    out = []
    for line in lines:
        price = line.projected_price
        if price is None:
            out.append(Planned(line, "skipped", reason=_("No projected price.")))
            continue
        price = Decimal(price).quantize(Decimal("0.0001"))
        found = entries.get(line.item_id, [])
        current = next(
            (e for e in found if e.valid_from is None or e.valid_from <= effective_from), None
        )
        later = sorted(
            e.valid_from for e in found if e.valid_from and e.valid_from > effective_from
        )
        if current is not None and current.valid_from == effective_from:
            out.append(
                Planned(
                    line, "skipped", current.price, price,
                    reason=_("A price already starts on %(date)s: it is left as it is.")
                    % {"date": effective_from.isoformat()},
                )
            )  # fmt: skip
            continue
        if current is not None and current.price == price:
            out.append(Planned(line, "skipped", current.price, price, reason=_("Price unchanged.")))
            continue
        valid_to = current.valid_to if current is not None else None
        if later and (valid_to is None or later[0] - _DAY < valid_to):
            valid_to = later[0] - _DAY
        out.append(
            Planned(
                line,
                "changed" if current is not None else "new",
                current.price if current is not None else None,
                price,
                current=current,
                valid_to=valid_to,
            )
        )
    return out


def _row(planned: Planned, effective_from: dt.date, *, applied: bool) -> dict[str, Any]:
    item = planned.line.item
    outcome = planned.outcome
    if not applied and outcome == "changed":
        outcome = "will_change"
    if not applied and outcome == "new":
        outcome = "will_add"
    return {
        "item": {"id": str(item.public_id), "code": item.code, "name": item.name},
        "outcome": outcome,
        "old_price": f"{planned.old_price:.2f}" if planned.old_price is not None else None,
        "new_price": f"{planned.new_price:.2f}" if planned.new_price is not None else None,
        "from": effective_from.isoformat(),
        "old_ends": (effective_from - _DAY).isoformat() if planned.current is not None else None,
        "until": planned.valid_to.isoformat() if planned.valid_to else None,
        "reason": planned.reason,
        "warnings": [w.get("code") for w in (planned.line.warnings or [])],
    }


def _counts(rows: list[dict[str, Any]]) -> dict[str, int]:
    names = {"will_change": "changed", "will_add": "new"}
    counts = dict.fromkeys(OUTCOMES, 0)
    for row in rows:
        counts[names.get(row["outcome"], row["outcome"])] += 1
    return counts


def apply_preview(
    scenario: PriceScenario, price_list: Any, effective_from: dt.date, user: Any = None
) -> dict[str, Any]:
    with org_context(scenario.organisation):
        check(scenario, price_list, effective_from, user)
        rows = [
            _row(p, effective_from, applied=False)
            for p in plan(scenario, price_list, effective_from)
        ]
    return {"applied": False, "counts": _counts(rows), "rows": rows}


def _write(planned: Planned, price_list: Any, effective_from: dt.date, user: Any) -> None:
    from numo9.items.models import PriceListItem

    if planned.current is not None:
        planned.current.valid_to = effective_from - _DAY
        planned.current.save()
    if planned.new_price is None:  # plan() never schedules a write without a price
        return
    PriceListItem(
        organisation_id=price_list.organisation_id,
        price_list=price_list,
        item=planned.line.item,
        price=planned.new_price,
        min_qty=ONE,
        valid_from=effective_from,
        valid_to=planned.valid_to,
        created_by=user,
    ).save()


def execute(
    scenario: PriceScenario,
    price_list: Any,
    effective_from: dt.date,
    user: Any,
    *,
    progress: Any = None,
) -> dict[str, Any]:
    """Apply every planned line (each in a savepoint), mark the scenario applied; the result."""
    planned = plan(scenario, price_list, effective_from)
    rows: list[dict[str, Any]] = []
    label = _("Price scenario %(name)s applied to %(list)s from %(date)s") % {
        "name": scenario.name, "list": price_list.name, "date": effective_from.isoformat(),
    }  # fmt: skip
    meta = {
        "scenario": str(scenario.public_id),
        "price_list": str(price_list.public_id),
        "effective_from": effective_from.isoformat(),
    }
    with audit_batch(label, meta=meta) as batch:
        for index, step in enumerate(planned, start=1):
            if step.outcome in ("changed", "new"):
                try:
                    with transaction.atomic():
                        _write(step, price_list, effective_from, user)
                except ValidationError as error:
                    step.outcome = "failed"
                    step.reason = " ".join(error.messages)
                    if step.current is not None:
                        step.current.refresh_from_db()
            rows.append(_row(step, effective_from, applied=True))
            if progress is not None:
                progress(index, len(planned))
        scenario.status = ScenarioStatus.APPLIED
        scenario.applied_price_list = price_list
        scenario.applied_from = effective_from
        scenario.applied_at = timezone.now()
        scenario.applied_by = user
        scenario.save()
    return {
        "applied": True,
        "scenario": str(scenario.public_id),
        "price_list": {"id": str(price_list.public_id), "name": price_list.name},
        "effective_from": effective_from.isoformat(),
        "counts": _counts(rows),
        "rows": rows,
        "audit_batch": str(batch.id),
    }


def apply_scenario(
    scenario: PriceScenario, price_list: Any, effective_from: dt.date, user: Any
) -> dict[str, Any]:
    """Check, then apply in one transaction (module docstring)."""
    with org_context(scenario.organisation), transaction.atomic():
        locked = PriceScenario.objects.select_for_update().get(pk=scenario.pk)
        check(locked, price_list, effective_from, user)
        result = execute(locked, price_list, effective_from, user)
    scenario.refresh_from_db()
    return result


# ---- the bulk update as a background job (H-12-T15) ---------------------------------------------

#: The job's name (``numo9.inventory.tasks.run_scenario_apply``).
JOB = "numo9.inventory.price_scenario_apply"
#: Progress is reported every so many lines.
PROGRESS_EVERY = 50


def start_apply_job(
    scenario: PriceScenario, price_list: Any, effective_from: dt.date, user: Any
) -> Any:
    """Check now (the same refusals as an immediate apply), then apply in the background: one
    ``JobRun`` per scenario (a second request returns the same run). The job's result is the apply
    result — counts and one row per line (changed / new / skipped / failed with the reason)."""
    from numo9.jobs.runtime import start_job

    from .tasks import run_scenario_apply

    with org_context(scenario.organisation):
        check(scenario, price_list, effective_from, user)
    return start_job(
        run_scenario_apply,
        organisation=scenario.organisation,
        key=f"apply:{scenario.public_id}",
        created_by=user,
        scenario=str(scenario.public_id),
        price_list=str(price_list.public_id),
        effective_from=effective_from.isoformat(),
    )


def run_apply_job(
    scenario_ref: str, price_list_ref: str, effective_from: str, user: Any
) -> dict[str, Any]:
    """The job's body: the checks again (the scenario may have changed meanwhile), then every line
    in its own transaction with progress every 50 lines (visible while it runs); the scenario
    becomes applied at the end. Safe to repeat: a line already applied on the date is skipped
    ("a price already starts on …")."""
    from numo9.items.models import PriceList
    from numo9.jobs.runtime import current_job, report_progress

    scenario = PriceScenario.objects.get(public_id=scenario_ref)
    price_list = PriceList.objects.get(public_id=price_list_ref)
    day = dt.date.fromisoformat(effective_from)
    check(scenario, price_list, day, user)

    def progress(done: int, total: int) -> None:
        if current_job() is not None and (done % PROGRESS_EVERY == 0 or done == total):
            report_progress(done, total)

    return execute(scenario, price_list, day, user, progress=progress)
