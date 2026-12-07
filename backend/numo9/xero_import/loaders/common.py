"""What every loader shares (T-01-T31 … T43): the rows it reads, the decisions it applies, the
records it finds again and how each write is attributed.

- ``rows(batch, export_type)`` — the usable rows (ok / warning) as ``SourceRow`` (parsed values,
  file, row number); ``rejected_rows`` the ones the parser refused (each a loader reject);
- ``answer(batch, kind, key)`` — the values a decision says to use: the final values of an
  accepted / changed decision, the **suggestion while it is still pending** (a dry run before
  the review shows what the suggestions would do; the import itself needs every decision made,
  T-01-T49), ``None`` when skipped;
- ``account(batch, xero_code)`` — the Numo9 account a Xero code became: its ``ExternalRef``,
  else the account under the decided code (renumbers followed);
- ``contact(batch, contact_id, name)`` — the contact a Xero ContactID (else its name key) became;
- ``tax_code(batch, rate_name, day, side)`` — the Numo9 tax code version a Xero tax rate maps to
  **on the document's date** (T-01-T19 ``code_for_date``: an expired rate is never mapped to a
  current code), ``None`` for no tax;
- ``written(source, record)`` — the row's ``target`` (drill-down from a row to its record);
- ``attributed(batch, source)`` — every audit event in the block carries
  ``import_source=xero_import`` with ``import_batch``, ``import_file`` and ``import_row`` (where
  it came from, T-01-T44) in its meta — next to the event's own keys, never replacing them.

``LoadError`` is a row's refusal with the reason people read; ``each(report, source, write)``
runs one row (or one document) in its own savepoint: a refusal rejects that row only.
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from numo9.audit.context import audit_context, current_actor

from .. import refs
from ..decisions import final_values
from ..models import (
    Decision,
    DecisionKind,
    ImportBatch,
    ImportFile,
    ImportRow,
    MappingDecision,
    RowStatus,
)

logger = logging.getLogger("numo9.xero_import")
SOURCE = "xero_import"
ZERO = Decimal("0")
CENT = Decimal("0.01")
USABLE = (RowStatus.OK, RowStatus.WARNING)


class LoadError(Exception):
    """A row (or document) that can't be loaded, with the reason shown in the report."""


@dataclass(frozen=True)
class SourceRow:
    file_id: int
    file: str
    row: int
    values: dict[str, Any]

    def get(self, key: str, default: Any = None) -> Any:
        return self.values.get(key, default)

    def text(self, key: str) -> str:
        return str(self.values.get(key) or "").strip()

    def amount(self, key: str) -> Decimal:
        return money(self.values.get(key))

    def day(self, key: str) -> dt.date | None:
        value = self.values.get(key)
        return dt.date.fromisoformat(str(value)) if value else None

    @property
    def where(self) -> dict[str, Any]:
        return {"file": self.file, "row": self.row}


def money(value: Any) -> Decimal:
    try:
        return Decimal(str(value)) if value not in (None, "") else ZERO
    except ArithmeticError:
        return ZERO


def files(batch: ImportBatch, export_type: str) -> list[ImportFile]:
    return list(
        ImportFile.objects.filter(
            batch=batch, export_type=export_type, deleted_at__isnull=True
        ).order_by("created_at", "pk")
    )


def rows(
    batch: ImportBatch, export_type: str, *, statuses: tuple[str, ...] = USABLE
) -> list[SourceRow]:
    found: list[SourceRow] = []
    for file in files(batch, export_type):
        for row in (
            ImportRow.objects.filter(batch_id=batch.pk, file=file, status__in=statuses)
            .order_by("row_no")
            .values("row_no", "parsed", "messages")
            .iterator(2000)
        ):
            found.append(SourceRow(file.pk, file.name, row["row_no"], dict(row["parsed"])))
    return found


def rejected_rows(batch: ImportBatch, export_type: str) -> list[tuple[str, int, str]]:
    found = []
    for file in files(batch, export_type):
        for row in ImportRow.objects.filter(
            batch_id=batch.pk, file=file, status=RowStatus.REJECTED
        ).order_by("row_no"):
            reason = "; ".join(str(m.get("message", "")) for m in row.messages) or _("Rejected.")
            found.append((file.name, row.row_no, reason))
    return found


# ---- decisions ----------------------------------------------------------------------------------


def decisions(batch: ImportBatch, kind: str) -> dict[str, MappingDecision]:
    return {
        d.source_key: d
        for d in MappingDecision.objects.filter(batch=batch, kind=kind, deleted_at__isnull=True)
    }


def answer_of(decision: MappingDecision | None) -> dict[str, Any] | None:
    if decision is None:
        return None
    if decision.decision == Decision.PENDING:
        return dict(decision.suggestion)
    return final_values(decision)


def answer(batch: ImportBatch, kind: str, key: str) -> dict[str, Any] | None:
    found = MappingDecision.objects.filter(
        batch=batch, kind=kind, source_key=key, deleted_at__isnull=True
    ).first()
    return answer_of(found)


# ---- records the earlier loaders made ------------------------------------------------------------


def account(batch: ImportBatch, xero_code: str, cache: dict[str, Any] | None = None) -> Any:
    """The Numo9 account of a Xero code (module docstring); ``None`` when there is none."""
    from numo9.ledger.models import Account

    code = (xero_code or "").strip()
    if not code:
        return None
    if cache is not None and code in cache:
        return cache[code]
    found = refs.target_of(Account, "account", code)
    if found is None:
        decided = answer(batch, DecisionKind.ACCOUNT, code)
        target = str((decided or {}).get("code") or code)
        found = Account.objects.filter(code__iexact=target, deleted_at__isnull=True).first()
    if cache is not None:
        cache[code] = found
    return found


