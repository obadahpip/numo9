"""Loader — bank accounts (T-01-T41, first part): every imported bank-type account gets its F-01
bank account profile (``banks.bank_for``: chequing, savings, cash, credit card, line of credit,
loan — from its name and place), before anything is paid or received through it."""

from __future__ import annotations

from typing import Any

from numo9.banking.models import BankAccount
from numo9.ledger.models import Account

from ..dryrun import LoaderReport
from ..models import ImportBatch
from . import common
from .banks import bank_for

NAME = "bank_accounts"
EXPORT_TYPES: tuple[str, ...] = ()
ORDER = 15
EXTERNAL_TYPE = "bank_account"


def run(batch: ImportBatch, context: dict[str, Any]) -> LoaderReport:
    report = LoaderReport(NAME)
    person = common.person(batch, context)
    from ..models import ExternalRef

    codes = {
        ref.target_id: ref.external_id
        for ref in ExternalRef.objects.filter(external_type="account", batch=batch)
    }
    for account in Account.objects.filter(is_bank=True, public_id__in=list(codes)):
        existed = BankAccount._base_manager.filter(gl_account=account).exists()
        try:
            with common.attributed(batch, None, account=account.code):
                bank = bank_for(account, user=person)
        except Exception as error:  # noqa: BLE001 - reported for this account
            report.reject("", None, f"{account}: {common.reason_of(error)}")
            continue
        if bank is not None:
            common.link(batch, bank, EXTERNAL_TYPE, codes[str(account.public_id)])
            report.add("skip" if existed else "create")
    return report
