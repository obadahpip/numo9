"""TD1 claims of workers (M-04).

Capture (M-04-T04):

- ``capture(worker, jurisdiction, tax_year, total_claim_amount, *, user, **fields)`` — records
  the TD1 of one jurisdiction and year (a new form, or the one already starting that day is
  updated); ``effective_from`` defaults to 1 January of the year. When the worker has both the
  federal TD1 and the provincial one (TP-1015.3 in Quebec) of their province of employment for the
  year, the open onboarding task ``td1`` (M-04-T03) is completed;
- ``attach_signed_form(claim, document, user)`` / ``signed_forms(claim)`` — the signed form is an
  A-06 document attached to the claim (virus-scanned; quarantined files refused by A-06);
- ``claims_of(worker, tax_year)`` — the live forms of a year, by jurisdiction and start date.

Claim codes (M-04-T05) — data, never code: the claim-code table of the payroll edition in force
(N-12 ``ClaimCode`` rows: code, claim from / to, TC) per jurisdiction:

- ``resolve_code(total, table, exempt=False)`` → ``(code, tc)`` — the pure rule: exempt → ``E``;
  0 → code 0; else the lowest code ≥ 1 whose range holds the amount (a shared bound takes the
  lower code); above the last closed range, or no table for the jurisdiction (Quebec's
  TP-1015.3 works on amounts) → ``X`` with the amount itself;
- ``resolve(total, jurisdiction, day, exempt=False)`` → ``ResolvedClaim`` with the edition in force
  on ``day`` (``edition_for``; refused when no edition of that tax year is in force — the January
  and July editions each use their own table);
- ``resolve_claim(claim, day=None)`` / ``stamp_code(claim)`` — a saved form stores the code worked
  out for the day it applies from, with the edition (blank until an edition of the year is
  loaded). Calculations re-read the code for each pay date (``claim_for``, M-04-T06).
"""

from __future__ import annotations

import datetime as dt
import functools
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils.translation import gettext_lazy as _

from numo9.payroll.constants import ClaimCodeRange
from numo9.payroll.jurisdictions import FEDERAL

from .models import PeopleError, Worker
from .td1_models import CODE_BEYOND, CODE_EXEMPT, TD1Claim

RECORD_TYPE = "people.TD1Claim"
#: Fields ``capture`` accepts besides the amount.
CAPTURE_FIELDS = frozenset(
    {
        "effective_from",
        "lines",
        "additional_tax",
        "multiple_employers",
        "non_resident",
        "exempt",
        "prescribed_zone",
        "source",
        "signed_on",
    }
)


def claims_of(worker: Worker, tax_year: int) -> list[TD1Claim]:
    return list(
        TD1Claim.objects.filter(worker=worker, tax_year=tax_year, deleted_at__isnull=True).order_by(
            "jurisdiction", "effective_from"
        )
    )


@transaction.atomic
def capture(
    worker: Worker,
    jurisdiction: str,
    tax_year: int,
    total_claim_amount: Decimal | str | int,
    *,
    user: Any = None,
    **fields: Any,
) -> TD1Claim:
    unknown = set(fields) - CAPTURE_FIELDS
    if unknown:
        raise TypeError(f"capture() got unexpected fields: {sorted(unknown)}")
    start: dt.date = fields.pop("effective_from", None) or dt.date(int(tax_year), 1, 1)
    row = (
        TD1Claim.objects.select_for_update()
        .filter(
            worker=worker,
            jurisdiction=jurisdiction,
            tax_year=tax_year,
            effective_from=start,
            deleted_at__isnull=True,
        )
        .first()
    )
    if row is None:
        row = TD1Claim(
            organisation_id=worker.organisation_id,
            worker=worker,
            jurisdiction=jurisdiction,
            tax_year=tax_year,
            effective_from=start,
        )
        if getattr(user, "is_authenticated", False):
            row.created_by = user
    row.total_claim_amount = Decimal(str(total_claim_amount))
    for name, value in fields.items():
        setattr(row, name, value)
    row.save()
    _complete_checklist_task(worker, tax_year, user)
    return row


def attach_signed_form(claim: TD1Claim, document: Any, user: Any = None) -> Any:
    from numo9.files.attachments import attach

    if claim.deleted_at is not None:
        raise PeopleError.on(
            "claim",
            _("This TD1 was removed: attach the form to the current one."),
            "people.td1.removed",
        )
    return attach(document, RECORD_TYPE, claim.public_id, user=user)


def signed_forms(claim: TD1Claim) -> list[Any]:
    from numo9.files.attachments import attachments_of

    return [a.document for a in attachments_of(RECORD_TYPE, claim.public_id)]


def complete_for_year(worker: Worker, tax_year: int) -> bool:
    """Both forms of the year are on file: federal and the province of employment's."""
    from .provinces import current_province

    have = {c.jurisdiction for c in claims_of(worker, tax_year)}
    return FEDERAL in have and current_province(worker) in have