def name_key(name: str) -> str:
    from numo9.contacts.duplicates import name_key as key

    return str(key(name))


def contact(batch: ImportBatch, contact_id: str, name: str) -> Any:
    from numo9.contacts.models import Contact

    if contact_id:
        found = refs.target_of(Contact, "contact", contact_id)
        if found is not None:
            return found
    if name:
        found = refs.target_of(Contact, "contact", f"name:{name_key(name)}")
        if found is not None:
            return found
        return (
            Contact.objects.filter(display_name__iexact=name.strip(), deleted_at__isnull=True)
            .order_by("created_at")
            .first()
        )
    return None


def tax_code(
    batch: ImportBatch, rate_name: str, day: dt.date, side: str, cache: dict[str, Any]
) -> Any:
    """The Numo9 tax code version for a Xero rate on ``day`` (module docstring)."""
    from numo9.tax.resolver import code_for

    from ..mappers.taxcodes import TaxMapping, Version, code_for_date

    name = (rate_name or "").strip()
    if not name:
        return None
    key = name.casefold()
    if key not in cache:
        decided = answer(batch, DecisionKind.TAX, name)
        if decided is None:
            found = MappingDecision.objects.filter(
                batch=batch, kind=DecisionKind.TAX, source_key__iexact=name
            ).first()
            decided = answer_of(found)
        cache[key] = decided
    decided = cache[key]
    if decided is None:
        from .rates import fallback

        decided = fallback(name)
    if decided is None:
        raise LoadError(_("The tax rate “%(name)s” has no mapping decision.") % {"name": name})
    codes = decided.get("codes") or {}
    if codes.get(side):
        chosen = str(codes[side])
        if chosen.endswith("out_of_scope") or chosen in ("", "none"):
            return None
        return code_for(chosen, side, day)
    mapping = TaxMapping(name, tuple(decided.get("sides") or (side,)), "", ZERO)
    mapping.versions = [
        Version(
            v["code"],
            int(v.get("version") or 1),
            dt.date.fromisoformat(v["from"]),
            dt.date.fromisoformat(v["to"]) if v.get("to") else None,
        )
        for v in decided.get("versions") or []
    ]
    if not mapping.versions:
        return None if Decimal(str(decided.get("total_rate") or "0")) == ZERO else _missing(name)
    version = code_for_date(mapping, day, side)
    if version is None:
        raise LoadError(
            _("The tax rate “%(name)s” wasn't valid on %(date)s: choose the code to use.")
            % {"name": name, "date": day.isoformat()}
        )
    return code_for(version.code, side, day)


def _missing(name: str) -> Any:
    raise LoadError(
        _("The tax rate “%(name)s” has no Numo9 code: decide it on the Tax codes tab.")
        % {"name": name}
    )


# ---- writing ------------------------------------------------------------------------------------


def written(batch: ImportBatch, source: SourceRow, record: Any) -> None:
    ImportRow.objects.filter(batch_id=batch.pk, file_id=source.file_id, row_no=source.row).update(
        target_ct=ContentType.objects.get_for_model(type(record)),
        target_id=str(record.public_id),
    )


def link(batch: ImportBatch, record: Any, external_type: str, external_id: str) -> None:
    if external_id:
        refs.link(record, external_type, external_id, batch=batch)


@contextmanager
def attributed(batch: ImportBatch, source: SourceRow | None = None, **meta: Any) -> Iterator[None]:
    """Audit events in the block carry ``import_source=xero_import`` and where they came from."""
    actor = current_actor()
    extra = {"import_source": SOURCE, "import_batch": str(batch.public_id), **meta}
    if source is not None:
        extra.update({"import_file": source.file, "import_row": source.row})
    with audit_context(
        kind=actor.kind,
        user=actor.user,
        impersonator=actor.impersonator,
        label=actor.label,
        ip=actor.ip,
        user_agent=actor.user_agent,
        request_id=actor.request_id,
        meta={**actor.meta, **extra},
    ):
        yield


def reason_of(error: BaseException) -> str:
    if isinstance(error, ValidationError):
        return " ".join(str(m) for m in error.messages)
    return str(error)


def each(
    batch: ImportBatch,
    report: Any,
    source: SourceRow,
    write: Callable[[], str],
) -> str | None:
    """Run one row's write in a savepoint; ``write`` returns the action (create / update /
    skip). A ``LoadError`` or ``ValidationError`` rejects the row (rolled back, reported)."""
    try:
        with transaction.atomic(), attributed(batch, source):
            action = write()
    except (LoadError, ValidationError) as error:
        report.reject(source.file, source.row, reason_of(error))
        return None
    except Exception as error:  # noqa: BLE001 - a service's own refusal (approval limit…)
        logger.warning(
            "xero_import.loader.row_failed",
            extra={"file": source.file, "row": source.row},
            exc_info=not isinstance(error, PermissionError | LookupError),
        )
        report.reject(source.file, source.row, reason_of(error))
        return None
    report.add(action)
    return action


def person(batch: ImportBatch, context: dict[str, Any]) -> Any:
    user = context.get("user") or batch.created_by
    return user if getattr(user, "is_authenticated", False) else None
