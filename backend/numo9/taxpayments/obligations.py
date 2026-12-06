"""Obligation builders (G-09-T04 … T06) — ``TaxObligation`` rows from their sources.

Each builder reads its source and **upserts** one obligation per natural key, in the
organisation's context; it sets what the source knows — label, registration, program account,
period, due date, ``amount_due``, ``paid_elsewhere``, ``return_filed``, details — and **never**
``amount_paid`` (confirmed tax payments only, G-09-T17). ``refresh(organisation)`` runs them all
(``BUILDERS``) and returns the obligations touched.

- **GST/HST and QST** (T04, ``build_sales_tax``) — every filing period of the organisation's RT
  and QST registrations that has a return (the current version — the filed one, or the draft in
  progress): the amount due is the return's line **113 C** (GST34) / **213** (FPZ-500); negative =
  refund expected (never payable); ``return_filed`` tells the pre-flight; due date = the period's
  payment due date (G-03a). An obligation appears once the period's return is prepared (the
  return computes the lines); a stopped registration keeps its last period.
- **GST/HST instalments of annual filers** (G-09-T35, ``build_sales_tax``) — for an annual period
  of an RT registration, the quarterly instalments of G-03a (``tax.filing.instalments``: dates
  one month after each fiscal quarter, business-day rolled) with the amount G-03a left to G-09:
  the **prior-year method** — a quarter of the previous annual period's net tax (line **109** of
  its filed return), only when that net tax is **3,000.00 or more** (CRA instalment threshold);
  the cents left over by the division go on the last instalment. Natural key
  ``gst_hst_instalment:<period id>:<n>`` (``details.instalment`` = n); the annual return's 113 C
  already subtracts the instalments paid (line 110), so nothing is counted twice.
- **Payroll source deductions** (T05, ``build_payroll``) — every N-07 ``Remittance`` (CRA rows:
  CPP + CPP2 + EI, employee and employer, + income tax; Revenu Québec rows: QPP, QPIP, Québec
  tax, HSF) with something to remit: amount due = the remittance amount, due date = its
  (business-day rolled) due date — per remitter type, so an accelerated remitter has several a
  month —, the components in ``details`` (PD7A order) with the remitter type, gross payroll,
  employees and runs; ``paid_elsewhere`` = what the remittance shows paid beyond this
  obligation's tax payments (N-07's manual record).
- **Corporate tax** (T06, ``build_corporate``) — every G-08 computation with a **confirmed**
  version (year *N*): the **balance due** of year *N* (``corp_balance``: amount due = the total
  tax; paid elsewhere = every instalment / credit recorded for year *N* (G-08 step 7) except this
  obligation's own payments; due = G-08's balance due date) and the **instalments of year N+1**
  from the confirmed schedule (``corp_instalment``, one per due date; the year *N+1* payments
  recorded outside tax payments are allocated to them in due-date order). Program account: the
  organisation's RC registration.
- **Provincial payroll taxes** (T06, ``build_provincial_payroll``) — for each active
  ``ProvincialPayrollTax``: per calendar year with posted pay runs, the sum of its employer
  contribution items (N-03 codes, e.g. ``eht``), due on the configured day of the next year.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Iterable
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .models import ZERO, Agency, ObligationKind, TaxObligation

#: CRA: annual GST/HST filers pay quarterly instalments when the prior year's net tax is at least.
INSTALMENT_THRESHOLD = Decimal("3000.00")

#: The return line that holds the balance owing (positive) or the refund (negative).
BALANCE_LINES = {"rt": "113C", "qst": "213"}
KIND_OF = {"rt": ObligationKind.GST_HST, "qst": ObligationKind.QST}
AGENCY_OF = {"rt": Agency.CRA, "qst": Agency.RQ}


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value if value not in (None, "") else "0")).quantize(Decimal("0.01"))
    except ArithmeticError:
        return ZERO


def upsert(organisation: Any, natural_key: str, **values: Any) -> TaxObligation:
    """Create or update the obligation of ``natural_key`` — never its ``amount_paid``."""
    values.pop("amount_paid", None)
    with transaction.atomic():
        row = (
            TaxObligation.objects.select_for_update()
            .filter(natural_key=natural_key, deleted_at__isnull=True)
            .first()
        )
        if row is None:
            row = TaxObligation(organisation=organisation, natural_key=natural_key)
        old_amount = Decimal(row.amount_due) if row.pk is not None else None
        for field, value in values.items():
            setattr(row, field, value)
        row.refreshed_at = timezone.now()
        row.save()
        if old_amount is not None and old_amount != Decimal(row.amount_due):
            from .changes import amount_changed  # G-09-T21: scheduled payments → needs review

            amount_changed(row, old_amount)
    return row


def _period_label(kind: str, start: dt.date, end: dt.date) -> str:
    name = _("GST/HST") if kind == ObligationKind.GST_HST else _("QST")
    return _("%(tax)s — %(start)s to %(end)s") % {
        "tax": name,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }


def build_sales_tax(organisation: Any) -> list[TaxObligation]:
    """GST/HST and QST obligations (module docstring)."""
    from numo9.tax.models import FilingPeriod, ReturnStatus, TaxReturn

    touched: list[TaxObligation] = []
    with org_context(organisation):
        periods = (
            FilingPeriod.objects.filter(registration__type__in=list(BALANCE_LINES))
            .select_related("registration")
            .order_by("start")
        )
        for period in periods:
            if period.registration.type == "rt" and period.frequency == "annual":
                touched.extend(_gst_instalments(organisation, period))
            current = (
                TaxReturn.objects.filter(period=period, deleted_at__isnull=True)
                .order_by("-version")
                .first()
            )
            if current is None:
                continue
            registration = period.registration
            line = BALANCE_LINES[registration.type]
            kind = KIND_OF[registration.type]
            touched.append(
                upsert(
                    organisation,
                    f"{kind}:{period.public_id}",
                    kind=kind,
                    agency=AGENCY_OF[registration.type],
                    registration=registration,
                    program_account=registration.number,
                    label=_period_label(kind, period.start, period.end),
                    period_start=period.start,
                    period_end=period.end,
                    due_date=period.payment_due_date,
                    amount_due=money(current.lines.get(line)),
                    paid_elsewhere=ZERO,
                    return_filed=current.status in (ReturnStatus.FILED, ReturnStatus.AMENDED),
                    source_type="tax.filingperiod",
                    source_ref=str(period.public_id),
                    details={
                        "return": str(current.public_id),
                        "return_version": current.version,
                        "return_status": current.status,
                        "line": line,
                    },
                )
            )
    return touched


def _gst_instalments(organisation: Any, period: Any) -> list[TaxObligation]:
    """The quarterly GST/HST instalments of an annual period (module docstring)."""
    from numo9.tax.filing import Period, instalments
    from numo9.tax.models import FilingPeriod, ReturnStatus, TaxReturn

    previous = (
        FilingPeriod.objects.filter(registration=period.registration, end__lt=period.start)
        .order_by("-end")
        .first()
    )
    if previous is None:
        return []
    filed = (
        TaxReturn.objects.filter(
            period=previous,
            status__in=(ReturnStatus.FILED, ReturnStatus.AMENDED),
            deleted_at__isnull=True,
        )
        .order_by("-version")
        .first()
    )
    prior = money(filed.lines.get("109")) if filed is not None else ZERO
    if prior < INSTALMENT_THRESHOLD:
        return []
    dates = instalments(
        Period(start=period.start, end=period.end, frequency="annual", kind="regular")
    )
    if not dates:
        return []
    share = (prior / len(dates)).quantize(Decimal("0.01"), rounding="ROUND_DOWN")
    touched = []
    registration = period.registration
    for n, item in enumerate(dates, start=1):
        amount = share if n < len(dates) else prior - share * (len(dates) - 1)
        touched.append(
            upsert(
                organisation,
                f"gst_hst_instalment:{period.public_id}:{n}",
                kind=ObligationKind.GST_HST,
                agency=Agency.CRA,
                registration=registration,
                program_account=registration.number,
                label=_("GST/HST instalment %(n)s of 4 — %(start)s to %(end)s")
                % {
                    "n": n,
                    "start": item.quarter_start.isoformat(),
                    "end": item.quarter_end.isoformat(),
                },
                period_start=item.quarter_start,
                period_end=item.quarter_end,
                due_date=item.due_date,
                amount_due=amount,
                paid_elsewhere=ZERO,
                return_filed=True,  # instalments come before the return: nothing to warn about
                source_type="tax.filingperiod",
                source_ref=str(period.public_id),
                details={
                    "instalment": n,
                    "method": "prior_year",
                    "prior_period": str(previous.public_id),
                    "prior_net_tax": f"{prior:.2f}",
                },
            )
        )
    return touched


def _paid_beyond(organisation: Any, natural_key: str, source_paid: Decimal) -> Decimal:
    """What the source shows paid beyond this obligation's own (confirmed) tax payments."""
    current = (
        TaxObligation.objects.filter(natural_key=natural_key, deleted_at__isnull=True)
        .values_list("amount_paid", flat=True)
        .first()
    )
    return max(money(source_paid) - money(current or ZERO), ZERO)


