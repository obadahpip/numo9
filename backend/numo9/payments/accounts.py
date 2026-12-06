"""The accounts online payments post to (P-01-T08, ADR-0020).

When an **organisation** connects Stripe, ``ensure_accounts(gateway)`` sets up — once — the
mapping its postings use:

- **Stripe Clearing** — a bank account of type *Clearing* (F-01: asset, Bank sub-type, code from
  1000–1099). Customer payments land here (Dr Stripe Clearing / Cr AR, P-02) until Stripe pays
  them out (Dr bank / Dr fees / Cr Stripe Clearing, P-01-T09). A clearing bank account already
  named "Stripe Clearing" is reused.
- **Payment processing fees** — the template row ``ca_v1:6040`` (C-01 template, GIFI 8716,
  exempt purchases): the organisation's account created from that row (found by
  ``Account.template_ref``, whatever its code is now), else created from it at 6040 or the next
  free code.
- **Payouts bank account** — the organisation's only chequing account when it has exactly one;
  otherwise left empty for the owner to choose (the payout handler waits for it).

Accounts are found by their identity (bank-account row, template reference), never by code:
renumbering them in the chart (C-01) changes nothing, and calling ``ensure_accounts`` again never
creates a second one. ``set_mapping(gateway, clearing=…, fee=…, payout=…)`` changes the mapping
(Settings ▸ Payments): the clearing account must be a Clearing bank account, the fee account an
active expense account, the payout account a non-clearing bank account; archived accounts are
refused. Changing the mapping never rewrites posted journals.
"""

from __future__ import annotations

from typing import Any

from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from numo9.banking.models import BankAccount, BankAccountType
from numo9.banking.services import create_bank_account
from numo9.i18n.errors import CatalogueError, define
from numo9.ledger.models import Account, AccountStatus, AccountType
from numo9.ledger.renumber import acting_as
from numo9.ledger.template import DEFAULT_TEMPLATE, _account_from_row, get_template
from numo9.tenancy.context import org_context

from .models import PaymentGatewayAccount

CLEARING_NAME = "Stripe Clearing"
FEE_ROW = "6040"

CLEARING_INVALID = define(
    "payments.mapping.clearing_invalid",
    gettext_lazy("Choose a bank account of type Clearing for Stripe payments."),
)
FEE_INVALID = define(
    "payments.mapping.fee_invalid",
    gettext_lazy("Choose an active expense account for Stripe's processing fees."),
)
PAYOUT_INVALID = define(
    "payments.mapping.payout_invalid",
    gettext_lazy("Choose the bank account Stripe pays out to (not a clearing account)."),
)
NO_BOOKS = define(
    "payments.mapping.no_books",
    gettext_lazy("Only an organisation's Stripe account posts to a chart of accounts."),
)


def _province(organisation: Any) -> str:
    from numo9.orgsettings.service import get_settings

    return get_settings(organisation).physical_province or "ON"


def fee_account_of(organisation: Any, actor: Any = None) -> Account:
    """The organisation's account of template row 6040, created from the row when missing."""
    template = get_template(DEFAULT_TEMPLATE)
    ref = f"{template.key}:{FEE_ROW}"
    with org_context(organisation), acting_as(actor), transaction.atomic():
        found = (
            Account._base_manager.filter(
                organisation=organisation, template_ref=ref, deleted_at__isnull=True
            )
            .order_by("id")
            .first()
        )
        if found is not None:
            return found
        row = next(r for r in template.accounts if r.code == FEE_ROW)
        taken = {
            c.lower()
            for c in Account._base_manager.filter(organisation=organisation).values_list(
                "code", flat=True
            )
        }
        code = row.code
        while code.lower() in taken:
            code = str(int(code) + 1)
        account = _account_from_row(organisation, row, template, _province(organisation), code)
        account.created_by = actor if getattr(actor, "is_authenticated", False) else None
        account.save()
        return account


