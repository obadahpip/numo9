"""Nightly integrity check suite (T-05H-T13): the ledger invariants of every organisation,
checked with the tie-outs the modules already have, one result per organisation and check.

- ``trial_balance`` — each book's trial balance nets to 0.00 (accounting and tax);
  ``sales.ledger_check.check_trial_balance`` (K-02 trial balance);
- ``ar_ap_subledger`` — AR and AP control accounts = the aging sub-ledger, per contact;
  ``xero_import.tieout.subledgers`` (K-03 aging);
- ``ar_open_revisions`` — AR control = Σ open balances of the current invoice revisions −
  credits, per customer and in total; ``sales.ledger_check.check_ar_control`` (D-05-T12);
- ``inventory_valuation`` — inventory GL = stock valuation per inventory account;
  ``inventory.tieout.differences`` (H-04-T17);
- ``loan_schedule`` — loan liability in GL = schedule balance after the posted payments;
  ``finance.tieout.differences`` (FN-03-T12);
- ``stripe_clearing`` — Stripe Clearing ledger balance = Stripe balance + unbooked fees;
  ``payments.reconcile.clearing_report`` (P-01-T11);
- ``tax_payment_status`` — each in-flight provider tax payment's status = the provider's;
  ``taxproviders.interface.get_provider(...).status`` (P-06).

A check is ``ok``, ``failed`` (with the difference and up to 20 details), ``skipped`` (the
organisation doesn't use the module) or ``error`` (the check itself raised — e.g. Stripe
unreachable; never hides a failure as ok). ``run_all()`` stores an ``IntegrityRun`` with every
result; the console (Support › Integrity) reads the latest, ``/metrics/business`` exposes
``numo9_integrity_failures{check}`` for the alert ``NUMO9IntegrityCheckFailed`` (RB-27), and the
daily hypercare log quotes it. The job ``numo9.support.integrity_nightly`` runs it at 04:17 ET.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.utils import timezone

from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation

from .models import IntegrityRun

logger = logging.getLogger("numo9.support.integrity")

ZERO = Decimal("0.00")
OK, FAILED, SKIPPED, ERROR = "ok", "failed", "skipped", "error"
MAX_DETAILS = 20


@dataclass
class Result:
    check: str
    status: str
    difference: Decimal = ZERO
    details: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self, organisation: Organisation) -> dict[str, Any]:
        return {
            "org": str(organisation.public_id),
            "org_name": organisation.name,
            "check": self.check,
            "status": self.status,
            "difference": f"{self.difference:.2f}",
            "details": self.details[:MAX_DETAILS],
        }


def _from_differences(code: str, rows: list[dict[str, Any]], key: str = "difference") -> Result:
    if not rows:
        return Result(code, OK)
    total = sum((abs(Decimal(str(row[key]))) for row in rows), ZERO)
    return Result(code, FAILED, total, rows)


def trial_balance(organisation: Organisation) -> Result:
    from numo9.sales.ledger_check import check_trial_balance

    rows = [
        {**row, "difference": str(Decimal(row["expected"]) - Decimal(row["actual"]))}
        for row in check_trial_balance(organisation)
    ]
    return _from_differences("trial_balance", rows)


def ar_ap_subledger(organisation: Organisation) -> Result:
    from numo9.xero_import.tieout import subledgers

    with org_context(organisation):
        rows = [row for row in subledgers(timezone.localdate()) if Decimal(row["difference"])]
    return _from_differences("ar_ap_subledger", rows)


def ar_open_revisions(organisation: Organisation) -> Result:
    from numo9.sales.ledger_check import check_ar_control

    rows = [
        {**row, "difference": str(Decimal(row["actual"]) - Decimal(row["expected"]))}
        for row in check_ar_control(organisation)
    ]
    total = [row for row in rows if row["check"] == "ar_control_total"]
    result = _from_differences("ar_open_revisions", rows)
    if total:  # the organisation's figure; the per-customer rows say where
        result.difference = abs(Decimal(total[0]["difference"]))
    return result


def inventory_valuation(organisation: Organisation) -> Result:
    from numo9.inventory.tieout import differences

    rows = [
        {
            "account": str(row.account),
            "gl": f"{row.gl:.2f}",
            "valuation": f"{row.valuation:.2f}",
            "difference": f"{row.difference:.2f}",
        }
        for row in differences(organisation)
    ]
    return _from_differences("inventory_valuation", rows)


def loan_schedule(organisation: Organisation) -> Result:
    from numo9.finance.tieout import differences

    rows = [{"loan": str(row.loan), **row.as_dict()} for row in differences(organisation)]
    return _from_differences("loan_schedule", rows)


def stripe_clearing(organisation: Organisation) -> Result:
    from numo9.payments.reconcile import clearing_report, connected_gateways

    gateways = connected_gateways(organisation)
    if not gateways:
        return Result("stripe_clearing", SKIPPED)
    rows = []
    for gateway in gateways:
        report = clearing_report(gateway)
        if Decimal(str(report["difference"])) != 0:
            rows.append(
                {
                    "account": report["account"],
                    "clearing": str(report["clearing_balance"]),
                    "stripe": str(report["stripe_before_fees"]),
                    "difference": f"{Decimal(str(report['difference'])):.2f}",
                }
            )
    return _from_differences("stripe_clearing", rows)


def tax_payment_status(organisation: Organisation) -> Result:
    from numo9.taxpayments.models import PaymentRoute, TaxPayment
    from numo9.taxproviders.interface import FINAL, ProviderError, get_provider

    with org_context(organisation):
        payments = list(
            TaxPayment.objects.filter(route=PaymentRoute.PROVIDER, deleted_at__isnull=True)
            .exclude(provider_ref="")
            .exclude(status__in=sorted(FINAL))
            .order_by("pk")
        )
    if not payments:
        return Result("tax_payment_status", SKIPPED)
    rows = []
    for payment in payments:
        try:
            theirs = get_provider(payment.provider_key).status(payment.provider_ref).status
        except ProviderError as error:
            theirs = f"error:{getattr(error, 'code', type(error).__name__)}"
        if theirs != payment.status:
            rows.append(
                {
                    "payment": str(payment.public_id),
                    "provider": payment.provider_key,
                    "numo9": payment.status,
                    "provider_status": theirs,
                    "difference": "0.00",
                }
            )
    if not rows:
        return Result("tax_payment_status", OK)
    return Result("tax_payment_status", FAILED, ZERO, rows)


CHECKS: dict[str, Callable[[Organisation], Result]] = {
    "trial_balance": trial_balance,
    "ar_ap_subledger": ar_ap_subledger,
    "ar_open_revisions": ar_open_revisions,
    "inventory_valuation": inventory_valuation,
    "loan_schedule": loan_schedule,
    "stripe_clearing": stripe_clearing,
    "tax_payment_status": tax_payment_status,
}


def check_organisation(
    organisation: Organisation, checks: Iterable[str] | None = None
) -> list[Result]:
    results = []
    for code in checks or CHECKS:
        try:
            results.append(CHECKS[code](organisation))
        except Exception as error:  # a broken check is reported, never read as "ok"
            logger.exception("integrity: %s failed to run for %s", code, organisation.pk)
            results.append(Result(code, ERROR, details=[{"error": type(error).__name__}]))
    return results


def checked_organisations() -> Any:
    """Every organisation somebody works in. Demo organisations nobody belongs to (the hidden
    demo templates, replaced templates, abandoned demos awaiting the purge) and cancelled ones
    with no member left (a retired training organisation) hold sample data only: they are left
    out, so a Sev-1 integrity alert always names books that matter."""
    from django.db.models import Q

    from numo9.tenancy.models import OrganisationMember, OrganisationStatus

    orphan_demos = Organisation.objects.filter(
        Q(is_demo=True) | Q(status=OrganisationStatus.CANCELLED)
    ).exclude(pk__in=OrganisationMember.objects.values("organisation_id"))
    return Organisation.objects.exclude(pk__in=orphan_demos.values("pk")).order_by("pk")


def run_all(
    organisations: Iterable[Organisation] | None = None, checks: Iterable[str] | None = None
) -> IntegrityRun:
    started = timezone.now()
    wanted = list(checks or CHECKS)
    found = organisations if organisations is not None else checked_organisations()
    rows: list[dict[str, Any]] = []
    for organisation in found:
        rows.extend(r.as_dict(organisation) for r in check_organisation(organisation, wanted))
    summary: dict[str, dict[str, int]] = {code: {} for code in wanted}
    for row in rows:
        bucket = summary[row["check"]]
        bucket[row["status"]] = bucket.get(row["status"], 0) + 1
    failures = sum(1 for row in rows if row["status"] in (FAILED, ERROR))
    run = IntegrityRun.objects.create(
        started_at=started,
        finished_at=timezone.now(),
        organisations=len({row["org"] for row in rows}),
        failures=failures,
        summary=summary,
        results=rows,
    )
    if failures:
        logger.error("integrity: %s failing check(s) in run %s", failures, run.pk)
    return run


def latest() -> IntegrityRun | None:
    return IntegrityRun.objects.order_by("-started_at").first()


def failures_by_check() -> dict[str, int]:
    """Failing results per check in the latest run (``numo9_integrity_failures``)."""
    run = latest()
    counts = dict.fromkeys(CHECKS, 0)
    if run is None:
        return counts
    for row in run.results:
        if row.get("status") in (FAILED, ERROR):
            counts[row["check"]] = counts.get(row["check"], 0) + 1
    return counts
