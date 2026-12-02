"""G-04-T01 — return forms as data: the FPZ-500 (QST part) and GST34 editions and their lines
(``ReturnForm``, ``ReturnLine`` with formula references), from ``data/return_forms_ca.json``.

Acceptance: the FPZ-500 line set is stored as an effective-dated edition (the assumed current
edition, unconfirmed, documented in ``docs/specs/qst-return-line-mapping.md``); confirming or
replacing the edition is a data change (a new entry in the file), never code; the formulas
compute the return's totals (the GST34 data reproduces G-03's calculator).
"""

from __future__ import annotations

import copy
import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import translation

from numo9.tax import return_lines
from numo9.tax.models import ReturnForm, ReturnLine
from numo9.tax.return_forms import (
    FormDefinitionError,
    FormulaError,
    compute,
    definitions,
    evaluate,
    form_for,
    load_seed,
    references,
    seed_return_forms,
    validate_form,
)
from numo9.tenancy.checks import PLATFORM_MODELS

pytestmark = pytest.mark.django_db
day = dt.date
D = Decimal

FPZ_500_LINES = [
    "101",
    "203",
    "204",
    "205",
    "206",
    "207",
    "208",
    "209",
    "210",
    "211",
    "212",
    "213",
    "214",
    "215",
]


def fpz_500() -> dict[str, Any]:
    found = next(f for f in load_seed()["forms"] if f["code"] == "FPZ-500")
    return copy.deepcopy(found)


def data_with(*forms: dict[str, Any]) -> dict[str, Any]:
    return {"version": "test", "forms": list(forms)}


# ---- the table and the seed -----------------------------------------------------------------


def test_migration_applied_the_tables_and_constraints() -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT conname FROM pg_constraint WHERE conrelid IN "
            "('tax_returnform'::regclass, 'tax_returnline'::regclass)"
        )
        names = {row[0] for row in cursor.fetchall()}
    assert {
        "tax_returnform_unique_start",
        "tax_returnform_dates_ordered",
        "tax_returnform_no_overlap",
        "tax_returnline_unique_line",
        "tax_returnline_amount_has_source",
        "tax_returnline_total_has_formula",
    } <= names
    assert {"tax.ReturnForm", "tax.ReturnLine"} <= set(PLATFORM_MODELS)


def test_the_fpz_500_line_set_is_seeded_as_an_unconfirmed_edition() -> None:
    form = ReturnForm.objects.get(code="FPZ-500")
    assert (form.registration_type, form.authority, form.edition) == ("qst", "RQ", "FPZ-500-V")
    assert (form.effective_from, form.effective_to, form.confirmed) == (
        day(2013, 1, 1),
        None,
        False,
    )
    lines = list(form.lines.order_by("position"))
    assert [r.line for r in lines] == FPZ_500_LINES
    kinds = {r.line: r.kind for r in lines}
    assert [k for k, v in kinds.items() if v == "amount"] == ["101", "203", "204", "206", "207"]
    assert [k for k, v in kinds.items() if v == "entry"] == ["210", "211"]
    by_line = {r.line: r for r in lines}
    assert by_line["203"].source == "qst.collected" and by_line["206"].source == "qst.itr"
    assert by_line["209"].formula == "{205} - {208}"
    assert references(by_line["213"].formula) == {"209", "212"}
    assert by_line["204"].accepts_entry and by_line["207"].accepts_entry
    assert [r.line for r in lines if r.drill] == ["101", "203", "204", "206", "207"]


def test_seed_is_idempotent_and_the_command_reports_it() -> None:
    lines_before = list(ReturnLine.objects.values_list("pk", flat=True))
    assert seed_return_forms() == 0
    assert list(ReturnLine.objects.values_list("pk", flat=True)) == lines_before  # untouched
    from io import StringIO

    out = StringIO()
    call_command("seed_return_forms", stdout=out)
    assert "0 added, 2 already present" in out.getvalue()


def test_form_for_picks_the_edition_in_force_on_the_period_end() -> None:
    assert form_for("qst", day(2026, 6, 30)).code == "FPZ-500"
    assert form_for("rt", day(2026, 6, 30)).code == "GST34"
    assert form_for("qst", day(2012, 12, 31)) is None
    assert form_for("pst_bc", day(2026, 6, 30)) is None


def test_a_new_edition_is_a_data_change() -> None:
    old = fpz_500()
    old["effective_to"] = "2026-12-31"
    new = fpz_500()
    new.update(edition="FPZ-500-V (2027-01)", effective_from="2027-01-01", confirmed=True)
    new["lines"][1]["label_en"] = "QST collected or collectible (new wording)"
    assert seed_return_forms(data=data_with(old, new)) == 1
    assert form_for("qst", day(2026, 12, 31)).edition == "FPZ-500-V"
    current = form_for("qst", day(2027, 1, 31))
    assert (current.edition, current.confirmed) == ("FPZ-500-V (2027-01)", True)
    assert current.lines.get(line="203").label_en.endswith("(new wording)")
    assert ReturnForm.objects.filter(code="FPZ-500").count() == 2


