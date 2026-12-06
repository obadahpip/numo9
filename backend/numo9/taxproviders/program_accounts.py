"""Program-account validation for tax payments (P-06-T06).

A payment reaches the right account only with the right number: the CRA program account
(``123456782 RT 0001`` — the 9-digit Business Number, the program identifier, a 4-digit reference
number) or the Revenu Québec file number (``1234567890 TQ 0001``). The program identifiers are
**data** (``data/program_accounts.json``: RT GST/HST, RP payroll, RC corporate income tax, TQ QST,
RS Québec source deductions — agency, pattern, whether the first 9 digits are a BN, the
obligation kinds each pays), so a new program is added without code.

``parse(value, *, programs=None, obligation=None)`` → ``ProgramAccount`` (compact number, BN,
program, reference, agency, display form) or a ``ValidationError`` with a stable code and a
message that says what to fix:

- ``taxproviders.account.required`` — empty;
- ``taxproviders.account.format`` — doesn't look like any known program account;
- ``taxproviders.account.bn_check_digit`` — the BN's check digit is wrong (the CRA's Luhn
  check, ``numo9.orgsettings.validators.luhn_valid``, A-05);
- ``taxproviders.account.reference`` — reference number 0000;
- ``taxproviders.account.program`` — a real account of the wrong program for what is paid (an RP
  account given for a GST/HST payment — the P-06 risk "wrong program account (RT vs RP)").

``remittance_reference(account, period_end)`` — the reference a bill payment carries: the compact
number and the period end (``123456782RT0001 20260930``).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from numo9.orgsettings.validators import luhn_valid

DATA = Path(__file__).with_name("data") / "program_accounts.json"


@dataclass(frozen=True)
class Program:
    code: str
    agency: str
    label_en: str
    label_fr: str
    pattern: re.Pattern[str]
    bn: bool
    obligations: tuple[str, ...]


@dataclass(frozen=True)
class ProgramAccount:
    number: str
    root: str  # the BN (CRA) or the 10-digit identification number (Revenu Québec)
    program: str
    reference: str
    agency: str

    @property
    def display(self) -> str:
        return f"{self.root} {self.program} {self.reference}"


@cache
def programs() -> dict[str, Program]:
    data = json.loads(DATA.read_text(encoding="utf-8"))
    return {
        code: Program(
            code,
            row["agency"],
            row["label_en"],
            row["label_fr"],
            re.compile(row["pattern"]),
            bool(row["bn"]),
            tuple(row["obligations"]),
        )
        for code, row in data["programs"].items()
    }


def programs_for(obligation: str) -> list[str]:
    return [code for code, program in programs().items() if obligation in program.obligations]


def compact(value: str) -> str:
    return re.sub(r"[\s\-./]+", "", value or "").upper()


def _error(message: str, code: str, **params: Any) -> ValidationError:
    return ValidationError(message, code=code, params=params or None)


def parse(
    value: str,
    *,
    programs_allowed: list[str] | None = None,
    obligation: str | None = None,
) -> ProgramAccount:
    """The validated program account (module docstring)."""
    number = compact(value)
    if not number:
        raise _error(_("Enter the program account number."), "taxproviders.account.required")
    known = programs()
    found: tuple[Program, re.Match[str]] | None = None
    for program in known.values():
        match = program.pattern.match(number)
        if match is not None:
            found = (program, match)
            break
    if found is None:
        raise _error(
            _(
                "%(value)s isn't a program account: it looks like 123456782 RT 0001 (CRA) or "
                "1234567890 TQ 0001 (Revenu Québec)."
            )
            % {"value": value.strip()},
            "taxproviders.account.format",
        )
    program, match = found
    root, letters, reference = match.groups()
    if program.bn and (root == "000000000" or not luhn_valid(root)):
        raise _error(
            _(
                "%(bn)s isn't a valid Business Number: check the 9 digits (the last one is a "
                "check digit)."
            )
            % {"bn": root},
            "taxproviders.account.bn_check_digit",
        )
    if reference == "0000":
        raise _error(
            _("The reference number after %(program)s starts at 0001.") % {"program": letters},
            "taxproviders.account.reference",
        )
    allowed = programs_allowed
    if allowed is None and obligation is not None:
        allowed = programs_for(obligation)
    if allowed is not None and letters not in allowed:
        raise _error(
            _("This is a %(program)s account: this payment needs a %(expected)s account.")
            % {"program": letters, "expected": " / ".join(allowed) or "—"},
            "taxproviders.account.program",
        )
    return ProgramAccount(number, root, letters, reference, program.agency)


def is_valid(value: str, **kwargs: Any) -> bool:
    try:
        parse(value, **kwargs)
    except ValidationError:
        return False
    return True


def remittance_reference(account: ProgramAccount | str, period_end: dt.date | None) -> str:
    number = account.number if isinstance(account, ProgramAccount) else compact(account)
    return f"{number} {period_end:%Y%m%d}" if period_end else number
