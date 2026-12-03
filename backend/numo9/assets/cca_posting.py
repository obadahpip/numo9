"""Posting the CCA claim to the tax book (I-03-T14).

``post_claims(organisation, tax_year, user=…)`` turns the year's claims (the pools' ``claim``,
I-03-T03) into **one tax-adjustment journal** through the ledger's posting service (C-02
``post_journal``; journal type *Tax adjustment*, caller ``cca`` — a process allowed to post the
tax book, ADR-0008 §1), dated the tax year end, source ``assets.cca_claim`` + the claim set:

- per class with a claim: **Dr Capital cost allowance (tax book)** (category *Capital cost
  allowance*, Schedule 1 line 403) / **Cr Accumulated CCA (tax book)** — the two system accounts
  ``cca_expense`` / ``accumulated_cca`` (template rows 6520 / 1790, added to a chart that predates
  them on the first posting, as E-07 does for the discount accounts);
- the **book amortization that is in the tax book** for the year is taken out: per amortization
  account Cr the expense (category *Amortization add-back*, line 104) and Dr the accumulated
  amortization accounts of the same journals; a difference (a journal that wasn't a plain
  amortization pair) goes to Accumulated CCA so the journal balances. I-02 runs post book
  amortization to the accounting book only, so this part is usually empty — then the tax book
  NI changes by exactly −claim; in general by −(claim − book amortization in the tax book);
- every line is in the tax book (``book = tax``): **the accounting book is never touched**.

The journal, the claim set (Posted, journal, who, when, claim / amortization reversed / NI before
and after — what G-07 / G-08 read), the year's **loss carry-forward** (``LossCarryForward``: the
loss NI after CCA creates, I-03-T15) and the audit event ``assets.cca_claim.posted`` commit in
**one transaction** holding a PostgreSQL advisory lock per organisation (two posts of the same
year are serialised; the second finds it posted: ``tax.cca.already_posted``). The claim set is
created as a draft when the year has none (``ensure_claim_set``).

**Locks** — posting is refused while the tax year end is on or before the **Sales tax lock**
(A-05 ``LockModule.TAX``) or the GL lock (a module's lock and the GL lock both apply), naming it:
"Sales tax locked to 31 Dec 2026: …" (``tax.cca.locked``, a conflict); a lock or closed period
met by the posting service itself is answered the same way. Nothing to post (no claim and no
amortization to take out) is refused (``tax.cca.nothing_to_post``).

**Reopen** (I-03-T17) — ``reopen_claims(organisation, tax_year, reason=…, user=…)``: only a posted
claim (``tax.cca.not_posted``), only with a reason of 10 characters at least
(``tax.cca.reason_required``), only while the year end is after the Sales tax / GL lock (the
same named refusal). The journal is **reversed** through the ledger (``ledger.services.reverse``,
the mirror entry dated the year end, never edited or deleted), so the tax book is back where it
was before the posting; the year's loss carry-forward is removed (refused while a later year has
applied part of it, ``tax.cca.loss_applied``); the claim set becomes *Reopened* (editable) with
the reversal, who, when and why; G-08 is marked out of date (``cca_feed.mark_changed``, also on
posting) and the event ``assets.cca_claim.reopened`` keeps the reason and both journals.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from numo9.tenancy.context import org_context

from .cca_claims import SOURCE_TYPE, ZERO, claim_set_of, impact, year_pools
from .cca_feed import mark_changed
from .cca_models import CCAClaimSet, ClaimStatus

#: The process the ledger lets post tax-only lines (ADR-0008 §1, ``TAX_BOOK_CALLERS``).
CALLER = "cca"
#: ``pg_advisory_xact_lock(namespace, organisation)``: one CCA posting of an organisation at once.
LOCK_NAMESPACE = 7303  # "I-03"

#: Refusals answered with HTTP 409 by the API (the state of the books, not the input).
CONFLICT_CODES = frozenset(
    {
        "tax.cca.already_posted",
        "tax.cca.locked",
        "tax.cca.nothing_to_post",
        "tax.cca.not_posted",
        "tax.cca.posted",
        "tax.cca.conflict",
        "tax.cca.loss_applied",
    }
)


class CCARefused(ValidationError):
    """The claim can't be posted, reopened or changed (code ``tax.cca.…``)."""


def refuse(message: str, code: str, **params: Any) -> CCARefused:
    return CCARefused(message % params if params else message, code=code)


def person_of(user: Any) -> Any:
    return user if getattr(user, "is_authenticated", False) else None


def human_date(day: dt.date) -> str:
    from django.utils import translation

    from numo9.documents.formatting import format_date

    return format_date(day, translation.get_language())


