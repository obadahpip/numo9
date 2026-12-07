"""``manage.py rotate_payment_keys`` (P-01-T05): replace a Standard account's own Stripe key.

    manage.py rotate_payment_keys --gateway <gateway public id>   (new key on standard input)
    manage.py rotate_payment_keys --list

The new key is read from **standard input** (never an argument: it would land in the shell
history and the process list), must be a secret or restricted key of the server's mode, and is
verified with Stripe before it replaces the old one: it must open the same connected account. It is
stored only in the encrypted field; nothing prints it (the account id is masked). ``--list`` shows
the active accounts that hold their own key. Re-wrapping every stored key under a new
field-encryption key is ``manage.py rotate_field_encryption`` (S-03).

Runbook: roll the key in the organisation's Stripe dashboard, run this command with the new key,
check the status refresh succeeds, then expire the old key at Stripe.
"""

from __future__ import annotations

import sys
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from numo9.i18n.errors import CatalogueError
from numo9.payments.config import key_mode, store_account_key
from numo9.payments.errors import GatewayError
from numo9.payments.gateway import StripeConnectGateway
from numo9.payments.models import PaymentGatewayAccount


class Command(BaseCommand):
    help = "Replace the own Stripe key of a Standard gateway account (key read from stdin)."
    stealth_options = ("stdin",)

    def add_arguments(self, parser: CommandParser) -> None:
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument("--gateway", help="Public id of the gateway account")
        group.add_argument("--list", action="store_true", help="Accounts holding their own key")

    def handle(self, *args: Any, **options: Any) -> None:
        if options["list"]:
            rows = PaymentGatewayAccount.objects.filter(disconnected_at__isnull=True)
            held = [row for row in rows if row.secret_key]
            for each in held:
                self.stdout.write(f"{each.public_id} {each.masked_account} {each.mode}")
            self.stdout.write(f"{len(held)} account(s) hold their own key")
            return
        row = PaymentGatewayAccount.objects.filter(
            public_id=options["gateway"], disconnected_at__isnull=True
        ).first()
        if row is None or not row.stripe_account_id:
            raise CommandError("No active connected gateway account with that id.")
        key = (options.get("stdin") or sys.stdin).readline().strip()
        if key_mode(key) is None:
            raise CommandError("That isn't a Stripe secret or restricted key; nothing was changed.")
        try:
            seen = StripeConnectGateway(secret_key=key).whoami()
        except GatewayError as error:
            raise CommandError(f"Stripe refused the key: {error.reason}") from error
        if str(seen.get("id") or "") != row.stripe_account_id:
            raise CommandError("The key opens another Stripe account; nothing was changed.")
        try:
            store_account_key(row, key)
        except CatalogueError as error:
            raise CommandError(str(error.detail)) from error
        self.stdout.write(f"key replaced for {row.masked_account} ({row.mode})")
