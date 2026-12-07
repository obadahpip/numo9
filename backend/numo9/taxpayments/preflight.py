"""The pre-flight check of a tax payment (G-09-T11, [EXTRA] E2) — what the review screen shows
before "Pay" (and what the pay service re-checks):

========================  ==========  ====================================================
check                     severity    when
========================  ==========  ====================================================
``program_account``       error       the program account is missing / invalid / of the
                                      wrong program (P-06-T06 validator, its message)
``amount``                error       nothing to pay, or more than the balance (the pay flow
                                      never overpays)
``period_locked``         error       the payment date is inside a locked period of the
                                      posting's module (A-05: Tax, Payroll or GL) — it could
                                      not be posted
``return_filed``          warning     the GST/HST / QST return isn't marked filed yet
``balance``               warning     the source account's ledger balance is below the amount
``approval``              info        over the person's A-03 limit for tax payments: the
                                      payment waits for an approver
``provider``              warning     the route's provider isn't healthy (the assisted route
                                      is offered)
========================  ==========  ====================================================

A passed check is ``ok`` with its own sentence. ``run(obligation, amount=None, source_account=None,
payment_date=None, user=None)`` → ``Preflight(checks, can_pay)``: ``can_pay`` is False only when
an error is present — warnings never block (G-09 rules: "warn not block"). Sentences follow the
§3.5 microcopy. Providers are reached through ``numo9.taxproviders.interface`` only.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from numo9.documents.formatting import format_money
from numo9.taxproviders.interface import ProviderError, parse_program_account, resolve_route
from numo9.tenancy.context import org_context

from .models import ZERO, ObligationKind, TaxObligation

OK, INFO, WARNING, ERROR = "ok", "info", "warning", "error"

#: The lock module a payment of each kind posts in (rules note §3).
LOCK_MODULE: dict[str, str] = {
    ObligationKind.GST_HST: "tax",
    ObligationKind.QST: "tax",
    ObligationKind.PAYROLL_REMITTANCE: "payroll",
    ObligationKind.PROV_PAYROLL: "payroll",
    ObligationKind.CORP_INSTALMENT: "gl",
    ObligationKind.CORP_BALANCE: "gl",
}


@dataclass(frozen=True)
class Check:
    key: str
    severity: str
    message: str
    help: str = ""

    def as_dict(self) -> dict[str, str]:
        return {
            "key": self.key,
            "severity": self.severity,
            "message": self.message,
            "help": self.help,
        }


@dataclass(frozen=True)
class Preflight:
    checks: list[Check] = field(default_factory=list)

    @property
    def can_pay(self) -> bool:
        return not any(check.severity == ERROR for check in self.checks)

    def by_key(self) -> dict[str, Check]:
        return {check.key: check for check in self.checks}

    def as_dict(self) -> dict[str, Any]:
        return {"can_pay": self.can_pay, "checks": [check.as_dict() for check in self.checks]}


def _money(value: Decimal) -> str:
    return str(format_money(value))


def program_account(obligation: TaxObligation) -> Check:
    try:
        account = parse_program_account(obligation.program_account, obligation=obligation.kind)
    except ValidationError as error:
        return Check(
            "program_account",
            ERROR,
            str(error.messages[0]),
            _("Fix the number on the Tax registrations page before paying."),
        )
    return Check(
        "program_account",
        OK,
        _("Program account %(account)s is valid.") % {"account": account.display},
    )


def amount_check(obligation: TaxObligation, amount: Decimal) -> Check:
    balance = Decimal(obligation.balance)
    if balance <= ZERO:
        return Check(
            "amount",
            ERROR,
            _("Nothing is owing on %(obligation)s.") % {"obligation": obligation.label},
        )
    if amount <= ZERO or amount > balance:
        return Check(
            "amount",
            ERROR,
            _("Pay more than 0.00 and at most the balance of %(balance)s.")
            % {"balance": _money(balance)},
            _("To pay more, record an overpayment or credit instead."),
        )
    return Check(
        "amount",
        OK,
        _("Paying %(amount)s of %(balance)s owing.")
        % {
            "amount": _money(amount),
            "balance": _money(balance),
        },
    )


def period_check(obligation: TaxObligation, day: dt.date, user: Any) -> Check:
    from numo9.orgsettings.locks import check_lock

    module = LOCK_MODULE[obligation.kind]
    violation = check_lock(obligation.organisation, module, day, user)
    if violation is None:
        return Check(
            "period_locked",
            OK,
            _("The payment date %(date)s is in an open period.") % {"date": day.isoformat()},
        )
    return Check(
        "period_locked",
        ERROR,
        _("The books are locked to %(lock)s: a payment dated %(date)s can't be posted.")
        % {"lock": violation.date.isoformat(), "date": day.isoformat()},
        _("Choose a later payment date, or ask someone who manages lock dates."),
    )


def return_check(obligation: TaxObligation) -> Check | None:
    if obligation.kind not in (ObligationKind.GST_HST, ObligationKind.QST):
        return None
    tax = _("GST/HST") if obligation.kind == ObligationKind.GST_HST else _("QST")
    span = f"{obligation.period_start} – {obligation.period_end}"
    if obligation.return_filed:
        return Check(
            "return_filed",
            OK,
            _("The %(tax)s return for %(period)s is filed.") % {"tax": tax, "period": span},
        )
    return Check(
        "return_filed",
        WARNING,
        _("The %(tax)s return for %(period)s isn't marked as filed yet.")
        % {"tax": tax, "period": span},
        _(
            "You can still pay, but the agency matches payments to returns — mark it filed "
            "first if you've submitted it."
        ),
    )


def balance_check(source_account: Any, amount: Decimal, day: dt.date) -> Check | None:
    if source_account is None:
        return None
    from numo9.banking.balances import ledger_balance

    balance = ledger_balance(source_account, as_of=day)
    if balance >= amount:
        return Check(
            "balance",
            OK,
            _("%(account)s shows %(balance)s in your books.")
            % {"account": source_account.display_name, "balance": _money(balance)},
        )
    return Check(
        "balance",
        WARNING,
        _("%(account)s shows %(balance)s in your books — less than this payment.")
        % {"account": source_account.display_name, "balance": _money(balance)},
        _("Pay anyway if the bank balance is higher, or choose another account."),
    )


def approval_check(obligation: TaxObligation, amount: Decimal, user: Any) -> Check | None:
    if not getattr(user, "is_authenticated", False):
        return None
    from numo9.rbac.approvals import effective_limit

    limit = effective_limit(user, "tax_payment", organisation=obligation.organisation)
    if limit is not None and amount <= limit:
        return Check(
            "approval",
            OK,
            _("Within your approval limit (%(limit)s).") % {"limit": _money(limit)},
        )
    return Check(
        "approval",
        INFO,
        _("This payment is over your approval limit: it will wait for an approver.")
        if limit is not None
        else _("You have no approval limit for tax payments: it will wait for an approver."),
        _("Someone else with a higher limit approves it before the money moves."),
    )


def provider_check(obligation: TaxObligation) -> Check:
    try:
        route = resolve_route(obligation.organisation)
    except ProviderError as error:
        return Check(
            "provider",
            WARNING,
            _("The payment provider isn't available (%(reason)s).") % {"reason": error.code},
            _("Pay on the CRA or Revenu Québec site and record the payment here."),
        )
    if route.provider is None:
        return Check(
            "provider",
            OK,
            _("Assisted route: you pay on the CRA or Revenu Québec site and record it here."),
        )
    with org_context(obligation.organisation):
        health = route.provider.health()
    if health.ok:
        return Check(
            "provider",
            OK,
            _("Payment route ready: %(message)s")
            % {"message": health.message or route.provider_key},
        )
    return Check(
        "provider",
        WARNING,
        _("The payment provider isn't responding. Nothing was charged."),
        _("Try again in a few minutes or pay on the CRA or Revenu Québec site and record it here."),
    )


def run(
    obligation: TaxObligation,
    *,
    amount: Decimal | None = None,
    source_account: Any = None,
    payment_date: dt.date | None = None,
    user: Any = None,
) -> Preflight:
    """Every check for paying ``amount`` (the balance by default) of ``obligation``."""
    from numo9.contacts.models import organisation_today

    value = Decimal(obligation.balance if amount is None else amount)
    day = payment_date or organisation_today(obligation.organisation)
    with org_context(obligation.organisation):
        checks = [
            program_account(obligation),
            amount_check(obligation, value),
            period_check(obligation, day, user),
            return_check(obligation),
            balance_check(source_account, value, day),
            approval_check(obligation, value, user),
            provider_check(obligation),
        ]
    return Preflight([check for check in checks if check is not None])
