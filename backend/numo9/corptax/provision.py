"""Confirming a computation and posting the provision (G-08-T12, T13, T20).

``preview(organisation, tax_year, number)`` — exactly the journal ``confirm`` would post: the
difference between the version's total tax and the last confirmed version's (the whole total the
first time), as **Dr income tax expense / Cr income tax payable** in the **accounting book only**
(``book = accounting``; the expense line carries the Schedule 1 category *Provision for income
taxes*, line 101, so K-07's reconciliation adds it back and the tax book never changes), dated the
tax year end; a negative difference (the tax went down) swaps the sides; a zero difference posts
nothing.

``confirm(organisation, tax_year, number=…, user=…, attested=True)`` — in **one transaction**
holding the organisation's advisory lock:

1. refuses (``ConfirmRefused``, a conflict unless said): not the latest version
   (``tax.corporate.not_latest``), already confirmed (``tax.corporate.already_confirmed``), the
   computation out of date (``tax.corporate.stale`` — recompute first), the accountant's
   attestation missing (``tax.corporate.attestation_required``, an input error), the GL lock on or
   after the year end (``tax.corporate.locked``, naming the lock), no provision accounts
   (``tax.corporate.accounts_missing``);
2. posts the provision journal (C-02 ``post_journal``, caller ``corporate_tax``, source
   ``corptax.provision`` + the version) — only the difference on a reconfirm;
3. records the losses on the carry-forward table (I-03-T15 ``LossCarryForward``): the previous
   confirmed version's applications are given back and this version's applied (oldest first);
   a loss year adds its loss to the table (G-08-T13);
4. marks the version *Confirmed* (who, when, journal, amount posted, the ledger version after the
   posting) and makes it the computation's confirmed version — the version is immutable from now;
5. audits ``corptax.computation.confirmed`` with the user, version, totals, journal and the
   attestation text (G-08-T20).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .figures import PROVISION_CATEGORY, PROVISION_SOURCE
from .models import TaxComputation, TaxComputationVersion, VersionStatus
from .steps import ZERO, cents
from .versions import computation_of, latest, ledger_version_now, serialise, staleness

#: The process the ledger knows for G-08 postings (ADR-0008 ``TAX_BOOK_CALLERS``).
CALLER = "corporate_tax"

#: Refusals answered with HTTP 400 (input), the others are 409 (the state of the books).
INPUT_CODES = frozenset({"tax.corporate.attestation_required"})


class ConfirmRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code, self.message = code, message
        super().__init__(message)


def human_date(day: dt.date) -> str:
    from django.utils.formats import date_format

    return str(date_format(day, "j M Y"))


# ---- accounts -------------------------------------------------------------------------------


def default_accounts(organisation: Any) -> tuple[Any, Any]:
    """(expense, payable): the profile's, else the chart's 7000 Income taxes – current and 2150
    Income taxes payable (``ca_v1``), else the first income-tax expense / an "income tax"
    liability."""
    from numo9.ledger.models import Account, AccountSubtype, AccountType

    from .profile import profile_of

    profile = profile_of(organisation)
    with org_context(organisation):
        live = Account.objects.filter(deleted_at__isnull=True)
        expense = profile.expense_account or (
            live.filter(code="7000", type=AccountType.EXPENSE).first()
            or live.filter(subtype=AccountSubtype.INCOME_TAX).order_by("code").first()
        )
        payable = profile.payable_account or (
            live.filter(code="2150", type=AccountType.LIABILITY).first()
            or live.filter(type=AccountType.LIABILITY, name_i18n__icontains="income tax")
            .order_by("code")
            .first()
        )
    return expense, payable


def account_json(account: Any) -> dict[str, Any] | None:
    if account is None:
        return None
    return {"id": str(account.public_id), "code": account.code, "name": str(account.name)}


# ---- preview ----------------------------------------------------------------------------------


def previous_total(computation: TaxComputation) -> Decimal:
    if computation.confirmed_version_id is None:
        return ZERO
    with org_context(computation.organisation):
        return Decimal(
            TaxComputationVersion.objects.values_list("total_tax", flat=True).get(
                pk=computation.confirmed_version_id
            )
        )


def preview_of(computation: TaxComputation, version: TaxComputationVersion) -> dict[str, Any]:
    """The provision journal confirming ``version`` would post (module docstring)."""
    expense, payable = default_accounts(computation.organisation)
    before = previous_total(computation)
    amount = Decimal(version.total_tax) - before
    lines: list[dict[str, Any]] = []
    if amount != ZERO:
        debit, credit = (expense, payable) if amount > ZERO else (payable, expense)
        size = abs(amount)
        lines = [
            {
                "account": account_json(debit),
                "category": PROVISION_CATEGORY if debit is expense else None,
                "book": "accounting",
                "debit": cents(size),
                "credit": "0.00",
            },
            {
                "account": account_json(credit),
                "category": PROVISION_CATEGORY if credit is expense else None,
                "book": "accounting",
                "debit": "0.00",
                "credit": cents(size),
            },
        ]
    return {
        "version": version.number,
        "date": computation.year_end.isoformat(),
        "journal_type": "adjusting",
        "book": "accounting",
        "total_tax": cents(version.total_tax),
        "previous_total": cents(before),
        "amount": cents(amount),
        "lines": lines,
        "posts_nothing": amount == ZERO,
        "accounts_missing": expense is None or payable is None,
    }


def preview(organisation: Any, tax_year: int, number: int) -> dict[str, Any]:
    from .versions import version_of

    computation = computation_of(organisation, tax_year)
    version = version_of(computation, number) if computation is not None else None
    if computation is None or version is None:
        raise ConfirmRefused("tax.corporate.not_found", _("There is no such version."))
    return preview_of(computation, version)


# ---- confirm ----------------------------------------------------------------------------------


#: What the accountant attests (stored with the audit event, G-08-T20).
def attestation_text() -> str:
    return str(
        _(
            "I reviewed this computation and its inputs. Numo9 provides software, not tax advice; "
            "I confirm it as the accountant responsible."
        )
    )


def lock_refusal(organisation: Any, day: dt.date, user: Any) -> ConfirmRefused | None:
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    violation = check_lock(organisation, LockModule.GL, day, user)
    if violation is None:
        return None
    return ConfirmRefused(
        "tax.corporate.locked",
        _(
            "%(module)s locked to %(lock)s: the provision for the tax year ending %(date)s can't "
            "be posted. Ask someone who manages lock dates."
        )
        % {
            "module": str(LockModule(violation.module).label),
            "lock": human_date(violation.date),
            "date": human_date(day),
        },
    )


def post_provision(
    computation: TaxComputation, version: TaxComputationVersion, user: Any
) -> tuple[Any, Decimal]:
    """Post the difference (module docstring); (journal or None, amount)."""
    from numo9.ledger.models import Book, JournalCategory, JournalType
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec, LineSpec
    from numo9.orgsettings.locks import LockedPeriod

    organisation = computation.organisation
    amount = Decimal(version.total_tax) - previous_total(computation)
    if amount == ZERO:
        return None, ZERO
    expense, payable = default_accounts(organisation)
    if expense is None or payable is None:
        raise ConfirmRefused(
            "tax.corporate.accounts_missing",
            _("Choose the income tax expense and payable accounts in the tax profile first."),
        )
    size = abs(amount)
    expense_line = LineSpec(
        expense,
        debit=size if amount > ZERO else ZERO,
        credit=ZERO if amount > ZERO else size,
        book=Book.ACCOUNTING,
        tax_category=PROVISION_CATEGORY,
    )
    payable_line = LineSpec(
        payable,
        debit=ZERO if amount > ZERO else size,
        credit=size if amount > ZERO else ZERO,
        book=Book.ACCOUNTING,
    )
    spec = JournalSpec(
        date=computation.year_end,
        lines=(expense_line, payable_line),
        type=JournalType.ADJUSTMENT,
        journal_type=JournalCategory.ADJUSTING,
        narration=_("Provision for income taxes — tax year ending %(date)s (version %(number)s)")
        % {"date": human_date(computation.year_end), "number": version.number},
        source_type=PROVISION_SOURCE,
        source_id=str(version.public_id),
    )
    try:
        entry = post_journal(spec, organisation=organisation, user=user, caller=CALLER)
    except (LockedPeriod, PeriodClosed) as error:
        detail = getattr(error, "detail", None)
        reason = str(detail.get("detail", "")) if isinstance(detail, dict) else str(error)
        raise ConfirmRefused(
            "tax.corporate.locked",
            _("The provision dated %(date)s can't be posted: %(reason)s")
            % {"date": human_date(computation.year_end), "reason": reason},
        ) from error
    return entry, amount


def apply_losses(computation: TaxComputation, version: TaxComputationVersion) -> None:
    """Give back the previous confirmed application, record this version's (module docstring)."""
    from numo9.assets.cca_models import LossCarryForward

    from .versions import own_applied

    given_back = own_applied(computation)
    wanted = {
        int(row["loss_year"]): Decimal(row["amount"])
        for row in version.steps.get("loss", {}).get("allocation", [])
    }
    for year in sorted(set(given_back) | set(wanted)):
        row = (
            LossCarryForward.objects.select_for_update()
            .filter(tax_year=year, deleted_at__isnull=True)
            .first()
        )
        if row is None:
            continue
        applied = Decimal(row.applied) - given_back.get(year, ZERO) + wanted.get(year, ZERO)
        row.applied = max(ZERO, min(applied, Decimal(row.amount_created)))
        row.save()