def build_payroll(organisation: Any) -> list[TaxObligation]:
    """Payroll source-deduction obligations from the N-07 remittances (module docstring)."""
    from numo9.remittances.models import AGENCY_FIELDS, Remittance

    touched: list[TaxObligation] = []
    with org_context(organisation):
        rows = (
            Remittance.objects.filter(deleted_at__isnull=True)
            .select_related("registration")
            .order_by("due_date", "agency")
        )
        for remittance in rows:
            amount = money(remittance.amount)
            if amount <= ZERO and money(remittance.paid_amount) <= ZERO:
                continue
            key = f"{ObligationKind.PAYROLL_REMITTANCE}:{remittance.public_id}"
            rq = remittance.agency == Agency.RQ
            label = (
                _("Québec source deductions — %(start)s to %(end)s")
                if rq
                else _("Payroll source deductions — %(start)s to %(end)s")
            ) % {
                "start": remittance.period_start.isoformat(),
                "end": remittance.period_end.isoformat(),
            }
            touched.append(
                upsert(
                    organisation,
                    key,
                    kind=ObligationKind.PAYROLL_REMITTANCE,
                    agency=Agency.RQ if rq else Agency.CRA,
                    registration=remittance.registration,
                    program_account=remittance.registration.number,
                    label=label,
                    period_start=remittance.period_start,
                    period_end=remittance.period_end,
                    due_date=remittance.due_date,
                    amount_due=amount,
                    paid_elsewhere=_paid_beyond(organisation, key, remittance.paid_amount),
                    return_filed=True,
                    source_type="remittances.remittance",
                    source_ref=str(remittance.public_id),
                    details={
                        "remitter_type": remittance.remitter_type,
                        "components": {
                            field: f"{money(getattr(remittance, field)):.2f}"
                            for field in AGENCY_FIELDS[remittance.agency]
                        },
                        "gross_payroll": f"{money(remittance.gross_payroll):.2f}",
                        "employee_count": remittance.employee_count,
                        "run_count": remittance.run_count,
                    },
                )
            )
    return touched


