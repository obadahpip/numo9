"""``manage.py seed_review_account`` (Y-04-T09) — create or refresh the App Review demo.

The reviewers' addresses and passwords come from the environment (the secret store / CI
secrets), never from the command line or the repository::

    NUMO9_REVIEW_OWNER_EMAIL     NUMO9_REVIEW_OWNER_PASSWORD
    NUMO9_REVIEW_EMPLOYEE_EMAIL  NUMO9_REVIEW_EMPLOYEE_PASSWORD

Idempotent: the first run creates the demo organisation and both accounts, every later run
resets the same organisation to the seed and refreshes the accounts (``numo9.demo.review``).
Prints the organisation's public id and the pristine hash; never a password.
"""

from __future__ import annotations

import os
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from numo9.demo.review import ReviewAccountError, ReviewCredentials, seed_review_account

ENV = {
    "owner": ("NUMO9_REVIEW_OWNER_EMAIL", "NUMO9_REVIEW_OWNER_PASSWORD"),
    "employee": ("NUMO9_REVIEW_EMPLOYEE_EMAIL", "NUMO9_REVIEW_EMPLOYEE_PASSWORD"),
}


def credentials_from_env(environ: dict[str, str] | None = None) -> dict[str, ReviewCredentials]:
    env = os.environ if environ is None else environ
    missing = [name for pair in ENV.values() for name in pair if not env.get(name, "").strip()]
    if missing:
        raise CommandError(f"Set {', '.join(missing)} (from the secret store) and run again.")
    return {
        who: ReviewCredentials(email=env[email].strip(), password=env[password])
        for who, (email, password) in ENV.items()
    }


class Command(BaseCommand):
    help = "Create or refresh the App Review demo organisation (owner + employee reviewers)."

    def handle(self, *args: Any, **options: Any) -> None:
        creds = credentials_from_env()
        try:
            account = seed_review_account(creds["owner"], creds["employee"])
        except ReviewAccountError as exc:
            raise CommandError(str(exc)) from exc
        verb = "created" if account.created else "refreshed"
        org = account.organisation
        self.stdout.write(
            f"App Review demo {verb}: {org.name} ({org.public_id}), seed v{org.demo_seed_version}, "
            f"pristine {account.pristine_hash[:12]}; owner {account.owner.email}, "
            f"employee {account.employee.email} (no 2FA, email verified)."
        )
