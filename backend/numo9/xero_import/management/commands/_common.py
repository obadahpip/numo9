"""What the Xero importer's commands share (T-01-T51): finding the organisation and the person."""

from __future__ import annotations

import uuid
from typing import Any

from django.core.management.base import CommandError


def organisation_of(value: str) -> Any:
    """An organisation by public id, else by exact name (case ignored)."""
    from numo9.tenancy.models import Organisation

    try:
        found = Organisation.objects.filter(public_id=uuid.UUID(value)).first()
    except ValueError:
        matches = list(Organisation.objects.filter(name__iexact=value.strip())[:2])
        if len(matches) > 1:
            raise CommandError(
                f"Several organisations are called {value!r}: give its id."
            ) from None
        found = matches[0] if matches else None
    if found is None:
        raise CommandError(f"No organisation {value!r}.")
    return found


def user_of(email: str | None) -> Any:
    if not email:
        return None
    from numo9.accounts.models import User

    found = User.objects.filter(email__iexact=email).first()
    if found is None:
        raise CommandError(f"No user {email!r}.")
    return found
