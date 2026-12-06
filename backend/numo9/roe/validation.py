"""Validation of an ROE, block by block (N-09-T05).

``validate(roe)`` returns a ``Report``: every problem found, each tied to its ROE block
(``"5"``, ``"15C"``, ``"17A"``…) with a stable ``roe.v.…`` code, a message that names the cause
and the fix, and a severity — ``error`` ("Fix before continuing": the ROE can't be marked ready
or exported) or ``warning`` ("Check": shown, never blocking). ``Report.as_dict()`` is what the API
and the form's validation chips read: per block ``ok`` / ``warning`` / ``error`` and the issues,
the screen's sections in order, and the counts.

The numbers come from the reference data (docs/payroll/roe.md, ``data/roe_reference.json``), never
from code: the pay-period lookback per pay-period type (``ROEPayPeriodRule``: 15A / 15C / 15B
counts), the reasons that need a comment (``ROEReasonCode.needs_comment``) or refuse a recall,
the block 17 / 19 codes (``ROEMoneyCode``) and the ``validation`` limits (lines per block,
comment length, days in a pay period, codes that need dates, telephone digits).

Rules, per block:

- 2 — the ROE amended must be submitted (it has a serial number);
- 3 — payroll reference length;
- 4 / 7 — employer's legal name, address, city, province and postal code (organisation
  settings); 5 — an RP program account in force on the final pay period end;
- 6 — a known pay-period type;
- 8 — a SIN on file; 9 — legal names, address, city, postal code of the worker;
- 10 / 11 / 12 — dates in order; first day worked not before the hire date (check) and after the
  last day paid of the worker's previous submitted ROE; block 12 at most one pay period after
  block 11;
- 13 — occupation given (check) and its length;
- 14 — recall date after the last day paid, refused for reasons without recall;
- 15A — total insurable hours given; more than 0 when there are insurable earnings;
- 15B — given, and equal to the sum of the first N pay periods of 15C (N = the 15B count);
- 15C — pay period 1 given, numbers consecutive from 1, no more than the type's count, and at
  least the pay periods between the first day worked and the final pay period end (up to the
  count) — a period without earnings is reported as 0.00;
- 16 — an active reason; contact name and a 10-digit telephone;
- 17A — codes that need dates (code 3) have a start and end date, the others none; amount > 0;
- 17B — holiday after the last day paid; amount > 0; 17A / 17B / 17C / 19 line limits;
- 17C — amount > 0;
- 18 — required for reasons that need a comment; length;
- 19 — start date after the last day paid; amount > 0;
- 20 — English or French.

``require_valid(roe)`` raises ``RoeError`` (``roe.incomplete``) listing the errors — the guard of
"mark ready" and the export.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cache
from typing import Any

from django.utils.translation import gettext as _

from numo9.orgsettings.validators import normalise_postal_code
from numo9.tenancy.context import org_context

from .identity import employee, employer
from .models import (
    FILED,
    ROE,
    Language,
    PaymentBlock,
    RecallCode,
    RoeError,
    ROEPayPeriodRule,
    ROEReasonCode,
    ROEStatus,
)
from .seed import load_reference

ERROR = "error"
WARNING = "warning"
ZERO = Decimal("0")
POSTAL_RE = re.compile(r"^[A-Z]\d[A-Z] ?\d[A-Z]\d$")

#: The form's sections, in order, with the blocks each shows (wireframe order of the ROE form).
SECTIONS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("identification", ("1", "2", "3")),
    ("employer", ("4", "5", "7")),
    ("employee", ("8", "9", "13", "20")),
    ("period", ("6", "10", "11", "12")),
    ("insurable", ("15A", "15B", "15C")),
    ("reason", ("14", "16", "18")),
    ("final_pay", ("17A", "17B", "17C", "19")),
)
BLOCKS: tuple[str, ...] = tuple(block for _section, blocks in SECTIONS for block in blocks)


@dataclass(frozen=True)
class Issue:
    block: str
    field: str
    code: str
    message: str
    severity: str = ERROR

    def as_dict(self) -> dict[str, str]:
        return {
            "block": self.block,
            "field": self.field,
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
        }


@dataclass
class Report:
    issues: list[Issue] = field(default_factory=list)

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == WARNING]

    @property
    def valid(self) -> bool:
        return not self.errors

    def block_status(self, block: str) -> str:
        found = {i.severity for i in self.issues if i.block == block}
        return ERROR if ERROR in found else WARNING if WARNING in found else "ok"

    def codes(self) -> list[str]:
        return [i.code for i in self.issues]

    def as_dict(self) -> dict[str, Any]:
        return {
            "valid": self.valid,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "blocks": {
                block: {
                    "status": self.block_status(block),
                    "issues": [i.as_dict() for i in self.issues if i.block == block],
                }
                for block in BLOCKS
            },
            "sections": [
                {
                    "key": key,
                    "blocks": list(blocks),
                    "status": _worst(self.block_status(b) for b in blocks),
                }
                for key, blocks in SECTIONS
            ],
        }


def _worst(statuses: Iterable[str]) -> str:
    seen = set(statuses)
    return ERROR if ERROR in seen else WARNING if WARNING in seen else "ok"


@cache
def limits() -> dict[str, Any]:
    data: dict[str, Any] = load_reference()["validation"]
    return data


def _digits(value: str) -> str:
    return re.sub(r"\D", "", value or "")


def _day(value: dt.date) -> str:
    return value.isoformat()


class _Checker:
    def __init__(self, roe: ROE) -> None:
        self.roe = roe
        self.report = Report()
        self.limits = limits()
        self.rule = ROEPayPeriodRule.objects.filter(code=roe.pay_period_type).first()
        self.periods = list(roe.pay_periods.all().order_by("period_number"))
        self.payments = list(roe.payments.all())

    def add(
        self, block: str, field_name: str, code: str, message: str, severity: str = ERROR
    ) -> None:
        self.report.issues.append(Issue(block, field_name, f"roe.v.{code}", message, severity))

    def run(self) -> Report:
        for check in (
            self.identification,
            self.employer,
            self.employee,
            self.pay_period_type,
            self.dates,
            self.occupation,
            self.recall,
            self.insurable,
            self.reason,
            self.payments_blocks,
            self.language,
        ):
            check()
        return self.report

    # ---- 1–3 ---------------------------------------------------------------------------------

    def identification(self) -> None:
        roe = self.roe
        if roe.amends_id is not None:
            amended = roe.amends
            if amended is None or amended.status not in FILED or not amended.serial_number:
                self.add(
                    "2",
                    "amends",
                    "amends_not_submitted",
                    _(
                        "Only a submitted ROE can be amended. Submit the original ROE and record "
                        "its serial number first."
                    ),
                )
        max_ref = int(self.limits["payroll_reference_max_length"])
        if len(roe.payroll_reference or "") > max_ref:
            self.add(
                "3",
                "payroll_reference",
                "too_long",
                _("The payroll reference is longer than %(max)s characters. Shorten it.")
                % {"max": max_ref},
            )

    # ---- 4, 5, 7 -----------------------------------------------------------------------------

    def employer(self) -> None:
        who = employer(self.roe)
        settings_fix = _("Add it in Settings → Organisation.")
        if not who.name:
            self.add(
                "4",
                "employer.name",
                "employer_name",
                _("The employer's legal name is missing. %(fix)s") % {"fix": settings_fix},
            )
        for name, value, label in (
            ("employer.line1", who.line1, _("street address")),
            ("employer.city", who.city, _("city")),
            ("employer.province", who.province, _("province")),
        ):
            if not value:
                self.add(
                    "4",
                    name,
                    "employer_address",
                    _("The employer's %(part)s is missing. %(fix)s")
                    % {"part": label, "fix": settings_fix},
                )
        if not who.postal_code:
            self.add(
                "7",
                "employer.postal_code",
                "employer_postal_code",
                _("The employer's postal code is missing. %(fix)s") % {"fix": settings_fix},
            )
        elif not POSTAL_RE.match(normalise_postal_code(who.postal_code)):
            self.add(
                "7",
                "employer.postal_code",
                "employer_postal_code",
                _("The employer's postal code %(code)s isn't a Canadian postal code. %(fix)s")
                % {"code": who.postal_code, "fix": settings_fix},
            )
        if not who.rp_number:
            self.add(
                "5",
                "employer.rp_number",
                "no_rp_account",
                _(
                    "No payroll program account (RP) is in force on %(day)s. Add the RP account "
                    "in Settings → Tax registrations."
                )
                % {"day": _day(self.roe.final_pay_period_end)},
            )

    # ---- 8, 9 --------------------------------------------------------------------------------

    def employee(self) -> None:
        who = employee(self.roe)
        profile_fix = _("Add it on the employee's profile.")
        if not who.has_sin:
            self.add(
                "8",
                "worker.sin",
                "no_sin",
                _("The employee's social insurance number is missing. %(fix)s")
                % {"fix": profile_fix},
            )
        for name, value, label in (
            ("worker.legal_first_name", who.first_name, _("legal first name")),
            ("worker.legal_last_name", who.last_name, _("legal last name")),
            ("worker.address_line1", who.line1, _("street address")),
            ("worker.city", who.city, _("city")),
            ("worker.postal_code", who.postal_code, _("postal code")),
        ):
            if not value:
                self.add(
                    "9",
                    name,
                    "employee_identity",
                    _("The employee's %(part)s is missing. %(fix)s")
                    % {"part": label, "fix": profile_fix},
                )

    # ---- 6, 10–12 ----------------------------------------------------------------------------

    def pay_period_type(self) -> None:
        if self.rule is None:
            self.add(
                "6",
                "pay_period_type",
                "pay_period_type",
                _("Choose the pay period type (weekly, bi-weekly, semi-monthly…)."),
            )

    def dates(self) -> None:
        roe = self.roe
        if roe.last_day_paid < roe.first_day_worked:
            self.add(
                "11",
                "last_day_paid",
                "dates_order",
                _(
                    "The last day for which paid is before the first day worked. Correct one of "
                    "them."
                ),
            )
        if roe.final_pay_period_end < roe.last_day_paid:
            self.add(
                "12",
                "final_pay_period_end",
                "dates_order",
                _(
                    "The final pay period ending date is before the last day for which paid. "
                    "Use the end of the pay period that includes the last day paid."
                ),
            )
        elif self.rule is not None:
            days = int(self.limits["period_days"].get(self.rule.code, 31))
            if (roe.final_pay_period_end - roe.last_day_paid).days >= days:
                self.add(
                    "12",
                    "final_pay_period_end",
                    "final_period_too_late",
                    _(
                        "The final pay period ending date is more than one pay period after the "
                        "last day for which paid. Use the end of the pay period that includes "
                        "%(day)s."
                    )
                    % {"day": _day(roe.last_day_paid)},
                )
        hire = roe.worker.hire_date
        if hire and roe.first_day_worked < hire:
            self.add(
                "10",
                "first_day_worked",
                "before_hire",
                _("The first day worked is before the hire date (%(hire)s). Verify both dates.")
                % {"hire": _day(hire)},
                WARNING,
            )
        previous = (
            ROE.objects.filter(
                worker_id=roe.worker_id,
                status=ROEStatus.SUBMITTED,
                deleted_at__isnull=True,
                last_day_paid__lt=roe.final_pay_period_end,
            )
            .exclude(pk=roe.pk)
            .exclude(pk=roe.amends_id)
            .order_by("-last_day_paid")
            .first()
        )
        if previous is not None and roe.first_day_worked <= previous.last_day_paid:
            self.add(
                "10",
                "first_day_worked",
                "overlaps_previous",
                _(
                    "The first day worked must be after the last day paid of the previous ROE "
                    "%(serial)s (%(day)s): report only the days since that ROE."
                )
                % {"serial": previous.serial_number, "day": _day(previous.last_day_paid)},
            )

    # ---- 13, 14 ------------------------------------------------------------------------------

    def occupation(self) -> None:
        text = (self.roe.occupation or "").strip()
        max_len = int(self.limits["occupation_max_length"])
        if not text:
            self.add(
                "13",
                "occupation",
                "no_occupation",
                _("Add the employee's occupation (job title)."),
                WARNING,
            )
        elif len(text) > max_len:
            self.add(
                "13",
                "occupation",
                "too_long",
                _("The occupation is longer than %(max)s characters. Shorten it.")
                % {"max": max_len},
            )

    def recall(self) -> None:
        roe = self.roe
        if roe.recall_code != RecallCode.EXPECTED:
            return
        if roe.reason_id is not None and not roe.reason.recall_allowed:
            self.add(
                "14",
                "recall_code",
                "recall_reason",
                _(
                    "An expected date of recall can't be given with reason %(code)s. Choose "
                    "Unknown or Not returning."
                )
                % {"code": roe.reason.code},
            )
        if roe.recall_date is not None and roe.recall_date <= roe.last_day_paid:
            self.add(
                "14",
                "recall_date",
                "recall_date",
                _(
                    "The expected date of recall must be after the last day for which paid "
                    "(%(day)s)."
                )
                % {"day": _day(roe.last_day_paid)},
            )

    # ---- 15A, 15B, 15C -----------------------------------------------------------------------

    def insurable(self) -> None:
        roe = self.roe
        earnings_total = sum((Decimal(p.amount) for p in self.periods), ZERO)
        if roe.insurable_hours is None:
            self.add(
                "15A",
                "insurable_hours",
                "required",
                _("Enter the total insurable hours of the pay periods reported."),
            )
        elif Decimal(roe.insurable_hours) <= 0 and earnings_total > 0:
            self.add(
                "15A",
                "insurable_hours",
                "hours_without_earnings",
                _(
                    "Insurable earnings are reported but no insurable hours. Enter the hours "
                    "worked or paid in those pay periods."
                ),
            )
        numbers = [p.period_number for p in self.periods]
        if not numbers or numbers[0] != 1:
            self.add(
                "15C",
                "pay_periods",
                "no_final_period",
                _(
                    "Enter the insurable earnings of pay period 1 (the final pay period), even "
                    "0.00."
                ),
            )
        elif numbers != list(range(1, len(numbers) + 1)):
            missing = sorted(set(range(1, numbers[-1] + 1)) - set(numbers))
            self.add(
                "15C",
                "pay_periods",
                "gap",
                _(
                    "Pay periods %(missing)s are missing. Report every pay period in order — a "
                    "period without earnings as 0.00."
                )
                % {"missing": ", ".join(str(n) for n in missing)},
            )
        if self.rule is not None:
            self._lookback(numbers)
        if roe.insurable_earnings is None:
            self.add(
                "15B",
                "insurable_earnings",
                "required",
                _("Enter the total insurable earnings."),
            )
        elif self.rule is not None and numbers:
            expected = sum(
                (
                    Decimal(p.amount)
                    for p in self.periods
                    if p.period_number <= self.rule.total_earnings_periods
                ),
                ZERO,
            )
            if Decimal(roe.insurable_earnings) != expected:
                self.add(
                    "15B",
                    "insurable_earnings",
                    "total_mismatch",
                    _(
                        "Total insurable earnings (%(total)s) must equal the sum of the last "
                        "%(count)s pay periods in block 15C (%(expected)s)."
                    )
                    % {
                        "total": f"{Decimal(roe.insurable_earnings):.2f}",
                        "count": self.rule.total_earnings_periods,
                        "expected": f"{expected:.2f}",
                    },
                )

    def _lookback(self, numbers: list[int]) -> None:
        rule = self.rule
        if rule is None:  # pragma: no cover - the caller checks
            return
        if numbers and numbers[-1] > rule.earnings_periods:
            self.add(
                "15C",
                "pay_periods",
                "too_many_periods",
                _(
                    "A %(type)s ROE reports at most %(count)s pay periods. Remove the pay periods "
                    "after %(count)s."
                )
                % {"type": rule.name.lower(), "count": rule.earnings_periods},
            )
        roe = self.roe
        days = (roe.final_pay_period_end - roe.first_day_worked).days + 1
        # Pay periods that certainly fall between the first day worked and the final period end.
        employed = math.floor(days * rule.periods_per_year / 365)
        expected = min(rule.earnings_periods, max(employed, 1))
        possible = math.ceil(days * rule.periods_per_year / 365) + 1
        if numbers and len(numbers) > possible:
            self.add(
                "15C",
                "pay_periods",
                "periods_before_first_day",
                _(
                    "Block 15C has %(found)s pay periods but only about %(possible)s fall between "
                    "%(first)s and %(end)s. Review the first day worked and the pay periods."
                )
                % {
                    "found": len(numbers),
                    "possible": possible,
                    "first": _day(roe.first_day_worked),
                    "end": _day(roe.final_pay_period_end),
                },
                WARNING,
            )
        if numbers and len(numbers) < expected:
            self.add(
                "15C",
                "pay_periods",
                "missing_periods",
                _(
                    "Block 15C has %(found)s pay periods but at least %(expected)s are needed "
                    "from %(first)s to %(end)s. Add the missing pay periods — 0.00 for a period "
                    "without earnings."
                )
                % {
                    "found": len(numbers),
                    "expected": expected,
                    "first": _day(roe.first_day_worked),
                    "end": _day(roe.final_pay_period_end),
                },
            )

    # ---- 16, 18 ------------------------------------------------------------------------------

    def reason(self) -> None:
        roe = self.roe
        reason: ROEReasonCode | None = roe.reason if roe.reason_id else None
        if reason is None or not reason.active:
            self.add(
                "16",
                "reason",
                "reason",
                _("Choose a current reason for issuing this ROE."),
            )
        if not (roe.contact_name or "").strip():
            self.add(
                "16",
                "contact_name",
                "contact",
                _("Add the name of the person Service Canada can contact about this ROE."),
            )
        phone_digits = int(self.limits["phone_digits"])
        phone = _digits(roe.contact_phone)
        if len(phone) == phone_digits + 1 and phone.startswith("1"):
            phone = phone[1:]
        if len(phone) < phone_digits:
            self.add(
                "16",
                "contact_phone",
                "contact_phone",
                _("Add the contact's telephone number with its area code, e.g. 416 555 0123."),
            )
        comments = (roe.comments or "").strip()
        if reason is not None and reason.needs_comment and not comments:
            self.add(
                "18",
                "comments",
                "comment_required",
                _("Reason %(code)s needs a comment: explain why the ROE is issued.")
                % {"code": reason.code},
            )
        max_len = int(self.limits["comment_max_length"])
        if len(comments) > max_len:
            self.add(
                "18",
                "comments",
                "too_long",
                _("Comments are limited to %(max)s characters. Shorten them.") % {"max": max_len},
            )

    # ---- 17A, 17B, 17C, 19 -------------------------------------------------------------------

    def payments_blocks(self) -> None:
        roe = self.roe
        max_lines: dict[str, int] = self.limits["max_lines"]
        dated: set[str] = set(self.limits["dated_vacation_codes"])
        for block in PaymentBlock.values:
            lines = [p for p in self.payments if p.block == block]
            limit = int(max_lines.get(block, 0))
            if limit and len(lines) > limit:
                self.add(
                    block,
                    "payments",
                    "too_many_lines",
                    _("Block %(block)s takes at most %(max)s lines. Combine or remove some.")
                    % {"block": block, "max": limit},
                )
        for payment in self.payments:
            block = payment.block
            if Decimal(payment.amount) <= 0:
                self.add(
                    block,
                    "payments.amount",
                    "amount",
                    _("Enter an amount above 0.00 for each line of block %(block)s, or remove it.")
                    % {"block": block},
                )
            if block == PaymentBlock.VACATION:
                if payment.code in dated and (
                    payment.start_date is None or payment.end_date is None
                ):
                    self.add(
                        block,
                        "payments.start_date",
                        "vacation_dates",
                        _("Vacation pay code %(code)s needs the vacation's start and end dates.")
                        % {"code": payment.code},
                    )
                if payment.code not in dated and (payment.start_date or payment.end_date):
                    self.add(
                        block,
                        "payments.start_date",
                        "vacation_dates",
                        _("Vacation pay code %(code)s takes no dates. Remove them.")
                        % {"code": payment.code},
                    )
            if block == PaymentBlock.STAT_HOLIDAY and (
                payment.start_date is None or payment.start_date <= roe.last_day_paid
            ):
                self.add(
                    block,
                    "payments.start_date",
                    "holiday_date",
                    _("Report only statutory holidays after the last day for which paid (%(day)s).")
                    % {"day": _day(roe.last_day_paid)},
                )
            if block == PaymentBlock.SPECIAL and (
                payment.start_date is None or payment.start_date <= roe.last_day_paid
            ):
                self.add(
                    block,
                    "payments.start_date",
                    "special_date",
                    _(
                        "A block 19 payment starts after the last day for which paid "
                        "(%(day)s). Enter its start date."
                    )
                    % {"day": _day(roe.last_day_paid)},
                )

    # ---- 20 ----------------------------------------------------------------------------------

    def language(self) -> None:
        if self.roe.language not in Language.values:
            self.add("20", "language", "language", _("Choose English or French for block 20."))


def validate(roe: ROE) -> Report:
    """Every problem of ``roe``, per block (module docstring)."""
    with org_context(roe.organisation):
        return _Checker(roe).run()


def require_valid(roe: ROE) -> Report:
    """The report, or ``RoeError`` ``roe.incomplete`` listing the errors by block."""
    report = validate(roe)
    if not report.valid:
        lines = "; ".join(f"{i.block}: {i.message}" for i in report.errors)
        raise RoeError.on(
            "__all__",
            _("This ROE isn't complete — fix %(count)s problem(s) first. %(lines)s")
            % {"count": len(report.errors), "lines": lines},
            "roe.incomplete",
        )
    return report
