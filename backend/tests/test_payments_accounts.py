"""P-01-T08 — Stripe Clearing and Payment processing fees on connect, mapped by the C-01 template
row; editable mapping. Acceptance: the accounts exist once and can be renumbered.

Covers: connecting an organisation creates a "Stripe Clearing" bank account of type Clearing
(asset / Bank, 10xx code) and maps the template's Payment processing fees account (template row
ca_v1:6040, GIFI 8716) and the only chequing account as the payouts account; connecting again,
or calling ``ensure_accounts`` again, creates nothing new; renumbering the clearing and fee
accounts keeps the mapping and still creates nothing; a chart without the 6040 row (or whose 6040
code is taken) gets it from the template at the next free code; an existing clearing account named
Stripe Clearing is reused; two chequing accounts → payouts left for the owner; the mapping can be
changed to valid accounts and refuses a non-clearing clearing account, a non-expense or archived
fee account, a clearing payout account and another organisation's account; practices have no
mapping.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from django.test import override_settings
from django.utils import timezone

from numo9.banking.models import BankAccount
from numo9.banking.services import create_bank_account
from numo9.i18n.errors import CatalogueError
from numo9.ledger.models import Account
from numo9.ledger.renumber import renumber_account
from numo9.payments.accounts import ensure_accounts, mapping_of, set_mapping
from numo9.payments.onboarding import connect
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Practice
from tests.payments_helpers import FAKE_PATH, FakeConnectGateway, owned_org

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def fake() -> Iterator[None]:
    FakeConnectGateway.reset()
    with override_settings(NUMO9_CONNECT_GATEWAY=FAKE_PATH):
        yield


def books(chequing: int = 1) -> tuple[Any, Any]:
    org, owner = owned_org()
    for n in range(chequing):
        create_bank_account(org, type="chequing", display_name=f"Operating {n + 1}", user=owner)
    return org, owner


def counts(org: Any) -> tuple[int, int]:
    with org_context(org):
        return (
            BankAccount.objects.filter(type="clearing", deleted_at__isnull=True).count(),
            Account.objects.filter(template_ref="ca_v1:6040").count(),
        )


def test_connect_creates_the_accounts_once() -> None:
    org, owner = books()
    gateway = connect(org, owner)
    with org_context(org):
        clearing = gateway.clearing_account
        assert clearing is not None
        assert (clearing.type, clearing.display_name, clearing.institution) == (
            "clearing",
            "Stripe Clearing",
            "Stripe",
        )
        ledger = clearing.gl_account
        assert (ledger.type, ledger.subtype, ledger.is_bank) == ("asset", "bank", True)
        assert 1000 <= int(ledger.code) <= 1099
        fee = gateway.fee_account
        assert fee is not None
        assert (fee.code, fee.name, fee.type, fee.gifi_id) == (
            "6040",
            "Payment processing fees",
            "expense",
            "8716",
        )
        assert gateway.payout_account is not None
        assert gateway.payout_account.display_name == "Operating 1"
    assert counts(org) == (1, 1)
    again = connect(org, owner)
    ensure_accounts(again, owner)
    assert counts(org) == (1, 1)
    assert (again.clearing_account_id, again.fee_account_id) == (
        gateway.clearing_account_id,
        gateway.fee_account_id,
    )
    mapping = mapping_of(again)
    assert mapping["fee_account"]["code"] == "6040"
    assert mapping["clearing_account"]["name"] == "Stripe Clearing"


def test_the_accounts_can_be_renumbered() -> None:
    org, owner = books()
    gateway = connect(org, owner)
    with org_context(org):
        renumber_account(gateway.fee_account, "6045", actor=owner)  # type: ignore[arg-type]
        renumber_account(gateway.clearing_account.gl_account, "1095", actor=owner)  # type: ignore[union-attr]
    gateway.refresh_from_db()
    again = ensure_accounts(gateway, owner)
    with org_context(org):
        assert again.fee_account.code == "6045"  # type: ignore[union-attr]
        assert again.clearing_account.gl_account.code == "1095"  # type: ignore[union-attr]
    assert counts(org) == (1, 1)


def test_the_fee_account_comes_from_the_template_when_missing() -> None:
    org, owner = books()
    with org_context(org):
        fee = Account.objects.get(template_ref="ca_v1:6040")
        fee.template_ref = ""
        fee.save()  # an older chart without the row: 6040 is taken by another account
    gateway = connect(org, owner)
    with org_context(org):
        assert gateway.fee_account.code == "6041"  # type: ignore[union-attr]
        assert gateway.fee_account.template_ref == "ca_v1:6040"  # type: ignore[union-attr]


def test_an_existing_clearing_account_is_reused_and_two_chequing_need_a_choice() -> None:
    org, owner = books(chequing=2)
    existing = create_bank_account(org, type="clearing", display_name="Stripe clearing")
    gateway = connect(org, owner)
    assert gateway.clearing_account_id == existing.pk
    assert gateway.payout_account is None
    assert counts(org)[0] == 1


def test_the_mapping_is_editable_and_validated() -> None:
    org, owner = books()
    gateway = connect(org, owner)
    other_clearing = create_bank_account(org, type="clearing", display_name="Old processor")
    savings = create_bank_account(org, type="savings", display_name="Savings")
    with org_context(org):
        bank_charges = Account.objects.get(code="6030")
        revenue = Account.objects.filter(type="revenue").first()
    changed = set_mapping(gateway, clearing=other_clearing, fee=bank_charges, payout=savings)
    assert (changed.clearing_account_id, changed.fee_account_id, changed.payout_account_id) == (
        other_clearing.pk,
        bank_charges.pk,
        savings.pk,
    )

    def refused(code: str, **kwargs: Any) -> None:
        with pytest.raises(CatalogueError) as error:
            set_mapping(gateway, **kwargs)
        assert error.value.get_codes() == code

    refused("payments.mapping.clearing_invalid", clearing=savings)
    refused("payments.mapping.fee_invalid", fee=revenue)
    refused("payments.mapping.payout_invalid", payout=other_clearing)
    with org_context(org):
        bank_charges.status = "archived"
        bank_charges.archived_at = timezone.now()
        bank_charges.save()
    refused("payments.mapping.fee_invalid", fee=bank_charges)
    stranger, _ = books()
    with org_context(stranger):
        their_savings = create_bank_account(stranger, type="savings", display_name="Theirs")
    refused("payments.mapping.payout_invalid", payout=their_savings)


def test_practices_have_no_mapping() -> None:
    practice = Practice.objects.create(name="Lakeshore CPA")
    gateway = connect(practice, None, email="admin@lakeshore.ca")
    assert ensure_accounts(gateway) == gateway and gateway.clearing_account is None
    with pytest.raises(CatalogueError) as error:
        set_mapping(gateway, fee=None)
    assert error.value.get_codes() == "payments.mapping.no_books"
