"""TD1 helper lines (M-04-T12 via the M-04-T10 API): the lines of the federal TD1 and of the
provincial / territorial forms with plain-language guidance, in the person's language.

The keys are the ``TD1Claim.lines`` keys the helper stores (``{"basic_personal": "16452.00"}``);
the line amounts themselves are entered from the signed form (or, for the basic personal amount,
proposed from the payroll edition in force — data, never code). Provincial and territorial forms
(TD1ON, TD1BC … and Revenu Québec's TP-1015.3) carry similar credits with their own amounts; the
helper lists the common ones and an "other credits" line for anything else on the form. This is
guidance to copy the worker's form, not tax advice: the worker fills in and signs the form.
"""

from __future__ import annotations

from typing import Any

from django.utils.translation import gettext_lazy as _

from numo9.payroll.jurisdictions import FEDERAL

#: (key, form line, label, guidance) of the federal TD1.
FEDERAL_LINES: tuple[tuple[str, str, Any, Any], ...] = (
    (
        "basic_personal",
        "1",
        _("Basic personal amount"),
        _(
            "Everyone resident in Canada can claim it. The amount of the payroll tables in use is "
            "proposed; a worker with a high net income enters the reduced amount from the form."
        ),
    ),
    (
        "caregiver_child",
        "2",
        _("Canada caregiver amount for infirm children under 18"),
        _("For each infirm child under 18 at the end of the year."),
    ),
    (
        "age",
        "3",
        _("Age amount"),
        _("For a worker who will be 65 or older on 31 December; reduced as income rises."),
    ),
    (
        "pension",
        "4",
        _("Pension income amount"),
        _("Eligible pension or annuity income, up to the form's maximum."),
    ),
    (
        "tuition",
        "5",
        _("Tuition (full-time and part-time)"),
        _("Eligible tuition fees for courses taken this year."),
    ),
    (
        "disability",
        "6",
        _("Disability amount"),
        _("For a worker with an approved Form T2201 (Disability Tax Credit Certificate)."),
    ),
    (
        "spouse",
        "7",
        _("Spouse or common-law partner amount"),
        _("When the worker supports a spouse or common-law partner with a low net income."),
    ),
    (
        "eligible_dependant",
        "8",
        _("Eligible dependant amount"),
        _("For a worker without a spouse who supports a relative living with them."),
    ),
    (
        "caregiver_spouse_dependant",
        "9",
        _("Canada caregiver amount for an eligible dependant or spouse"),
        _("For an infirm spouse, common-law partner or eligible dependant 18 or older."),
    ),
    (
        "caregiver_dependants",
        "10",
        _("Canada caregiver amount for dependants 18 or older"),
        _("For each other infirm dependant 18 or older."),
    ),
    (
        "transfer_spouse",
        "11",
        _("Amounts transferred from a spouse or common-law partner"),
        _("Unused age, pension, tuition or disability amounts of the spouse."),
    ),
    (
        "transfer_dependant",
        "12",
        _("Amounts transferred from a dependant"),
        _("Unused disability or tuition amounts of a dependant."),
    ),
)

#: The common lines of the provincial / territorial forms.
PROVINCIAL_LINES: tuple[tuple[str, str, Any, Any], ...] = (
    (
        "basic_personal",
        "1",
        _("Basic personal amount"),
        _("The province's amount from the payroll tables in use is proposed; copy the form."),
    ),
    ("age", "", _("Age amount"), _("For a worker 65 or older at the end of the year.")),
    ("pension", "", _("Pension income amount"), _("Eligible pension income, up to the maximum.")),
    ("disability", "", _("Disability amount"), _("With an approved disability certificate.")),
    (
        "spouse",
        "",
        _("Spouse or common-law partner amount"),
        _("When the worker supports a spouse with a low net income."),
    ),
    (
        "eligible_dependant",
        "",
        _("Eligible dependant amount"),
        _("For a worker without a spouse who supports a relative living with them."),
    ),
    (
        "other",
        "",
        _("Other credits on the form"),
        _("Any other credit the form lists (caregiver, transfers, …): their total."),
    ),
)

FLAGS_HELP: dict[str, Any] = {
    "multiple_employers": _(
        "Already claimed with another employer or payer this year: the claim on this form is 0 "
        "(claim code 0)."
    ),
    "non_resident": _(
        "Non-resident of Canada with less than 90 % of world income in Canada: the claim is 0."
    ),
    "exempt": _(
        "Total income for the year will be less than the total claim: no income tax is deducted "
        "(claim code E)."
    ),
    "prescribed_zone": _("Lives in a prescribed northern zone (Form TD1-IN)."),
    "additional_tax": _("Extra income tax the worker asks to have deducted from every pay."),
}


def lines_for(jurisdiction: str) -> list[dict[str, str]]:
    rows = FEDERAL_LINES if jurisdiction == FEDERAL else PROVINCIAL_LINES
    return [
        {"key": key, "line": line, "label": str(label), "guidance": str(guidance)}
        for key, line, label, guidance in rows
    ]


def flags_help() -> dict[str, str]:
    return {key: str(text) for key, text in FLAGS_HELP.items()}
