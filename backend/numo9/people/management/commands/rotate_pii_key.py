"""``manage.py rotate_pii_key`` — rotate the key protecting SINs and bank details (M-01-T18).

The values are S-03 ``EncryptedField``s (envelope encryption: one data key per value, wrapped by a
key-encryption key of ``NUMO9_FIELD_ENCRYPTION_KEYS``). This command works on the people (HR /
payroll) tables only — the platform-wide ``rotate_field_encryption`` does every app:

    rotate_pii_key                 re-wrap every value whose data key isn't on the active key
    rotate_pii_key --reencrypt     also give every value a new data key (decrypt + encrypt)
    rotate_pii_key --dry-run       count, change nothing
    rotate_pii_key --check         exit 1 unless every value is on the active key
    rotate_pii_key --retire OLD    prove key OLD can go: no value uses it and every value opens
                                   with a key ring *without* it (exit 1 otherwise)

Runbook (docs/operations/pii-key-rotation.md): generate a key (``generate_field_key``), add it to
the ring and make it ``NUMO9_FIELD_ENCRYPTION_ACTIVE_KEY``, deploy, run ``rotate_pii_key``, then
``rotate_pii_key --retire OLD`` and remove OLD from the ring. Plain values never leave memory and
are never printed; batches are updated in transactions across every organisation. Like
``rotate_field_encryption``, run it with the maintenance database role (``BYPASSRLS``): the people
tables have forced row-level security, so the application role sees no rows without an
organisation.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import models, transaction
from django.db.models.functions import Cast

from numo9.security import crypto
from numo9.security.management.commands.rotate_field_encryption import all_rows, encrypted_fields

APPS = frozenset({"people"})


def pii_fields() -> list[tuple[type[models.Model], list[Any]]]:
    return [(m, f) for m, f in encrypted_fields() if m._meta.app_label in APPS]


def raw_values(model: type[models.Model], fields: list[Any], batch: int) -> Any:
    raw = {f"_raw_{f.attname}": Cast(f.attname, output_field=models.TextField()) for f in fields}
    rows = all_rows(model).annotate(**raw).values_list("pk", *raw.keys()).order_by("pk")
    return rows.iterator(chunk_size=batch)


class Command(BaseCommand):
    help = "Rotate the key protecting SIN and bank details (people tables)."

    def add_arguments(self, parser: CommandParser) -> None:
        mode = parser.add_mutually_exclusive_group()
        mode.add_argument("--dry-run", action="store_true", help="Count only; change nothing")
        mode.add_argument("--check", action="store_true", help="Fail unless all on the active key")
        mode.add_argument("--retire", metavar="KEY_ID", help="Prove KEY_ID can be removed")
        parser.add_argument(
            "--reencrypt", action="store_true", help="New data key for every value too"
        )
        parser.add_argument("--batch-size", type=int, default=500)

    def handle(self, *args: Any, **options: Any) -> None:
        ring = crypto.key_ring()
        batch = max(1, options["batch_size"])
        if options["retire"]:
            self._retire(ring, options["retire"], batch)
            return
        dry = options["dry_run"] or options["check"]
        reencrypt = options["reencrypt"]
        by_key: Counter[str] = Counter()
        changed = 0
        for model, fields in pii_fields():
            pending: list[tuple[Any, dict[str, crypto.Ciphertext]]] = []
            for pk, *values in raw_values(model, fields, batch):
                updates: dict[str, crypto.Ciphertext] = {}
                for field, value in zip(fields, values, strict=True):
                    if not value:
                        continue
                    key_id = crypto.key_id_of(value)
                    by_key[key_id] += 1
                    if reencrypt:
                        plain = crypto.decrypt(value, field.context, ring)
                        updates[field.attname] = crypto.encrypt(plain, field.context, ring)
                    elif key_id != ring.active:
                        updates[field.attname] = crypto.rewrap(value, field.context, ring)
                if updates:
                    pending.append((pk, updates))
                if len(pending) >= batch:
                    changed += self._apply(model, pending, dry)
                    pending = []
            changed += self._apply(model, pending, dry)
            self.stdout.write(f"{model._meta.label}: {', '.join(f.name for f in fields)}")
        stale = sum(n for k, n in by_key.items() if k != ring.active)
        summary = ", ".join(f"{k}={n}" for k, n in sorted(by_key.items())) or "no values"
        self.stdout.write(f"values by key: {summary}; active key: {ring.active}")
        if options["check"]:
            if stale:
                raise CommandError(f"{stale} value(s) are not on the active key {ring.active}.")
            self.stdout.write("check: every SIN / bank value is on the active key")
        elif dry:
            self.stdout.write(f"dry run: {changed} value(s) would change")
        else:
            verb = "re-encrypted" if reencrypt else "re-wrapped"
            self.stdout.write(f"{verb} {changed} value(s) under {ring.active}")

    def _retire(self, ring: crypto.KeyRing, old: str, batch: int) -> None:
        if old == ring.active:
            raise CommandError(f"{old} is the active key: activate the new key first.")
        remaining = {k: v for k, v in ring.keys.items() if k != old}
        if not remaining:
            raise CommandError("The key ring would be empty.")
        without = crypto.KeyRing(keys=remaining, active=ring.active)
        on_old = opened = 0
        for model, fields in pii_fields():
            for _pk, *values in raw_values(model, fields, batch):
                for field, value in zip(fields, values, strict=True):
                    if not value:
                        continue
                    if crypto.key_id_of(value) == old:
                        on_old += 1
                        continue
                    crypto.decrypt(value, field.context, without)  # raises if it can't open
                    opened += 1
        if on_old:
            raise CommandError(f"{on_old} value(s) still use {old}: run rotate_pii_key first.")
        self.stdout.write(
            f"retire {old}: {opened} value(s) open without it — remove it from "
            "NUMO9_FIELD_ENCRYPTION_KEYS"
        )

    @staticmethod
    def _apply(
        model: type[models.Model],
        pending: list[tuple[Any, dict[str, crypto.Ciphertext]]],
        dry: bool,
    ) -> int:
        count = sum(len(u) for _, u in pending)
        if dry or not pending:
            return count
        with transaction.atomic():
            for pk, updates in pending:
                all_rows(model).filter(pk=pk).update(**updates)
        return count