def _rc_registration(organisation: Any) -> Any:
    from numo9.orgsettings.models import TaxRegistration

    return (
        TaxRegistration.objects.filter(type="rc", deleted_at__isnull=True)
        .order_by("-effective_from")
        .first()
    )


def _own_paid(keys: Iterable[str]) -> Decimal:
    total = ZERO
    for value in TaxObligation.objects.filter(
        natural_key__in=list(keys), deleted_at__isnull=True
    ).values_list("amount_paid", flat=True):
        total += money(value)
    return total


def _recorded(tax_year: int) -> Decimal:
    from numo9.corptax.models import InstalmentPayment

    total = ZERO
    for value in InstalmentPayment.objects.filter(
        tax_year=tax_year, deleted_at__isnull=True
    ).values_list("amount", flat=True):
        total += money(value)
    return total


def build_corporate(organisation: Any) -> list[TaxObligation]:
    """Corporate balance due and next year's instalments (module docstring)."""
    from numo9.corptax.models import TaxComputation

    touched: list[TaxObligation] = []
    with org_context(organisation):
        rc = _rc_registration(organisation)
        account = rc.number if rc is not None else ""
        computations = (
            TaxComputation.objects.filter(deleted_at__isnull=True, confirmed_version__isnull=False)
            .select_related("confirmed_version")
            .order_by("tax_year")
        )
        for computation in computations:
            steps = computation.confirmed_version.steps or {}
            year = int(computation.tax_year)
            balance = steps.get("balance", {})
            balance_key = f"{ObligationKind.CORP_BALANCE}:{year}"
            due = balance.get("due_date")
            if due:
                touched.append(
                    upsert(
                        organisation,
                        balance_key,
                        kind=ObligationKind.CORP_BALANCE,
                        agency=Agency.CRA,
                        registration=rc,
                        program_account=account,
                        label=_("Corporate tax balance — tax year %(year)s") % {"year": year},
                        period_start=computation.year_start,
                        period_end=computation.year_end,
                        due_date=dt.date.fromisoformat(due),
                        amount_due=money(balance.get("total_tax")),
                        paid_elsewhere=max(_recorded(year) - _own_paid([balance_key]), ZERO),
                        return_filed=True,
                        source_type="corptax.computation",
                        source_ref=str(computation.public_id),
                        details={
                            "tax_year": year,
                            "version": computation.confirmed_version.number,
                            "federal": balance.get("federal"),
                            "provincial": balance.get("provincial"),
                        },
                    )
                )
            schedule = steps.get("instalments", {}).get("schedule", []) or []
            next_year = year + 1
            keys = [
                f"{ObligationKind.CORP_INSTALMENT}:{next_year}:{item['due_date']}"
                for item in schedule
            ]
            pool = max(
                _recorded(next_year)
                - _own_paid([*keys, f"{ObligationKind.CORP_BALANCE}:{next_year}"]),
                ZERO,
            )
            frequency = steps.get("instalments", {}).get("frequency", "")
            for key, item in zip(keys, schedule, strict=True):
                amount = money(item.get("amount"))
                elsewhere = min(pool, amount)
                pool -= elsewhere
                day = dt.date.fromisoformat(item["due_date"])
                touched.append(
                    upsert(
                        organisation,
                        key,
                        kind=ObligationKind.CORP_INSTALMENT,
                        agency=Agency.CRA,
                        registration=rc,
                        program_account=account,
                        label=_("Corporate tax instalment — %(date)s (tax year %(year)s)")
                        % {"date": day.isoformat(), "year": next_year},
                        period_start=day,
                        period_end=day,
                        due_date=day,
                        amount_due=amount,
                        paid_elsewhere=elsewhere,
                        return_filed=True,
                        source_type="corptax.computation",
                        source_ref=str(computation.public_id),
                        details={
                            "tax_year": next_year,
                            "based_on_year": year,
                            "frequency": frequency,
                        },
                    )
                )
    return touched


