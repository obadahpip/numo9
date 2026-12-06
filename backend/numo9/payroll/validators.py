"""Semantic checks of a parsed edition (N-12-T05).

``validate_document(document)`` returns the problems that make the figures inconsistent, as
``RowError``s (sheet, row, field, message, code ``payroll.validate.…``) like the parser's, so the
upload shows one report. An empty list means the edition can be validated.

Checks:

- **brackets** (federal, and each province / territory): at least one; ascending by ``lower``;
  the first starts at 0; contiguous (each ``upper`` = the next ``lower``); only the last is open
  (empty ``upper``); the first constant is 0 and each next one is the previous constant plus
  (rate − previous rate) × lower, within 1.00 (the CRA rounds K / KP to whole dollars);
- **jurisdictions**: all 13 provinces and territories have brackets and a basic personal amount;
- **codes**: known for their plan / sheet, not repeated, every required code present;
- **rates** (statutory, federal and provincial named rates): fractions from 0 to 1;
- **CPP / QPP**: YMPE < YAMPE; maximum = rate × (YMPE − basic exemption); CPP2 / QPP2 maximum =
  rate × (YAMPE − YMPE); **EI** maximum = rate × MIE (Quebec EI on the same MIE); **QPIP** maxima =
  rate × maximum insurable — each within 0.01;
- **federal basic personal amount**: minimum ≤ maximum;
- **claim codes**: per jurisdiction, codes unique and ascending, ranges contiguous (the next
  ``claim_from`` equals the previous ``claim_to`` or is 0.01 above it), only the last open;
- **metadata**: the effective date is in the tax year.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from typing import Any

from django.utils.translation import gettext as _

from .edition_template import (
    MISC_CODES,
    PROVINCIAL_CONSTANT_CODES,
    REQUIRED_MISC,
    REQUIRED_PROVINCIAL,
    STATUTORY_CODES,
)
from .jurisdictions import PROVINCES
from .parser import EditionDocument, RowError

#: Maxima must equal the formula within a cent.
MAX_TOLERANCE = Decimal("0.01")
#: Bracket constants (K, KP) are published rounded to whole dollars.
CONSTANT_TOLERANCE = Decimal("1.00")
CENT = Decimal("0.01")
#: Named figures that are rates (fractions 0–1), by sheet.
RATE_MISC = frozenset(
    {
        "quebec_abatement",
        "lcf_rate",
        # Automobile benefit shares (N-03-T09).
        "auto_standby_rate",
        "auto_standby_rate_sales",
        "auto_business_use_threshold",
        "auto_operating_election",
    }
)
RATE_PROVINCIAL = frozenset(
    {"surtax_rate_1", "surtax_rate_2", "tax_reduction_rate", "low_income_rate"}
    | {f"health_premium_rate_{tier}" for tier in range(1, 6)}  # N-04-T13
    | {"supplemental_credit_rate", "lcp_rate"}  # N-04-T15
    | {"worker_deduction_rate"}  # N-04-T16
)


def validate_document(document: EditionDocument) -> list[RowError]:
    errors: list[RowError] = []
    _check_metadata(document, errors)
    _check_brackets(document, "federal", list(enumerate(document.federal)), "", errors)
    by_province: dict[str, list[tuple[int, Any]]] = defaultdict(list)
    for index, row in enumerate(document.provinces):
        by_province[row.jurisdiction].append((index, row))
    for province in PROVINCES:
        if province not in by_province:
            errors.append(
                RowError(
                    "provinces",
                    None,
                    "jurisdiction",
                    _(
                        "%(jurisdiction)s has no tax brackets: every province and territory needs "
                        "its brackets."
                    )
                    % {"jurisdiction": province},
                    "payroll.validate.jurisdiction_missing",
                )
            )
            continue
        _check_brackets(document, "provinces", by_province[province], province, errors)
    _check_provincial_constants(document, errors)
    _check_misc(document, errors)
    _check_statutory(document, errors)
    _check_claim_codes(document, errors)
    return errors


# ---- helpers -----------------------------------------------------------------------------------


def _error(
    document: EditionDocument, sheet: str, index: int | None, field: str, message: str, code: str
) -> RowError:
    row = None if index is None else document.row_number(sheet, index)
    return RowError(sheet, row, field, message, code)


def _money(value: Decimal) -> str:
    return f"{value.quantize(CENT):,.2f}"


def _check_metadata(document: EditionDocument, errors: list[RowError]) -> None:
    meta = document.metadata
    if meta.effective_from.year != meta.tax_year:
        errors.append(
            RowError(
                "metadata",
                None,
                "effective_from",
                _("The effective date %(date)s isn't in tax year %(year)s.")
                % {"date": meta.effective_from.isoformat(), "year": meta.tax_year},
                "payroll.validate.effective_year",
            )
        )


def _check_brackets(
    document: EditionDocument,
    sheet: str,
    rows: Sequence[tuple[int, Any]],
    jurisdiction: str,
    errors: list[RowError],
) -> None:
    where = jurisdiction or _("Federal")
    if not rows:
        errors.append(
            _error(
                document,
                sheet,
                None,
                "lower",
                _("%(where)s has no tax brackets.") % {"where": where},
                "payroll.validate.no_brackets",
            )
        )
        return
    first_index, first = rows[0]
    if first.lower != 0:
        errors.append(
            _error(
                document,
                sheet,
                first_index,
                "lower",
                _("%(where)s: the first bracket must start at 0, not %(lower)s.")
                % {"where": where, "lower": _money(first.lower)},
                "payroll.validate.first_bracket",
            )
        )
    if first.constant != 0:
        errors.append(
            _error(
                document,
                sheet,
                first_index,
                "constant",
                _("%(where)s: the first bracket's constant must be 0.") % {"where": where},
                "payroll.validate.constant",
            )
        )
    for position, (index, row) in enumerate(rows):
        last = position == len(rows) - 1
        if last and row.upper is not None:
            errors.append(
                _error(
                    document,
                    sheet,
                    index,
                    "upper",
                    _("%(where)s: leave the last bracket's upper limit empty (it has no top).")
                    % {"where": where},
                    "payroll.validate.last_bracket",
                )
            )
        if not last and row.upper is None:
            errors.append(
                _error(
                    document,
                    sheet,
                    index,
                    "upper",
                    _("%(where)s: only the last bracket can be open-ended.") % {"where": where},
                    "payroll.validate.open_bracket",
                )
            )
        if position == 0:
            continue
        prev_index, prev = rows[position - 1]
        if row.lower <= prev.lower:
            errors.append(
                _error(
                    document,
                    sheet,
                    index,
                    "lower",
                    _("%(where)s: brackets must go up — %(lower)s comes after %(previous)s.")
                    % {"where": where, "lower": _money(row.lower), "previous": _money(prev.lower)},
                    "payroll.validate.brackets_order",
                )
            )
            continue
        if prev.upper is not None and prev.upper != row.lower:
            errors.append(
                _error(
                    document,
                    sheet,
                    index,
                    "lower",
                    _(
                        "%(where)s: brackets must be contiguous — this one starts at %(lower)s "
                        "but the previous one ends at %(upper)s."
                    )
                    % {"where": where, "lower": _money(row.lower), "upper": _money(prev.upper)},
                    "payroll.validate.brackets_gap",
                )
            )
        expected = prev.constant + (row.rate - prev.rate) * row.lower
        if abs(expected - row.constant) > CONSTANT_TOLERANCE:
            errors.append(
                _error(
                    document,
                    sheet,
                    index,
                    "constant",
                    _(
                        "%(where)s: the constant should be about %(expected)s (previous constant "
                        "+ rate difference × lower limit), not %(found)s."
                    )
                    % {
                        "where": where,
                        "expected": _money(expected),
                        "found": _money(row.constant),
                    },
                    "payroll.validate.constant",
                )
            )


def _check_provincial_constants(document: EditionDocument, errors: list[RowError]) -> None:
    seen: dict[tuple[str, str], int] = {}
    for index, row in enumerate(document.provincial_constants):
        key = (row.jurisdiction, row.code)
        if row.code not in PROVINCIAL_CONSTANT_CODES:
            errors.append(_unknown_code(document, "provincial_constants", index, row.code))
            continue
        if key in seen:
            errors.append(_duplicate(document, "provincial_constants", index, row.code))
            continue
        seen[key] = index
        if row.code in RATE_PROVINCIAL and row.value > 1:
            errors.append(_not_a_rate(document, "provincial_constants", index, row.value))
    for province in PROVINCES:
        for code in sorted(REQUIRED_PROVINCIAL):
            if (province, code) not in seen:
                errors.append(
                    RowError(
                        "provincial_constants",
                        None,
                        "code",
                        _("%(jurisdiction)s has no %(code)s.")
                        % {"jurisdiction": province, "code": code},
                        "payroll.validate.code_missing",
                    )
                )


def _check_misc(document: EditionDocument, errors: list[RowError]) -> None:
    values: dict[str, Decimal] = {}
    for index, row in enumerate(document.misc):
        if row.code not in MISC_CODES:
            errors.append(_unknown_code(document, "misc", index, row.code))
            continue
        if row.code in values:
            errors.append(_duplicate(document, "misc", index, row.code))
            continue
        values[row.code] = row.value
        if row.code in RATE_MISC and row.value > 1:
            errors.append(_not_a_rate(document, "misc", index, row.value))
    for code in sorted(REQUIRED_MISC - set(values)):
        errors.append(
            RowError(
                "misc",
                None,
                "code",
                _("The federal figure %(code)s is missing.") % {"code": code},
                "payroll.validate.code_missing",
            )
        )
    low, high = values.get("bpaf_min"), values.get("bpaf_max")
    if low is not None and high is not None and low > high:
        errors.append(
            RowError(
                "misc",
                None,
                "bpaf_min",
                _("The minimum basic personal amount (%(low)s) is above the maximum (%(high)s).")
                % {"low": _money(low), "high": _money(high)},
                "payroll.validate.bpaf",
            )
        )


def _check_statutory(document: EditionDocument, errors: list[RowError]) -> None:
    values: dict[tuple[str, str], Decimal] = {}
    rows: dict[tuple[str, str], int] = {}
    for index, row in enumerate(document.statutory):
        key = (row.plan, row.code)
        if row.code not in STATUTORY_CODES.get(row.plan, {}):
            errors.append(_unknown_code(document, "statutory", index, f"{row.plan} {row.code}"))
            continue
        if key in values:
            errors.append(_duplicate(document, "statutory", index, f"{row.plan} {row.code}"))
            continue
        values[key], rows[key] = row.value, index
        if row.code.endswith("rate") and row.value > 1:
            errors.append(_not_a_rate(document, "statutory", index, row.value))
    for plan, codes in STATUTORY_CODES.items():
        for code, (required, _description) in codes.items():
            if required and (plan, code) not in values:
                errors.append(
                    RowError(
                        "statutory",
                        None,
                        "code",
                        _("%(plan)s %(code)s is missing.") % {"plan": plan, "code": code},
                        "payroll.validate.code_missing",
                    )
                )

    def get(plan: str, code: str) -> Decimal | None:
        return values.get((plan, code))

    def check_max(plan: str, code: str, expected: Decimal | None, formula: str) -> None:
        found = get(plan, code)
        if expected is None or found is None:
            return
        if abs(expected - found) > MAX_TOLERANCE:
            errors.append(
                _error(
                    document,
                    "statutory",
                    rows[(plan, code)],
                    "value",
                    _("%(plan)s %(code)s should be %(expected)s (%(formula)s), not %(found)s.")
                    % {
                        "plan": plan,
                        "code": code,
                        "expected": _money(expected),
                        "formula": formula,
                        "found": _money(found),
                    },
                    "payroll.validate.maximum",
                )
            )

    def product(*factors: Decimal | None) -> Decimal | None:
        if any(f is None for f in factors):
            return None
        result = Decimal(1)
        for f in factors:
            result *= f  # type: ignore[operator]
        return result

    for pension, second in (("CPP", "CPP2"), ("QPP", "QPP2")):
        ympe, yampe = get(pension, "ympe"), get(second, "yampe")
        exemption = get(pension, "basic_exemption")
        if ympe is not None and yampe is not None and ympe >= yampe:
            errors.append(
                _error(
                    document,
                    "statutory",
                    rows[(second, "yampe")],
                    "value",
                    _("%(plan)s: the YAMPE (%(yampe)s) must be above the YMPE (%(ympe)s).")
                    % {"plan": second, "yampe": _money(yampe), "ympe": _money(ympe)},
                    "payroll.validate.ympe",
                )
            )
        base = None if ympe is None or exemption is None else ympe - exemption
        check_max(
            pension,
            "max_contribution",
            product(get(pension, "rate"), base),
            "rate × (YMPE − basic exemption)",
        )
        band = None if ympe is None or yampe is None else yampe - ympe
        check_max(
            second, "max_contribution", product(get(second, "rate"), band), "rate × (YAMPE − YMPE)"
        )
    mie = get("EI", "mie")
    check_max("EI", "max_premium", product(get("EI", "rate"), mie), "rate × MIE")
    check_max("EI_QC", "max_premium", product(get("EI_QC", "rate"), mie), "Quebec rate × MIE")
    insurable = get("QPIP", "max_insurable")
    check_max(
        "QPIP",
        "max_employee",
        product(get("QPIP", "employee_rate"), insurable),
        "employee rate × maximum insurable",
    )
    check_max(
        "QPIP",
        "max_employer",
        product(get("QPIP", "employer_rate"), insurable),
        "employer rate × maximum insurable",
    )


def _check_claim_codes(document: EditionDocument, errors: list[RowError]) -> None:
    by_jurisdiction: dict[str, list[tuple[int, Any]]] = defaultdict(list)
    for index, row in enumerate(document.claim_codes):
        by_jurisdiction[row.jurisdiction].append((index, row))
    for jurisdiction, rows in by_jurisdiction.items():
        codes_seen: set[int] = set()
        for position, (index, row) in enumerate(rows):
            if row.code in codes_seen:
                errors.append(_duplicate(document, "claim_codes", index, str(row.code)))
                continue
            codes_seen.add(row.code)
            if row.code > 10:
                errors.append(
                    _error(
                        document,
                        "claim_codes",
                        index,
                        "code",
                        _("Claim codes go from 0 to 10."),
                        "payroll.validate.claim_code_range",
                    )
                )
            if row.claim_to is not None and row.claim_to < row.claim_from:
                errors.append(
                    _error(
                        document,
                        "claim_codes",
                        index,
                        "claim_to",
                        _("%(jurisdiction)s claim code %(code)s ends before it starts.")
                        % {"jurisdiction": jurisdiction, "code": row.code},
                        "payroll.validate.claim_range",
                    )
                )
            last = position == len(rows) - 1
            if not last and row.claim_to is None:
                errors.append(
                    _error(
                        document,
                        "claim_codes",
                        index,
                        "claim_to",
                        _("%(jurisdiction)s: only the last claim code can be open-ended.")
                        % {"jurisdiction": jurisdiction},
                        "payroll.validate.claim_open",
                    )
                )
            if position == 0:
                continue
            _prev_index, prev = rows[position - 1]
            if row.code <= prev.code:
                errors.append(
                    _error(
                        document,
                        "claim_codes",
                        index,
                        "code",
                        _("%(jurisdiction)s: list the claim codes in order.")
                        % {"jurisdiction": jurisdiction},
                        "payroll.validate.claim_order",
                    )
                )
            elif prev.claim_to is not None and row.claim_from not in (
                prev.claim_to,
                prev.claim_to + CENT,
            ):
                errors.append(
                    _error(
                        document,
                        "claim_codes",
                        index,
                        "claim_from",
                        _(
                            "%(jurisdiction)s claim code %(code)s should start where code "
                            "%(previous)s ends (%(end)s)."
                        )
                        % {
                            "jurisdiction": jurisdiction,
                            "code": row.code,
                            "previous": prev.code,
                            "end": _money(prev.claim_to),
                        },
                        "payroll.validate.claim_gap",
                    )
                )


def _unknown_code(document: EditionDocument, sheet: str, index: int, code: str) -> RowError:
    return _error(
        document,
        sheet,
        index,
        "code",
        _("%(code)s isn't a code of the template (check the spelling).") % {"code": code},
        "payroll.validate.unknown_code",
    )


def _duplicate(document: EditionDocument, sheet: str, index: int, code: str) -> RowError:
    return _error(
        document,
        sheet,
        index,
        "code",
        _("%(code)s is listed twice.") % {"code": code},
        "payroll.validate.duplicate",
    )


def _not_a_rate(document: EditionDocument, sheet: str, index: int, value: Decimal) -> RowError:
    return _error(
        document,
        sheet,
        index,
        "value",
        _("A rate is a fraction from 0 to 1 (%(value)s isn't).") % {"value": value},
        "payroll.validate.rate",
    )
