"""Keeping obligations current (G-09-T07): rebuilt when their source changes, and nightly.

Event hooks (connected by ``TaxPaymentsConfig.ready``) rebuild the organisation's obligations of
the changed kind, synchronously, in a savepoint — a builder problem is logged and never breaks the
source's own save:

- a GST/HST or QST return saved (prepared, reviewed, filed, amended) or a **late adjustment**
  recorded (G-03-T08: it changes the next open return) → ``sales_tax``;
- a remittance saved or recalculated — a **pay run posted**, paid, voided or reversed (N-07
  aggregation) or a payment recorded → ``payroll``;
- a corporate computation **confirmed** (a version saved confirmed, the computation's confirmed
  version changed) or an instalment recorded → ``corporate``;
- a provincial payroll tax turned on or changed → ``provincial_payroll``.

``refresh_all()`` — the nightly job (``numo9.taxpayments.refresh_obligations``, Celery beat):
every organisation with a source, each in its own transaction.

Whatever triggers it, a rebuild **never changes ``amount_paid``** (``obligations.upsert``): late
adjustments and recalculations move the amount due and the balance, payments stay as they were.
"""

from __future__ import annotations

import logging
from typing import Any

from django.db import transaction

logger = logging.getLogger("numo9.taxpayments.refresh")
JOB = "numo9.taxpayments.refresh_obligations"


def rebuild(organisation: Any, kind: str) -> None:
    """Rebuild one kind for one organisation; problems are logged, never raised."""
    from .obligations import refresh

    if organisation is None:
        return
    try:
        with transaction.atomic():
            refresh(organisation, [kind])
    except Exception:  # pragma: no cover - logged; the source's save must not fail
        logger.exception("tax obligations of %s (%s) not rebuilt", organisation.pk, kind)


def _organisation_of(instance: Any) -> Any:
    from numo9.tenancy.models import Organisation

    organisation_id = getattr(instance, "organisation_id", None)
    return Organisation.objects.filter(pk=organisation_id).first() if organisation_id else None


def on_sales_tax(sender: Any, instance: Any, **kwargs: Any) -> None:
    rebuild(_organisation_of(instance), "sales_tax")


def on_payroll(sender: Any, instance: Any, **kwargs: Any) -> None:
    rebuild(_organisation_of(instance), "payroll")


def on_remittance_refreshed(remittance: Any) -> None:
    """``remittances.aggregation.AFTER_REFRESH`` hook (a run posted / voided / reversed)."""
    rebuild(_organisation_of(remittance), "payroll")


def on_corporate(sender: Any, instance: Any, **kwargs: Any) -> None:
    rebuild(_organisation_of(instance), "corporate")


def on_provincial(sender: Any, instance: Any, **kwargs: Any) -> None:
    rebuild(_organisation_of(instance), "provincial_payroll")


def connect() -> None:
    from django.db.models.signals import post_save

    from numo9.corptax.models import InstalmentPayment, TaxComputation, TaxComputationVersion
    from numo9.remittances import aggregation
    from numo9.remittances.models import Remittance
    from numo9.tax.models import LateAdjustment, TaxReturn

    from .models import ProvincialPayrollTax

    for model, handler, uid in (
        (TaxReturn, on_sales_tax, "taxpayments_return_saved"),
        (LateAdjustment, on_sales_tax, "taxpayments_late_adjustment"),
        (Remittance, on_payroll, "taxpayments_remittance_saved"),
        (TaxComputation, on_corporate, "taxpayments_computation_saved"),
        (TaxComputationVersion, on_corporate, "taxpayments_version_saved"),
        (InstalmentPayment, on_corporate, "taxpayments_instalment_saved"),
        (ProvincialPayrollTax, on_provincial, "taxpayments_provincial_saved"),
    ):
        post_save.connect(handler, sender=model, dispatch_uid=uid)
    if on_remittance_refreshed not in aggregation.AFTER_REFRESH:
        aggregation.AFTER_REFRESH.append(on_remittance_refreshed)


def organisations_with_sources() -> list[Any]:
    from numo9.corptax.models import TaxComputation
    from numo9.remittances.models import Remittance
    from numo9.tax.models import TaxReturn
    from numo9.tenancy.models import Organisation

    from .models import ProvincialPayrollTax

    ids: set[int] = set()
    for model in (TaxReturn, Remittance, TaxComputation, ProvincialPayrollTax):
        ids |= set(
            model._base_manager.filter(deleted_at__isnull=True).values_list(
                "organisation_id", flat=True
            )
        )
    return list(Organisation.objects.filter(pk__in=ids).order_by("pk"))


def refresh_all() -> dict[str, int]:
    """The nightly rebuild (module docstring)."""
    from .obligations import refresh

    counts = {"organisations": 0, "obligations": 0, "errors": 0}
    for organisation in organisations_with_sources():
        counts["organisations"] += 1
        try:
            with transaction.atomic():
                counts["obligations"] += len(refresh(organisation))
        except Exception:  # pragma: no cover - logged, the next organisation goes on
            counts["errors"] += 1
            logger.exception("tax obligations of %s not rebuilt", organisation.pk)
    return counts