def build_provincial_payroll(organisation: Any) -> list[TaxObligation]:
    """Provincial payroll tax obligations (module docstring)."""
    from django.db.models import Sum

    from numo9.payroll.models import PayItemKind, PayRun, PayRunItem

    from .models import ProvincialPayrollTax

    touched: list[TaxObligation] = []
    with org_context(organisation):
        for tax in ProvincialPayrollTax.objects.filter(active=True, deleted_at__isnull=True):
            codes = [str(code) for code in (tax.item_codes or [])]
            runs = PayRun.objects.filter(deleted_at__isnull=True, journal__isnull=False)
            years = sorted({day.year for day in runs.values_list("pay_date", flat=True)})
            for year in years:
                total = PayRunItem.objects.filter(
                    line__run__in=runs.filter(pay_date__year=year),
                    kind=PayItemKind.EMPLOYER,
                    code__in=codes,
                ).aggregate(total=Sum("amount"))["total"]
                amount = money(total)
                if amount <= ZERO:
                    continue
                touched.append(
                    upsert(
                        organisation,
                        f"{ObligationKind.PROV_PAYROLL}:{tax.jurisdiction}:{tax.pk}:{year}",
                        kind=ObligationKind.PROV_PAYROLL,
                        agency=Agency.RQ if tax.jurisdiction == "QC" else Agency.CRA,
                        registration=None,
                        program_account=tax.account_number,
                        label=_("%(name)s — %(year)s") % {"name": tax.name, "year": year},
                        period_start=dt.date(year, 1, 1),
                        period_end=dt.date(year, 12, 31),
                        due_date=dt.date(year + 1, tax.due_month, tax.due_day),
                        amount_due=amount,
                        paid_elsewhere=ZERO,
                        return_filed=True,
                        source_type="taxpayments.provincialpayrolltax",
                        source_ref=str(tax.public_id),
                        details={"jurisdiction": tax.jurisdiction, "item_codes": codes},
                    )
                )
    return touched


Builder = Callable[[Any], list[TaxObligation]]

#: Every builder, in order.
BUILDERS: dict[str, Builder] = {
    "sales_tax": build_sales_tax,
    "payroll": build_payroll,
    "corporate": build_corporate,
    "provincial_payroll": build_provincial_payroll,
}


def refresh(organisation: Any, kinds: Iterable[str] | None = None) -> list[TaxObligation]:
    """Run the builders (all, or the named ones) for the organisation; the obligations touched."""
    wanted = set(kinds) if kinds is not None else None
    touched: list[TaxObligation] = []
    for name, builder in BUILDERS.items():
        if wanted is None or name in wanted:
            touched.extend(builder(organisation))
    return touched