def test_an_unconfirmed_edition_follows_the_file_and_a_confirmed_one_is_frozen() -> None:
    corrected = fpz_500()
    corrected["lines"][1]["label_en"] = "QST collected (corrected)"
    seed_return_forms(data=data_with(corrected))
    form = ReturnForm.objects.get(code="FPZ-500")
    assert form.lines.get(line="203").label_en == "QST collected (corrected)"

    corrected["confirmed"] = True
    seed_return_forms(data=data_with(corrected))
    form.refresh_from_db()
    assert form.confirmed

    later = copy.deepcopy(corrected)
    later["confirmed"] = False
    later["lines"][1]["label_en"] = "Changed after sign-off"
    later["effective_to"] = "2027-12-31"
    seed_return_forms(data=data_with(later))
    form.refresh_from_db()
    assert form.confirmed  # stays confirmed
    assert form.effective_to == day(2027, 12, 31)  # but may be ended
    assert form.lines.get(line="203").label_en == "QST collected (corrected)"


def test_overlapping_editions_of_a_form_are_refused_by_the_database() -> None:
    clash = fpz_500()
    clash["effective_from"] = "2020-01-01"
    with transaction.atomic(), pytest.raises(IntegrityError):
        seed_return_forms(data=data_with(clash))


# ---- validation ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda f: f["lines"][3].update(formula="{203} + {299}"), "unknown line(s) 299"),
        (lambda f: f["lines"][1].update(source=""), "names its calculator"),
        (lambda f: f["lines"][3].update(formula="{203} +"), "Expected a value"),
        (lambda f: f["lines"][3].update(formula="{205} + 1"), "reads itself"),
        (lambda f: f["lines"][3].update(formula="{209}"), "Formulas form a cycle"),
        (lambda f: f["lines"].append(dict(f["lines"][0])), "line 101 twice"),
        (lambda f: f["lines"][0].update(kind="guess"), "unknown kind"),
        (lambda f: f["lines"][0].update(label_fr=""), "French labels are required"),
        (lambda f: f.update(effective_to="2000-01-01"), "effective_to before effective_from"),
    ],
)
def test_validation_refuses_a_broken_edition(change: Any, problem: str) -> None:
    form = fpz_500()
    change(form)
    with pytest.raises(FormDefinitionError) as error:
        validate_form(form)
    assert problem in str(error.value)
    count = ReturnForm.objects.count()
    with pytest.raises(FormDefinitionError):
        seed_return_forms(data=data_with(form))
    assert ReturnForm.objects.count() == count


def test_every_seeded_edition_is_valid() -> None:
    for form in load_seed()["forms"]:
        validate_form(form)


# ---- formulas -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("{a} + {b} * 2", D("7.00")),
        ("({a} + {b}) * 2", D("8.00")),
        ("-{a} + {b}", D("2.00")),
        ("max(0, -{a})", D("0.00")),
        ("max(0, {a} - {b})", D("0.00")),
        ("min({a}, {b}, 1.5)", D("1.00")),
        ("{a} - -{b}", D("4.00")),
        ("{missing} + 1", D("1.00")),
    ],
)
def test_formulas_compute(formula: str, expected: Decimal) -> None:
    assert compute(formula, {"a": D("1"), "b": D("3")}) == expected


@pytest.mark.parametrize("bad", ["", "{a} +", "{a} {b}", "abs({a})", "{a} / 2", "({a}", "1 +* 2"])
def test_bad_formulas_are_refused(bad: str) -> None:
    with pytest.raises(FormulaError):
        compute(bad, {})


def test_fpz_500_evaluates_the_qst_return() -> None:
    form = form_for("qst", day(2026, 6, 30))
    values = {
        "101": "10000.00",
        "203": "997.50",
        "204": "19.95",
        "206": "399.00",
        "207": "9.98",
        "210": "100.00",
        "211": "0",
    }
    lines = evaluate(form, values)
    assert list(lines) == FPZ_500_LINES
    assert lines["205"] == D("1017.45")
    assert lines["208"] == D("408.98")
    assert lines["209"] == D("608.47")
    assert lines["212"] == D("100.00")
    assert lines["213"] == D("508.47")
    assert (lines["214"], lines["215"]) == (D("0.00"), D("508.47"))
    refund = evaluate(form, {"206": "50.00"})
    assert (refund["209"], refund["214"], refund["215"]) == (D("-50.00"), D("50.00"), D("0.00"))


@pytest.mark.parametrize(
    "values",
    [
        {"101": "1200", "103": "130", "104": "0", "106": "63.50", "107": "0"},
        {"103": "0", "106": "63.50"},
        {"103": "500", "104": "13", "106": "20", "107": "7", "110": "100", "111": "5"},
        {"103": "10", "113B": "250", "110": "300"},
    ],
)
def test_the_gst34_data_reproduces_the_g03_calculator(values: dict[str, str]) -> None:
    form = form_for("rt", day(2026, 6, 30))
    given = {line: D(values.get(line, "0")).quantize(D("0.01")) for line in return_lines.LINES}
    assert evaluate(form, values) == return_lines.totals(given)


def test_labels_follow_the_active_language() -> None:
    form = form_for("qst", day(2026, 6, 30))
    with translation.override("fr-ca"):
        rows = definitions(form)
        assert form.title.startswith("Déclaration")
    assert rows[1]["label"] == "TVQ perçue ou à percevoir"
    assert rows[4] == {
        "line": "206",
        "label": "Remboursements de la taxe sur les intrants (RTI)",
        "kind": "amount",
        "source": "qst.itr",
        "formula": "",
        "accepts_entry": False,
        "drill": True,
    }
    with translation.override("en-ca"):
        assert definitions(form)[4]["label"] == "Input tax refunds (ITRs)"
