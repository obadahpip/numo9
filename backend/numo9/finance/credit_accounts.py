"""The accounts credit-terms postings go to (FN-04): interest income (interest charged to
customers, FN-04-T07), interest expense and penalties (supplier interest, FN-04-T08), discount
received and discount allowed (the early-payment discounts E-07 posts).

``account_for(organisation, role)`` — the organisation's account for ``role``: the one mapped in
the Finance settings (FN-04-T11), else the chart's default:

- interest income — the chart's interest income account (GIFI 8090–8103, other income /
  revenue, the template's 4500; the lookup FN-01 uses for loan interest), else the D-07 late-fee
  policy's fee income account;
- interest expense — the chart's interest expense account (GIFI 8710–8714, the template's 6050);
- penalties — the interest expense account (the not-deductible flag still travels with the bill);
- discount received / allowed — the E-07 system accounts *Purchase discounts received* /
  *Sales discounts given* when the chart has them.

The mapping (FN-04-T11) is saved by ``save_mapping`` (types checked per role by
``account_problem``, audited); the discount mapping also routes E-07's own discount postings
(``mapped_discount``, the hook of ``ledger.template.discount_account``).

``require_account`` refuses with a named error (``finance.credit_terms.no_account``) when there is
none, so a run never posts to a guessed account.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext as _

from numo9.ledger.models import LedgerError
from numo9.tenancy.context import org_context

INTEREST_INCOME = "interest_income"
INTEREST_EXPENSE = "interest_expense"
PENALTY = "penalty"
DISCOUNT_RECEIVED = "discount_received"
DISCOUNT_ALLOWED = "discount_allowed"
ROLES = (DISCOUNT_RECEIVED, DISCOUNT_ALLOWED, INTEREST_INCOME, INTEREST_EXPENSE, PENALTY)


class CreditTermsRefused(LedgerError):
    """A credit-terms action that can't be done (``code`` names why)."""


def role_label(role: str) -> str:
    return {
        INTEREST_INCOME: _("interest income"),
        INTEREST_EXPENSE: _("interest expense"),
        PENALTY: _("penalties (not deductible)"),
        DISCOUNT_RECEIVED: _("discount received"),
        DISCOUNT_ALLOWED: _("discount allowed"),
    }[role]


def _by_spec(organisation: Any, spec: Any) -> Any:
    from numo9.ledger.models import Account, AccountStatus
    from numo9.ledger.tree import is_leaf

    rows = list(
        Account._base_manager.filter(
            organisation_id=organisation.pk,
            deleted_at__isnull=True,
            status=AccountStatus.ACTIVE,
            gifi_id__in=spec.gifi_codes,
            subtype__in=spec.subtypes,
            system_role="",
        )
    )
    rows.sort(key=lambda a: (a.code != spec.code, spec.gifi_codes.index(a.gifi_id), a.code))
    for account in rows:
        if not account.is_bank and is_leaf(account):
            return account
    return None


def default_account(organisation: Any, role: str) -> Any:
    """The chart's default account for ``role`` (module docstring), or None."""
    from numo9.ledger.models import Account, SystemRole

    from .provisioning import INTEREST_EXPENSE as EXPENSE_SPEC
    from .provisioning import INTEREST_INCOME as INCOME_SPEC

    with org_context(organisation):
        if role == INTEREST_INCOME:
            found = _by_spec(organisation, INCOME_SPEC)
            if found is None:
                from numo9.sales.late_fees import policy_of

                policy = policy_of(organisation)
                found = policy.fee_account if policy is not None else None
            return found
        if role in (INTEREST_EXPENSE, PENALTY):
            return _by_spec(organisation, EXPENSE_SPEC)
        system_role = {
            DISCOUNT_RECEIVED: SystemRole.PURCHASE_DISCOUNTS,
            DISCOUNT_ALLOWED: SystemRole.SALES_DISCOUNTS,
        }[role]
        return Account._base_manager.filter(
            organisation_id=organisation.pk, system_role=system_role, deleted_at__isnull=True
        ).first()


#: The FinanceSettings field of each role (FN-04-T11).
FIELDS = {role: f"{role}_account" for role in ROLES}
#: The account types each role accepts: income for interest income; a contra account (cost of
#: sales / expense or revenue) for the discounts; an expense for interest and penalties.
TYPES = {
    DISCOUNT_RECEIVED: ("expense", "revenue"),
    DISCOUNT_ALLOWED: ("revenue", "expense"),
    INTEREST_INCOME: ("revenue",),
    INTEREST_EXPENSE: ("expense",),
    PENALTY: ("expense",),
}


def _settings(organisation: Any) -> Any:
    from .models import FinanceSettings

    return FinanceSettings._base_manager.filter(
        organisation_id=organisation.pk, deleted_at__isnull=True
    ).first()


def mapped_account(organisation: Any, role: str) -> Any:
    """The active account mapped for ``role`` in the Finance settings (FN-04-T11), or None — an
    account archived since it was mapped falls back to the default."""
    from numo9.ledger.models import AccountStatus

    found = _settings(organisation)
    account = getattr(found, FIELDS[role], None) if found is not None else None
    if account is None or account.status != AccountStatus.ACTIVE or account.deleted_at:
        return None
    return account


