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
from .td1_models import CODE_BEYOND, CODE_EXEMPT, TD1Claim, form_name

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


# ---- the TD1 of a pay date, default and "TD1 missing" (M-04-T06) ------------------------------


@dataclass(frozen=True)
class ClaimForPay:
    """One jurisdiction's claim on a pay date: from the worker's form, or the default (the basic
    personal amount of the edition, ``defaulted``)."""

    jurisdiction: str
    form_name: str
    code: str
    tc: Decimal
    total_claim_amount: Decimal
    defaulted: bool
    exempt: bool = False
    claim: TD1Claim | None = None


@dataclass(frozen=True)
class TD1ForPay:
    """What the tax calculation (N-04) uses for a worker on a pay date (``claim_for``)."""

    worker_id: int
    pay_date: dt.date
    tax_year: int
    province: str
    federal: ClaimForPay
    provincial: ClaimForPay
    additional_tax: Decimal
    prescribed_zone: bool
    edition_id: int
    edition_name: str

    @property
    def missing(self) -> tuple[str, ...]:
        """The forms not on file (``("TD1", "TD1ON")``) — the "TD1 missing" flag."""
        return tuple(c.form_name for c in (self.federal, self.provincial) if c.defaulted)

    @property
    def td1_missing(self) -> bool:
        return bool(self.missing)


@dataclass(frozen=True)
class TD1Missing:
    """A pre-flight / profile warning: the worker's forms missing for the tax year."""

    worker: Worker
    tax_year: int
    forms: tuple[str, ...]
    message: str
    code: str = "people.td1.missing"


def province_for_pay(worker: Worker, pay_date: dt.date) -> str:
    """The province of employment on the pay date (M-01-T04 history)."""
    from .provinces import current_province, province_on

    return province_on(worker, pay_date) or current_province(worker, pay_date)


def form_on(worker: Worker, jurisdiction: str, pay_date: dt.date) -> TD1Claim | None:
    """The worker's form for ``jurisdiction`` in force on the pay date: the latest one of the pay
    date's tax year that applies from that day or earlier."""
    found: TD1Claim | None = (
        TD1Claim.objects.filter(
            worker=worker,
            jurisdiction=jurisdiction,
            tax_year=pay_date.year,
            effective_from__lte=pay_date,
            deleted_at__isnull=True,
        )
        .order_by("-effective_from", "-id")
        .first()
    )
    return found


def forms_missing(worker: Worker, pay_date: dt.date) -> tuple[str, ...]:
    """Names of the forms (federal, then the province's) not on file for the pay date — empty
    for a worker paid without withholding (contractor treatment, N-11 ``payroll_treatment``).
    Needs no payroll edition: the pre-flight warns even before the tables are loaded."""
    from .classification import payroll_treatment

    if not payroll_treatment(worker, pay_date).withhold_income_tax:
        return ()
    province = province_for_pay(worker, pay_date)
    return tuple(
        form_name(code) for code in (FEDERAL, province) if form_on(worker, code, pay_date) is None
    )


def has_td1(worker: Worker, pay_date: dt.date) -> bool:
    """Both forms (federal and the province of employment's) are on file for the pay date —
    or none is needed (contractor treatment)."""
    return not forms_missing(worker, pay_date)


def missing_message(worker: Worker, tax_year: int, forms: Sequence[str]) -> str:
    """``Luc Tremblay has no 2026 TD1 or TD1ON. The basic personal amount is used until one is
    entered.``"""
    names = (
        forms[0]
        if len(forms) == 1
        else _("%(first)s or %(second)s") % {"first": forms[0], "second": forms[1]}
    )
    return str(
        _(
            "%(name)s has no %(year)s %(forms)s. The basic personal amount is used until one "
            "is entered."
        )
        % {"name": worker.display_name, "year": tax_year, "forms": names}
    )


def missing_td1(workers: Any, pay_date: dt.date) -> list[TD1Missing]:
    """The pre-flight warnings of a pay run (N-02-T06): one per worker whose TD1 is missing on the
    pay date, with the forms and the message the run shows. A warning, never a block: the default
    claim applies (M-04 business rule)."""
    found: list[TD1Missing] = []
    for worker in workers:
        forms = forms_missing(worker, pay_date)
        if forms:
            found.append(
                TD1Missing(
                    worker, pay_date.year, forms, missing_message(worker, pay_date.year, forms)
                )
            )
    return found


def _for_pay(
    worker: Worker,
    jurisdiction: str,
    pay_date: dt.date,
    table: tuple[ClaimCodeRange, ...],
    basic_personal_amount: Decimal,
) -> ClaimForPay:
    claim = form_on(worker, jurisdiction, pay_date)
    if claim is None:
        code, _tc = resolve_code(basic_personal_amount, table)
        return ClaimForPay(
            jurisdiction,
            form_name(jurisdiction),
            code,
            basic_personal_amount,
            basic_personal_amount,
            defaulted=True,
        )
    code, tc = resolve_code(claim.total_claim_amount, table, exempt=claim.exempt)
    return ClaimForPay(
        jurisdiction,
        claim.form_name,
        code,
        tc,
        claim.total_claim_amount,
        defaulted=False,
        exempt=claim.exempt,
        claim=claim,
    )


def claim_for(worker: Worker, pay_date: dt.date) -> TD1ForPay:
    """The TD1 claims the tax calculation uses on a pay date (the seam for N-04 and the N-02
    pre-flight): the federal form and the one of the province of employment on that day, each
    read against the claim-code table of the edition in force (``constants_for``, N-01). A form
    not on file is replaced by the **basic personal amount** of the edition (federal BPAF,
    provincial BPA — claim code 1) and flagged (``td1_missing`` / ``missing``). Additional tax
    per pay and the prescribed-zone flag come from the federal form. ``PayrollError`` when no
    edition of the pay date's tax year is in force."""
    from numo9.payroll.constants import constants_for

    province = province_for_pay(worker, pay_date)
    constants = constants_for(pay_date, province)
    federal = _for_pay(worker, FEDERAL, pay_date, constants.federal_claim_codes, constants.bpaf_max)
    provincial = _for_pay(
        worker, province, pay_date, constants.provincial_claim_codes, constants.provincial_bpa
    )
    form = federal.claim
    return TD1ForPay(
        worker_id=int(worker.pk),
        pay_date=pay_date,
        tax_year=pay_date.year,
        province=province,
        federal=federal,
        provincial=provincial,
        additional_tax=form.additional_tax if form is not None else Decimal(0),
        prescribed_zone=bool(form is not None and form.prescribed_zone),
        edition_id=constants.edition_id,
        edition_name=constants.edition_name,
    )