def serialise(organisation: Any) -> None:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s, %s)", [LOCK_NAMESPACE, organisation.pk])


def ensure_claim_set(
    organisation: Any, tax_year: int, first_day: dt.date | None = None, user: Any = None
) -> CCAClaimSet:
    """The year's claim set, created as a draft from the organisation's year end when missing."""
    from .tax_year import TaxYear

    found = claim_set_of(organisation, tax_year)
    if found is not None:
        return found
    year = TaxYear.of(organisation, tax_year, first_day)
    with org_context(organisation):
        claims = CCAClaimSet(
            organisation=organisation,
            tax_year=tax_year,
            year_start=year.start,
            year_end=year.end,
            created_by=person_of(user),
        )
        claims.save()
        return claims


def lock_refusal(organisation: Any, day: dt.date, user: Any = None) -> CCARefused | None:
    """The refusal naming the Sales tax or GL lock that stops a posting dated ``day``."""
    from numo9.orgsettings.locks import check_lock
    from numo9.orgsettings.models import LockModule

    violation = check_lock(organisation, LockModule.TAX, day, user)
    if violation is None:
        return None
    return refuse(
        _(
            "%(module)s locked to %(lock)s: the CCA claim for the tax year ending %(date)s can't "
            "be posted or reopened. Ask someone who manages lock dates."
        ),
        "tax.cca.locked",
        module=str(LockModule(violation.module).label),
        lock=human_date(violation.date),
        date=human_date(day),
    )


def posting_refusal(error: Any, day: dt.date) -> CCARefused:
    detail = getattr(error, "detail", None)
    reason = str(detail.get("detail", "")) if isinstance(detail, dict) else str(error)
    return refuse(
        _("The CCA claim dated %(date)s can't be posted: %(reason)s"),
        "tax.cca.locked",
        date=human_date(day),
        reason=reason,
    )


def cca_accounts(organisation: Any, actor: Any = None) -> tuple[Any, Any]:
    """(Capital cost allowance (tax book), Accumulated CCA (tax book)) — added from the template
    to a chart that predates them."""
    from numo9.ledger.models import SystemRole
    from numo9.ledger.template import ensure_system_account
    from numo9.orgsettings.service import get_settings

    with org_context(organisation):
        province = get_settings(organisation).physical_province or "ON"
    return (
        ensure_system_account(organisation, SystemRole.CCA_EXPENSE, province=province, actor=actor),
        ensure_system_account(
            organisation, SystemRole.ACCUMULATED_CCA, province=province, actor=actor
        ),
    )


def book_amortization(
    organisation: Any, start: dt.date, end: dt.date
) -> tuple[dict[int, Decimal], dict[int, Decimal]]:
    """The book amortization in the tax book over the year, without the claim's own journals:
    ({expense account: debit − credit}, {accumulated account of the same journals: credit −
    debit})."""
    from django.db.models import F, Sum

    from numo9.ledger.balances import posted_lines
    from numo9.ledger.models import AccountSubtype, AccountType, Book

    rows = posted_lines(Book.TAX, date_from=start, date_to=end, organisation=organisation).exclude(
        entry__source_type=SOURCE_TYPE
    )
    expense_rows = rows.filter(
        account__type=AccountType.EXPENSE, account__subtype=AccountSubtype.AMORTISATION
    )
    expense = {
        row["account_id"]: Decimal(row["net"])
        for row in expense_rows.values("account_id")
        .annotate(net=Sum(F("debit") - F("credit")))
        .order_by("account_id")
        if row["net"]
    }
    entries = expense_rows.values("entry_id")
    accumulated = {
        row["account_id"]: Decimal(row["net"])
        for row in rows.filter(
            entry_id__in=entries, account__subtype=AccountSubtype.ACCUMULATED_AMORTISATION
        )
        .values("account_id")
        .annotate(net=Sum(F("credit") - F("debit")))
        .order_by("account_id")
        if row["net"]
    }
    return expense, accumulated


def line(account: Any, amount: Decimal, description: str, category: str | None = None) -> Any:
    """A tax-book line: positive amount = debit, negative = credit."""
    from numo9.ledger.models import Book
    from numo9.ledger.validation import LineSpec

    return LineSpec(
        account=account,
        debit=amount if amount > 0 else ZERO,
        credit=-amount if amount < 0 else ZERO,
        book=Book.TAX,
        description=description,
        tax_category=category,
    )