def mapped_discount(organisation: Any, side: str) -> Any:
    """The hook E-07's ``ledger.template.discount_account`` asks first (registered by the
    finance app): the mapped discount received (bills) / allowed (invoices) account, or None."""
    return mapped_account(
        organisation, DISCOUNT_RECEIVED if side == "purchase" else DISCOUNT_ALLOWED
    )


def account_problem(
    organisation: Any, role: str, account: Any, *, parent: bool | None = None
) -> str | None:
    """Why ``account`` can't be mapped to ``role`` (a translated sentence), or None. ``parent``
    — whether the account has children, when the caller knows (lists check many accounts)."""
    from numo9.ledger.models import AccountStatus, AccountType, SystemRole
    from numo9.ledger.tree import is_leaf

    if account.organisation_id != organisation.pk or account.deleted_at:
        return str(_("Choose an account of this organisation."))
    if account.status != AccountStatus.ACTIVE:
        return str(_("%(account)s is archived.") % {"account": account})
    if parent is None:
        parent = not is_leaf(account)
    if account.is_bank or parent:
        return str(_("Choose an account that takes postings (not a bank or a parent account)."))
    discounts = (SystemRole.SALES_DISCOUNTS, SystemRole.PURCHASE_DISCOUNTS)
    if account.system_role and account.system_role not in discounts:
        return str(_("%(account)s is a control account.") % {"account": account})
    if role in (INTEREST_INCOME, INTEREST_EXPENSE, PENALTY) and account.system_role in discounts:
        return str(_("Interest can't post to an early-payment discount account."))
    if account.type not in TYPES[role]:
        labels = ", ".join(str(AccountType(t).label).lower() for t in TYPES[role])
        return str(_("Choose an account of type: %(types)s.") % {"types": labels})
    return None


def save_mapping(organisation: Any, changes: dict[str, Any], user: Any = None) -> Any:
    """Map accounts to roles (``{role: Account or None}``; None = back to the default) in the
    Finance settings, audited; refuses with ``{field: message}`` errors (``ValidationError``)."""
    from django.core.exceptions import ValidationError
    from django.db import transaction

    from numo9.ledger.renumber import acting_as

    from .accruals import finance_settings

    errors = mapping_errors(organisation, changes)
    if errors:
        raise ValidationError(errors)
    person = user if getattr(user, "is_authenticated", False) else None
    with org_context(organisation), transaction.atomic(), acting_as(person):
        found = finance_settings(organisation)
        fields = []
        for role, account in changes.items():
            setattr(found, FIELDS[role], account)
            fields.append(FIELDS[role])
        if fields:
            found.save(update_fields=[*fields, "updated_at"])
        return found


def mapping_errors(organisation: Any, changes: dict[str, Any]) -> dict[str, str]:
    """``{role: why}`` for every mapping in ``changes`` that can't be saved (``save_mapping``)."""
    errors: dict[str, str] = {}
    for role, account in changes.items():
        if role not in ROLES:
            errors[role] = str(_("Unknown account role."))
        elif account is not None:
            problem = account_problem(organisation, role, account)
            if problem:
                errors[role] = problem
    discounts = {changes.get(r) for r in (DISCOUNT_RECEIVED, DISCOUNT_ALLOWED)} - {None}
    for role in (INTEREST_INCOME, INTEREST_EXPENSE, PENALTY):
        if changes.get(role) is not None and changes[role] in discounts:
            errors.setdefault(
                role, str(_("Interest can't post to an early-payment discount account."))
            )
    return errors


def account_for(organisation: Any, role: str) -> Any:
    """The account ``role`` posts to: mapped, else the default (module docstring)."""
    return mapped_account(organisation, role) or default_account(organisation, role)


def is_discount_account(organisation: Any, account: Any) -> bool:
    """An early-payment discount account (E-07's system accounts or the mapped ones)."""
    from numo9.ledger.models import SystemRole

    if account is None:
        return False
    if account.system_role in (SystemRole.SALES_DISCOUNTS, SystemRole.PURCHASE_DISCOUNTS):
        return True
    mapped = {mapped_account(organisation, r) for r in (DISCOUNT_RECEIVED, DISCOUNT_ALLOWED)}
    return account in mapped - {None}


def require_account(organisation: Any, role: str) -> Any:
    """The account ``role`` posts to, or a named refusal. FN-04-T09: interest never posts to an
    early-payment discount account — E-07 is the only poster of discounts, so FN-04 postings
    can't add to (or be mistaken for) them."""
    found = account_for(organisation, role)
    if found is None:
        raise CreditTermsRefused(
            _("Choose the %(role)s account in the credit terms settings."),
            code="finance.credit_terms.no_account",
            params={"role": role_label(role)},
        )
    if role in (INTEREST_INCOME, INTEREST_EXPENSE, PENALTY) and is_discount_account(
        organisation, found
    ):
        raise CreditTermsRefused(
            _(
                "Interest can't post to %(account)s: it is an early-payment discount account. "
                "Choose another %(role)s account."
            ),
            code="finance.credit_terms.discount_account",
            params={"account": str(found), "role": role_label(role)},
        )
    return found