def clearing_account_of(organisation: Any, actor: Any = None, currency: str = "CAD") -> BankAccount:
    """The organisation's "Stripe Clearing" bank account, created (type Clearing) when missing."""
    with org_context(organisation):
        found = BankAccount.objects.filter(
            type=BankAccountType.CLEARING,
            display_name__iexact=CLEARING_NAME,
            deleted_at__isnull=True,
        ).first()
        if found is not None:
            return found
        return create_bank_account(
            organisation,
            type=BankAccountType.CLEARING,
            display_name=CLEARING_NAME,
            institution="Stripe",
            currency=currency,
            user=actor,
        )


def default_payout_account(organisation: Any) -> BankAccount | None:
    with org_context(organisation):
        chequing = list(
            BankAccount.objects.pickable().filter(type=BankAccountType.CHEQUING).order_by("id")[:2]
        )
    return chequing[0] if len(chequing) == 1 else None


def ensure_accounts(gateway: PaymentGatewayAccount, actor: Any = None) -> PaymentGatewayAccount:
    """Set up the clearing, fee and payout mapping of an organisation's gateway (once)."""
    organisation = gateway.organisation
    if organisation is None:
        return gateway  # a practice's account: no chart of accounts in Numo9 (P-03 decides)
    with org_context(organisation), transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=gateway.pk)
        changed = []
        if row.clearing_account_id is None:
            row.clearing_account = clearing_account_of(organisation, actor, row.default_currency)
            changed.append("clearing_account")
        if row.fee_account_id is None:
            row.fee_account = fee_account_of(organisation, actor)
            changed.append("fee_account")
        if row.payout_account_id is None:
            payout = default_payout_account(organisation)
            if payout is not None:
                row.payout_account = payout
                changed.append("payout_account")
        if changed:
            row.save(update_fields=[*changed, "updated_at"])
    return row


def set_mapping(
    gateway: PaymentGatewayAccount,
    *,
    clearing: BankAccount | None = None,
    fee: Account | None = None,
    payout: BankAccount | None = None,
) -> PaymentGatewayAccount:
    """Change the mapping (module docstring); only the accounts given change."""
    organisation = gateway.organisation
    if organisation is None:
        raise CatalogueError(NO_BOOKS)
    with org_context(organisation), transaction.atomic():
        row = PaymentGatewayAccount.objects.select_for_update().get(pk=gateway.pk)
        changed = []
        if clearing is not None:
            if (
                clearing.organisation_id != organisation.pk
                or clearing.type != BankAccountType.CLEARING
                or clearing.is_archived
                or clearing.deleted_at is not None
            ):
                raise CatalogueError(CLEARING_INVALID)
            row.clearing_account = clearing
            changed.append("clearing_account")
        if fee is not None:
            if (
                fee.organisation_id != organisation.pk
                or fee.type != AccountType.EXPENSE
                or fee.status != AccountStatus.ACTIVE
                or fee.deleted_at is not None
            ):
                raise CatalogueError(FEE_INVALID)
            row.fee_account = fee
            changed.append("fee_account")
        if payout is not None:
            if (
                payout.organisation_id != organisation.pk
                or payout.type == BankAccountType.CLEARING
                or payout.is_archived
                or payout.deleted_at is not None
            ):
                raise CatalogueError(PAYOUT_INVALID)
            row.payout_account = payout
            changed.append("payout_account")
        if changed:
            row.save(update_fields=[*changed, "updated_at"])
        if payout is not None:
            from .payouts import post_pending_payouts

            post_pending_payouts(row)  # payouts that waited for this account (P-01-T09)
    return row


def mapping_of(gateway: PaymentGatewayAccount) -> dict[str, Any]:
    """The mapping as the API shows it (ids, codes, names)."""

    def bank(account: BankAccount | None) -> dict[str, Any] | None:
        if account is None:
            return None
        return {
            "id": str(account.public_id),
            "code": account.gl_account.code,
            "name": account.display_name,
        }

    fee = gateway.fee_account
    return {
        "clearing_account": bank(gateway.clearing_account),
        "fee_account": (
            None if fee is None else {"id": str(fee.public_id), "code": fee.code, "name": fee.name}
        ),
        "payout_account": bank(gateway.payout_account),
        "explanation": _(
            "Payments land in the clearing account until Stripe pays them out; payouts post to "
            "the payouts bank account with Stripe's fees as an expense."
        ),
    }