def journal_lines(
    organisation: Any, claims: CCAClaimSet, actor: Any
) -> tuple[list[Any], Decimal, Decimal]:
    """The posting's lines, the claim total and the amortization reversed (module docstring)."""
    from numo9.ledger.models import Account

    expense_account, accumulated_cca = cca_accounts(organisation, actor)
    lines: list[Any] = []
    claim_total = ZERO
    for pool in year_pools(organisation, claims.tax_year):
        amount = Decimal(pool.claim)
        if amount <= 0:
            continue
        claim_total += amount
        text = _("CCA — Class %(class_no)s") % {"class_no": pool.class_no}
        lines.append(line(expense_account, amount, text, "cca"))
        lines.append(line(accumulated_cca, -amount, text))
    expense, accumulated = book_amortization(organisation, claims.year_start, claims.year_end)
    reversed_total = sum(expense.values(), ZERO)
    accounts = {
        account.pk: account
        for account in Account._base_manager.filter(
            organisation=organisation, pk__in=[*expense, *accumulated]
        )
    }
    text = _("Book amortization taken out of the tax book")
    for account_id, net in sorted(expense.items()):
        lines.append(line(accounts[account_id], -net, text, "amortization"))
    for account_id, net in sorted(accumulated.items()):
        lines.append(line(accounts[account_id], net, text))
    difference = reversed_total - sum(accumulated.values(), ZERO)
    if difference:
        lines.append(line(accumulated_cca, difference, text))
    return lines, claim_total, reversed_total


def post_claims(organisation: Any, tax_year: int, *, user: Any = None) -> CCAClaimSet:
    """Post the year's CCA claim to the tax book (module docstring)."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.models import JournalCategory, JournalType
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec
    from numo9.orgsettings.locks import LockedPeriod
    from numo9.orgsettings.models import LockModule

    person = person_of(user)
    with org_context(organisation), transaction.atomic(), acting_as(person):
        serialise(organisation)
        created = ensure_claim_set(organisation, tax_year, user=person)
        claims: CCAClaimSet = CCAClaimSet.objects.select_for_update().get(pk=created.pk)
        if claims.status == ClaimStatus.POSTED:
            raise refuse(
                _(
                    "The CCA claim for the tax year %(year)s is already posted (journal "
                    "%(journal)s)."
                ),
                "tax.cca.already_posted",
                year=tax_year,
                journal=journal_label(claims.journal),
            )
        locked = lock_refusal(organisation, claims.year_end, person)
        if locked is not None:
            raise locked
        effect = impact(organisation, tax_year)
        lines, claim_total, reversed_total = journal_lines(organisation, claims, person)
        if not lines:
            raise refuse(
                _(
                    "There is nothing to post for the tax year %(year)s: no class has a claim and "
                    "no book amortization is in the tax book."
                ),
                "tax.cca.nothing_to_post",
                year=tax_year,
            )
        spec = JournalSpec(
            date=claims.year_end,
            lines=tuple(lines),
            type=JournalType.ADJUSTMENT,
            journal_type=JournalCategory.TAX_ADJUSTMENT,
            narration=_("CCA claim — tax year ending %(date)s")
            % {"date": human_date(claims.year_end)},
            source_type=SOURCE_TYPE,
            source_id=str(claims.public_id),
        )
        try:
            entry = post_journal(
                spec, organisation=organisation, user=person, module=LockModule.TAX, caller=CALLER
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, claims.year_end) from error
        claims.status = ClaimStatus.POSTED
        claims.journal = entry
        claims.posted_at = timezone.now()
        claims.posted_by = person
        claims.claim_total = claim_total
        claims.amortization_reversed = reversed_total
        claims.ni_before_cca = effect.ni_before_cca
        claims.ni_after_cca = effect.ni_after_cca
        claims.save()
        take_version(claims, None, person)
        carried = record_carry_forward(claims, effect.carry_forward)
        mark_changed(claims, "posted")
        audit.record(
            "assets.cca_claim.posted",
            obj=claims,
            meta={
                "tax_year": tax_year,
                "journal": journal_label(entry),
                "claim": f"{claim_total:.2f}",
                "amortization_reversed": f"{reversed_total:.2f}",
                "ni_before_cca": f"{effect.ni_before_cca:.2f}",
                "ni_after_cca": f"{effect.ni_after_cca:.2f}",
                "carry_forward": f"{carried:.2f}",
            },
            actor=person,
        )
        return claims


def record_carry_forward(claims: CCAClaimSet, amount: Decimal) -> Decimal:
    """Write the year's non-capital loss carried forward from the posted claim (I-03-T15): the
    row of the loss year holds ``amount`` created (none when the year has no loss). Runs inside
    the posting's transaction."""
    from .cca_models import LossCarryForward

    row: LossCarryForward | None = LossCarryForward.objects.filter(tax_year=claims.tax_year).first()
    if amount <= 0:
        if row is not None:
            row.delete()
        return ZERO
    if row is None:
        row = LossCarryForward(organisation=claims.organisation, tax_year=claims.tax_year)
    row.claim_set = claims
    row.amount_created = amount
    row.applied = min(Decimal(row.applied), amount)
    row.save()
    return amount


