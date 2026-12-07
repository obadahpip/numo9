"""Finalise an import (T-01-T49): the preconditions, a typed confirmation, the lock dates.

``readiness(batch)`` — the checklist, each item ``{code, ok, message}``:

- ``xero_import.finalise.imported`` — the batch is imported;
- ``…difference`` — the latest tie-out (T-01-T45, run again here) is **0.00**: every account at
  every date and every contact's receivables / payables tie to Xero;
- ``…rejects`` — the import rejected **0** rows;
- ``…decisions`` — every mapping decision is made (none pending);
- ``…gifi`` — every imported account has a GIFI code, or its GIFI decision was answered (an
  accepted "no GIFI" is a decision);

``finalise(batch, user=…, confirm=…)`` — refused (``FinaliseRefused``, the code of the first
failed item and every message) while any item fails, or when ``confirm`` isn't the
organisation's name typed exactly (``…confirmation``); then, in one transaction:

1. the **lock dates of every module** (GL, AR, AP, bank, payroll, sales tax — A-05) for everyone
   except advisers move to the day before the conversion date (never back: a later lock stays),
   each change audited by the lock date itself (``orgsettings.lockdate.*``) with the reason;
2. the accounts Xero had archived with a balance (``stats["archive_after_import"]``) are
   archived (C-01 ``archive_account``; one that can't be — a balance left — is listed);
3. the batch is ``finalised`` (an audit event ``xero_import.batch.finalised`` with the locks and
   the tie-out figure) and the organisation's owners are notified ("Your books are now in
   Numo9"). An undo is no longer possible; a later import is a history import.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from numo9.audit import service as audit
from numo9.ledger.renumber import acting_as

from .models import BatchStatus, Decision, DecisionKind, ExternalRef, ImportBatch, MappingDecision

PREFIX = "xero_import.finalise"


class FinaliseRefused(ValidationError):
    pass


def _item(code: str, ok: bool, message: str) -> dict[str, Any]:
    return {"code": f"{PREFIX}.{code}", "ok": ok, "message": message}


def gifi_unmapped(batch: ImportBatch) -> int:
    from numo9.ledger.models import Account

    imported = ExternalRef.objects.filter(external_type="account", batch=batch).values_list(
        "target_id", "external_id"
    )
    by_public = dict(imported)
    answered = set(
        MappingDecision.objects.filter(batch=batch, kind=DecisionKind.GIFI, deleted_at__isnull=True)
        .exclude(decision=Decision.PENDING)
        .values_list("source_key", flat=True)
    )
    missing = 0
    for account in Account.objects.filter(public_id__in=list(by_public), gifi__isnull=True):
        if by_public[str(account.public_id)].upper() not in {a.upper() for a in answered}:
            missing += 1
    return missing


def readiness(batch: ImportBatch, *, run_tieout: bool = True) -> list[dict[str, Any]]:
    from .tieout import tieout

    imported = batch.status in (BatchStatus.IMPORTED, BatchStatus.FINALISED)
    items = [
        _item(
            "imported",
            imported,
            _("The import has run.") if imported else _("Import the files first."),
        )
    ]
    difference = (
        tieout(batch)["difference"]
        if run_tieout and imported
        else (batch.stats.get("tieout") or {}).get("difference")
    )
    items.append(
        _item(
            "difference",
            difference == "0.00",
            _("The difference with Xero is 0.00.")
            if difference == "0.00"
            else _("The difference with Xero is %(difference)s: it must be 0.00.")
            % {"difference": difference or "—"},
        )
    )
    rejects = int(((batch.stats.get("import") or {}).get("counts") or {}).get("reject", 0))
    items.append(
        _item(
            "rejects",
            imported and rejects == 0,
            _("No row was rejected.")
            if rejects == 0
            else _("%(count)s rows were rejected.") % {"count": rejects},
        )
    )
    pending = MappingDecision.objects.filter(
        batch=batch, decision=Decision.PENDING, deleted_at__isnull=True
    ).count()
    items.append(
        _item(
            "decisions",
            pending == 0,
            _("Every mapping decision is made.")
            if pending == 0
            else _("%(count)s mapping decisions are still to review.") % {"count": pending},
        )
    )
    unmapped = gifi_unmapped(batch)
    items.append(
        _item(
            "gifi",
            unmapped == 0,
            _("Every account has its GIFI code (or a decision).")
            if unmapped == 0
            else _("%(count)s accounts have no GIFI code and no decision.") % {"count": unmapped},
        )
    )
    return items


def lock_modules(batch: ImportBatch) -> list[str]:
    from numo9.orgsettings.models import LockDate, LockLevel, LockModule

    day = batch.conversion_date - dt.timedelta(days=1)
    reason = _("Books moved from Xero: finalised at %(date)s.") % {
        "date": batch.conversion_date.isoformat()
    }
    moved = []
    for module in LockModule.values:
        row = LockDate.objects.filter(
            module=module, level=LockLevel.ADVISERS_ONLY, deleted_at__isnull=True
        ).first() or LockDate(
            organisation=batch.organisation, module=module, level=LockLevel.ADVISERS_ONLY
        )
        if row.date is not None and row.date >= day:
            continue
        row.set_lock(day, reason)
        row.full_clean()
        row.save()
        moved.append(str(module))
    return moved


def archive_later(batch: ImportBatch) -> tuple[list[str], list[str]]:
    from numo9.ledger.archive import archive_account
    from numo9.ledger.models import Account

    done, left = [], []
    for code in batch.stats.get("archive_after_import") or []:
        account = Account.objects.filter(code__iexact=code).first()
        if account is None:
            continue
        try:
            with transaction.atomic():
                archive_account(account)
            done.append(code)
        except ValidationError:
            left.append(code)
    return done, left


def notify_owners(batch: ImportBatch) -> None:
    from numo9.notifications.services import notify
    from numo9.tenancy.models import OrganisationMember

    from .notices import FINALISED_EVENT

    owners = [
        m.user
        for m in OrganisationMember.objects.filter(
            organisation=batch.organisation, role="owner"
        ).select_related("user")
    ]
    if owners:
        notify(
            FINALISED_EVENT,
            owners,
            params={"date": batch.conversion_date.isoformat()},
            link=f"/o/{batch.organisation.public_id}/settings/data/move-to-numo9",
            organisation=batch.organisation,
        )


def finalise(batch: ImportBatch, *, user: Any = None, confirm: str = "") -> dict[str, Any]:
    items = readiness(batch)
    failed = [i for i in items if not i["ok"]]
    if batch.status == BatchStatus.FINALISED:
        raise FinaliseRefused(_("This import is already finalised."), code=f"{PREFIX}.already")
    if failed:
        raise FinaliseRefused(" ".join(i["message"] for i in failed), code=failed[0]["code"])
    expected = " ".join(batch.organisation.name.split()).casefold()
    if " ".join((confirm or "").split()).casefold() != expected:
        raise FinaliseRefused(
            _("Type the organisation's name, %(name)s, to confirm.")
            % {"name": batch.organisation.name},
            code=f"{PREFIX}.confirmation",
        )
    person = user if getattr(user, "is_authenticated", False) else None
    with transaction.atomic(), acting_as(person):
        locks = lock_modules(batch)
        archived, left = archive_later(batch)
        result = {
            "finalised_at": timezone.now().isoformat(),
            "locks": locks,
            "lock_date": (batch.conversion_date - dt.timedelta(days=1)).isoformat(),
            "archived": archived,
            "not_archived": left,
            "difference": (batch.stats.get("tieout") or {}).get("difference"),
        }
        batch.stats = {**batch.stats, "finalise": result}
        batch.status = BatchStatus.FINALISED
        batch.save(update_fields=["stats", "status", "updated_at"])
        audit.record(
            "xero_import.batch.finalised",
            obj=batch,
            meta={
                "locks": locks,
                "lock_date": result["lock_date"],
                "difference": result["difference"],
            },
            actor=person,
        )
        transaction.on_commit(lambda: notify_owners(batch))
    return result