def confirm(
    organisation: Any,
    tax_year: int,
    *,
    number: int,
    user: Any = None,
    attested: bool = False,
) -> TaxComputationVersion:
    """Confirm a version and post its provision (module docstring)."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.renumber import acting_as

    person = user if getattr(user, "is_authenticated", False) else None
    if not attested:
        raise ConfirmRefused(
            "tax.corporate.attestation_required",
            _("Tick that you reviewed the computation before confirming it."),
        )
    with org_context(organisation), transaction.atomic(), acting_as(person):
        serialise(organisation)
        computation = computation_of(organisation, tax_year)
        if computation is None:
            raise ConfirmRefused("tax.corporate.not_found", _("Compute the tax year first."))
        computation = TaxComputation.objects.select_for_update().get(pk=computation.pk)
        current = latest(computation)
        if current is None or current.number != number:
            raise ConfirmRefused(
                "tax.corporate.not_latest",
                _("Only the latest version (%(latest)s) can be confirmed.")
                % {"latest": current.number if current else 0},
            )
        version: TaxComputationVersion = TaxComputationVersion.objects.select_for_update().get(
            pk=current.pk
        )
        if version.is_confirmed:
            raise ConfirmRefused(
                "tax.corporate.already_confirmed",
                _("Version %(number)s is already confirmed.") % {"number": number},
            )
        if staleness(computation):
            raise ConfirmRefused(
                "tax.corporate.stale",
                _("The books changed after this version was computed: recompute, then confirm."),
            )
        locked = lock_refusal(organisation, computation.year_end, person)
        if locked is not None:
            raise locked
        before = previous_total(computation)
        entry, amount = post_provision(computation, version, person)
        apply_losses(computation, version)
        from .losses import record_loss_year

        record_loss_year(computation, version)
        version_after = ledger_version_now(organisation)
        version.status = VersionStatus.CONFIRMED
        version.confirmed_at = timezone.now()
        version.confirmed_by = person
        version.provision_journal = entry
        version.provision_amount = amount
        version.ledger_version = version_after
        version.save()
        computation.confirmed_version = version
        computation.checked_ledger_version = version_after
        computation.save()
        audit.record(
            "corptax.computation.confirmed",
            obj=computation,
            meta={
                "tax_year": tax_year,
                "version": version.number,
                "total_tax": cents(version.total_tax),
                "previous_total": cents(before),
                "provision_posted": cents(amount),
                "journal": None if entry is None else str(entry.public_id),
                "loss_created": cents(version.loss_created),
                "attestation": attestation_text(),
            },
            actor=person,
        )
        return version


__all__ = [
    "CALLER",
    "ConfirmRefused",
    "attestation_text",
    "confirm",
    "default_accounts",
    "preview",
    "preview_of",
]