# ---- saving claims with optimistic locking (I-03-T18) --------------------------------------------


def closing_ucc(pool: Any) -> Decimal:
    """The UCC carried to the next year (I-03-T16): UCC before CCA − claim — a claim below the
    maximum leaves the unclaimed CCA in the pool — or 0.00 when the class closes at the year end
    with a recapture or a terminal loss (I-03-T10)."""
    if Decimal(pool.recapture) or Decimal(pool.terminal_loss):
        return ZERO
    return Decimal(pool.ucc_before_cca) - Decimal(pool.claim)


class ClaimsInvalid(ValidationError):
    """Claims the rules refuse: ``error_dict`` maps each class number to its errors."""


def take_version(claims: CCAClaimSet, expected: int | None, person: Any) -> int:
    """Move the claim set to its next version if it is still at ``expected`` (``None`` = any):
    one conditional UPDATE, so of two saves made from the same version exactly one wins and the
    other is refused (``tax.cca.conflict``) — no lost update."""
    from django.db.models import F

    rows = CCAClaimSet._base_manager.filter(pk=claims.pk)
    if expected is not None:
        rows = rows.filter(version=expected)
    if not rows.update(version=F("version") + 1, changed_by=person):
        current = CCAClaimSet._base_manager.filter(pk=claims.pk).select_related("changed_by").get()
        who = current.changed_by
        raise refuse(
            _(
                "Someone else saved this CCA claim since you opened it (now version "
                "%(version)s, by %(who)s): nothing was saved. Reload to see their changes."
            ),
            "tax.cca.conflict",
            version=current.version,
            who=(who.name or who.email) if who is not None else _("Numo9"),
        )
    version = int(
        CCAClaimSet._base_manager.filter(pk=claims.pk).values_list("version", flat=True).get()
    )
    claims.version, claims.changed_by = version, person
    return version


def save_claims(
    organisation: Any,
    tax_year: int,
    claims: dict[str, Decimal],
    *,
    version: int | None,
    claim_max_even_if_loss: bool | None = None,
    user: Any = None,
) -> CCAClaimSet:
    """Save the claims typed on the schedule (``{class_no: amount}``) and the loss toggle, made
    from ``version`` of the claim set (I-03-T18): refused when the set is posted
    (``tax.cca.posted``) or moved on (``tax.cca.conflict``); every class's claim within 0 … its
    maximum CCA (``ClaimsInvalid``, every problem at once, nothing saved). Marks G-08 out of
    date.

    "Claim maximum even if it creates or increases a loss" (I-03-T11): while the toggle is on —
    turned on by this save (``claim_max_even_if_loss=True``) or already on and not turned off —
    every class claims its maximum CCA, whatever was typed; turning it off keeps the claims
    typed. Each saved class's closing UCC follows its claim (``closing_ucc``, I-03-T16)."""
    from django.db import transaction

    from numo9.ledger.renumber import acting_as

    from .cca_models import CCAPool

    person = person_of(user)
    with org_context(organisation), transaction.atomic(), acting_as(person):
        found = ensure_claim_set(organisation, tax_year, user=person)
        current: CCAClaimSet = CCAClaimSet.objects.select_for_update().get(pk=found.pk)
        if not current.editable:
            raise refuse(
                _(
                    "The CCA claim for the tax year %(year)s is posted: reopen it before changing "
                    "the claims."
                ),
                "tax.cca.posted",
                year=tax_year,
            )
        take_version(current, version, person)
        pools = {pool.class_no: pool for pool in year_pools(organisation, tax_year)}
        maximum = (
            current.claim_max_even_if_loss
            if claim_max_even_if_loss is None
            else claim_max_even_if_loss
        )
        if maximum:  # I-03-T11: every class claims its maximum
            claims = {class_no: Decimal(pool.max_cca) for class_no, pool in pools.items()}
        errors: dict[str, list[ValidationError]] = {}
        changed: list[CCAPool] = []
        for class_no, amount in claims.items():
            pool = pools.get(str(class_no))
            if pool is None:
                errors[str(class_no)] = [
                    ValidationError(
                        _("There is no Class %(class_no)s pool in the tax year %(year)s.")
                        % {"class_no": class_no, "year": tax_year},
                        code="tax.cca.unknown_class",
                    )
                ]
                continue
            pool.claim = Decimal(amount).quantize(Decimal("0.01"))
            try:
                pool.clean()
            except ValidationError as error:
                problems: list[ValidationError] = getattr(error, "error_dict", {}).get("claim", [])
                errors[pool.class_no] = problems or [error]
                continue
            changed.append(pool)
        if errors:
            raise ClaimsInvalid(errors)
        for pool in changed:
            pool.closing_ucc = closing_ucc(pool)  # I-03-T16: the unclaimed UCC carries forward
            pool.save()
        if claim_max_even_if_loss is not None:
            current.claim_max_even_if_loss = claim_max_even_if_loss
            current.save(update_fields=["claim_max_even_if_loss", "updated_at"])
        mark_changed(current, "claims_saved")
        return current