def _complete_checklist_task(worker: Worker, tax_year: int, user: Any) -> None:
    """Complete the open onboarding task ``td1`` (M-04-T03) once both forms are on file."""
    if not getattr(user, "is_authenticated", False) or not complete_for_year(worker, tax_year):
        return
    from .checklist_models import ItemStatus, WorkerChecklistItem
    from .checklists import complete_item

    for item in WorkerChecklistItem.objects.filter(
        checklist__worker=worker,
        checklist__kind="onboarding",
        code="td1",
        status=ItemStatus.OPEN,
        deleted_at__isnull=True,
    ):
        complete_item(item, user, note=str(_("Federal and provincial TD1 on file.")))


# ---- claim codes (M-04-T05) ---------------------------------------------------------------------


@dataclass(frozen=True)
class ResolvedClaim:
    """A total claim amount read against an edition's claim-code table.

    ``code`` — ``"0"`` … ``"10"``, ``"E"`` (exempt) or ``"X"`` (the amount itself: above the
    table's last range, or no table for the jurisdiction — Quebec's TP-1015.3); ``tc`` — the claim
    amount the tax calculation uses (the code's TC, or the amount itself for "E" / "X");
    ``from_table`` — the code came from a row of the table.
    """

    jurisdiction: str
    total_claim_amount: Decimal
    code: str
    tc: Decimal
    from_table: bool
    edition_id: int | None = None
    edition_name: str = ""


def resolve_code(
    total: Decimal, table: Sequence[ClaimCodeRange], *, exempt: bool = False
) -> tuple[str, Decimal]:
    """``(code, tc)`` of ``total`` in ``table`` (pure function — the edition's rows).

    Exempt → ``E`` (no tax deducted); 0 → code 0; else the lowest code ≥ 1 whose range holds the
    amount (an amount on a shared bound takes the lower code); none (above the last closed range,
    or no table) → ``X`` with the amount itself.
    """
    amount = Decimal(total)
    if exempt:
        return CODE_EXEMPT, amount
    if amount == 0:
        nil = next((row for row in table if row.code == 0), None)
        return "0", (nil.tc if nil is not None else Decimal(0))
    for row in sorted(table, key=lambda r: r.code):
        if row.code == 0:
            continue
        if row.claim_from <= amount and (row.claim_to is None or amount <= row.claim_to):
            return str(row.code), row.tc
    return CODE_BEYOND, amount


@functools.lru_cache(maxsize=256)
def _table(edition_id: int, jurisdiction: str) -> tuple[ClaimCodeRange, ...]:
    """The claim-code rows of one jurisdiction in an edition. The figures of an edition in force
    never change (ADR-0015), so an entry never goes stale."""
    from numo9.payroll.models import ClaimCode

    return tuple(
        ClaimCodeRange(row.code, row.claim_from, row.claim_to, row.tc)
        for row in ClaimCode.objects.filter(
            edition_id=edition_id, jurisdiction=jurisdiction
        ).order_by("code")
    )


def clear_cache() -> None:
    _table.cache_clear()


def resolve(
    total: Decimal | str | int, jurisdiction: str, day: dt.date, *, exempt: bool = False
) -> ResolvedClaim:
    """The claim code of ``total`` for ``jurisdiction`` in the edition in force on ``day`` (the pay
    date; N-12 ``edition_for``). Refused (``PayrollError``) when no edition of that tax year is in
    force — the caller decides (a stored claim keeps a blank code until one is loaded)."""
    from numo9.payroll.models import PayrollError
    from numo9.payroll.resolver import edition_for

    edition = edition_for(jurisdiction, day)
    if edition.tax_year != day.year:
        raise PayrollError.on(
            "pay_date",
            _("No %(year)s payroll tables are in force: the claim code can't be worked out yet.")
            % {"year": day.year},
            "people.td1.no_edition",
        )
    amount = Decimal(str(total))
    table = _table(int(edition.pk), jurisdiction)
    code, tc = resolve_code(amount, table, exempt=exempt)
    return ResolvedClaim(
        jurisdiction=jurisdiction,
        total_claim_amount=amount,
        code=code,
        tc=tc,
        from_table=code not in (CODE_EXEMPT, CODE_BEYOND),
        edition_id=int(edition.pk),
        edition_name=edition.name,
    )


def resolve_claim(claim: TD1Claim, day: dt.date | None = None) -> ResolvedClaim | None:
    """The claim's code on ``day`` (default: the day the form applies from); ``None`` when no
    edition of the tax year is in force."""
    from numo9.payroll.models import PayrollError

    try:
        return resolve(
            claim.total_claim_amount,
            claim.jurisdiction,
            day or claim.effective_from,
            exempt=claim.exempt,
        )
    except PayrollError:
        return None


def stamp_code(claim: TD1Claim) -> None:
    """Store the claim code (and its edition) worked out for the day the form applies from."""
    found = resolve_claim(claim)
    claim.claim_code = found.code if found is not None else ""
    claim.claim_code_edition_id = found.edition_id if found is not None else None