# ---- reopen (I-03-T17) ---------------------------------------------------------------------------

#: The shortest reason accepted for reopening a posted claim.
MIN_REASON = 10


def reopen_claims(
    organisation: Any, tax_year: int, *, reason: str, user: Any = None
) -> CCAClaimSet:
    """Reopen the year's posted claim (module docstring, "Reopen")."""
    from django.db import transaction
    from django.utils import timezone

    from numo9.audit import service as audit
    from numo9.ledger.periods import PeriodClosed
    from numo9.ledger.renumber import acting_as
    from numo9.ledger.services import reverse
    from numo9.orgsettings.locks import LockedPeriod
    from numo9.orgsettings.models import LockModule

    from .cca_models import LossCarryForward

    person = person_of(user)
    reason = " ".join((reason or "").split())
    if len(reason) < MIN_REASON:
        raise refuse(
            _("Say why the CCA claim is reopened (%(min)s characters at least)."),
            "tax.cca.reason_required",
            min=MIN_REASON,
        )
    with org_context(organisation), transaction.atomic(), acting_as(person):
        serialise(organisation)
        claims: CCAClaimSet | None = (
            CCAClaimSet.objects.select_for_update().filter(tax_year=tax_year).first()
        )
        if claims is None or claims.status != ClaimStatus.POSTED:
            raise refuse(
                _(
                    "The CCA claim for the tax year %(year)s isn't posted: there is nothing to "
                    "reopen."
                ),
                "tax.cca.not_posted",
                year=tax_year,
            )
        locked = lock_refusal(organisation, claims.year_end, person)
        if locked is not None:
            raise locked
        carried: LossCarryForward | None = LossCarryForward.objects.filter(
            tax_year=tax_year
        ).first()
        if carried is not None and carried.applied > 0:
            raise refuse(
                _(
                    "%(applied)s of the tax year %(year)s's loss has been applied in a later year: "
                    "undo that first."
                ),
                "tax.cca.loss_applied",
                applied=f"{carried.applied:,.2f}",
                year=tax_year,
            )
        assert claims.journal is not None  # noqa: S101 — posted ⇒ journal (database rule)
        try:
            reversal = reverse(
                claims.journal,
                date=claims.year_end,
                narration=_("Reopened CCA claim, tax year %(year)s — %(reason)s")
                % {"year": tax_year, "reason": reason},
                user=person,
                module=LockModule.TAX,
            )
        except (LockedPeriod, PeriodClosed) as error:
            raise posting_refusal(error, claims.year_end) from error
        if carried is not None:
            carried.delete()
        claims.status = ClaimStatus.REOPENED
        claims.reversal_journal = reversal
        claims.reopened_at = timezone.now()
        claims.reopened_by = person
        claims.reopen_reason = reason[:500]
        claims.save()
        take_version(claims, None, person)
        mark_changed(claims, "reopened")
        audit.record(
            "assets.cca_claim.reopened",
            obj=claims,
            meta={
                "tax_year": tax_year,
                "journal": journal_label(claims.journal),
                "reversal": journal_label(reversal),
                "claim": f"{claims.claim_total:.2f}",
                "reason": reason[:500],
            },
            actor=person,
        )
        return claims


def journal_label(entry: Any) -> str:
    from .runs import journal_label as label

    return label(entry)


__all__ = [
    "CALLER",
    "CONFLICT_CODES",
    "CCARefused",
    "ClaimsInvalid",
    "cca_accounts",
    "ensure_claim_set",
    "lock_refusal",
    "post_claims",
    "record_carry_forward",
    "reopen_claims",
    "save_claims",
]
