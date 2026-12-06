"""N-11-T06 — treatment enforcement: a contractor is excluded from the statutory calculation; a
regular run refuses to take them (with a message); the T4A flag is set on the linked contact.

Acceptance (unit + integration): contractor classification removes CPP / EI / tax withholding.
Every rule reads ``numo9.people.classification.payroll_treatment(worker, pay_date)`` — never
``Worker.type`` — so a determination decided ahead (Worker.type still "employee" today) already
applies to the pay dates on and after its effective date.
"""

from __future__ import annotations

import datetime as dt
import io
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command

from numo9.accounts.models import User
from numo9.payroll import constants as constants_module
from numo9.payroll import preflight
from numo9.payroll.models import PayItemKind, PayRunItem, PayRunLine
from numo9.payroll.offcycle import create_off_cycle_run
from numo9.payroll.population import add_worker, create_regular_run, eligible_workers
from numo9.payroll.runs import PayRunRefused, calculate
from numo9.people import classification, td1
from numo9.people.classification_engine import apply_suggestion
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.contact_helpers import contact
from tests.payroll_run_helpers import employee, schedule
from tests.test_people_classification_reclassification import SCENARIOS

pytestmark = pytest.mark.django_db
D = Decimal
EFFECTIVE = dt.date(2026, 7, 1)
MAY = (dt.date(2026, 5, 31), dt.date(2026, 6, 13))  # paid Friday 19 June — an employee
JULY = (dt.date(2026, 7, 12), dt.date(2026, 7, 25))  # paid Friday 31 July — a contractor


@pytest.fixture
def ctx(db: Any) -> dict[str, Any]:
    constants_module.clear_cache()
    td1.clear_cache()
    call_command("load_payroll_edition", "--seed", "--activate", stdout=io.StringIO())
    org = Organisation.objects.create(name="Maple & Pine Supply Co.")
    sched = schedule(org)
    ravi = employee(org, sched, "Ravi", "Singh")
    maya = employee(org, sched, "Maya", "Chen")
    dana = User.objects.create_user("dana@mapleandpine.ca", name="Dana Owen")
    return {"org": org, "sched": sched, "ravi": ravi, "maya": maya, "dana": dana}


def reclassify(ctx: dict[str, Any], outcome: str = "contractor", today: Any = None) -> Any:
    with org_context(ctx["org"]):
        draft = classification.start_assessment(ctx["ravi"])
        answers = SCENARIOS["Ravi"] if outcome == "contractor" else SCENARIOS["warehouse"]
        for code, value in answers.items():
            classification.answer(draft, code, value)
        apply_suggestion(draft)
        return classification.determine(
            draft, outcome, EFFECTIVE, "New contract", ctx["dana"], today=today or EFFECTIVE
        )


def test_regular_run_leaves_out_a_contractor_on_the_pay_date(ctx: dict[str, Any]) -> None:
    reclassify(ctx, today=dt.date(2026, 6, 15))  # decided ahead
    ctx["ravi"].refresh_from_db()
    assert ctx["ravi"].type == "employee"  # Worker.type hasn't followed yet …
    may = create_regular_run(ctx["sched"], *MAY)
    july = create_regular_run(ctx["sched"], *JULY)
    with org_context(ctx["org"]):
        assert {line.worker.legal_first_name for line in may.lines.all()} == {"Maya", "Ravi"}
        # … but on 31 July he is a contractor: not populated.
        assert {line.worker.legal_first_name for line in july.lines.all()} == {"Maya"}
        assert ctx["ravi"] not in eligible_workers(july)


def test_adding_a_contractor_by_hand_is_refused_with_a_message(ctx: dict[str, Any]) -> None:
    reclassify(ctx)
    july = create_regular_run(ctx["sched"], *JULY)
    with pytest.raises(PayRunRefused) as refused:
        add_worker(july, ctx["ravi"])
    assert refused.value.code == "payroll.run.contractor"
    message = refused.value.message % refused.value.params
    assert "Ravi Singh is a contractor on 2026-07-31" in message and "T4A" in message
    with pytest.raises(PayRunRefused):  # no pay run takes him, off-cycle included
        create_off_cycle_run(
            ctx["org"], "bonus", dt.date(2026, 8, 7), workers=[ctx["ravi"]], note="Bonus"
        )
    # Before the effective date he is still an employee: a June off-cycle run takes him.
    june = create_off_cycle_run(
        ctx["org"], "bonus", dt.date(2026, 6, 26), workers=[ctx["ravi"]], note="Bonus"
    )
    with org_context(ctx["org"]):
        assert june.lines.count() == 1


def test_contractor_on_a_line_gets_no_statutory_deductions(ctx: dict[str, Any]) -> None:
    july = create_regular_run(ctx["sched"], *JULY)  # Ravi added while still an employee
    reclassify(ctx)
    july = calculate(july)
    with org_context(ctx["org"]):
        line = PayRunLine.objects.get(run=july, worker=ctx["ravi"])
        codes = set(line.items.values_list("code", flat=True))
        maya = PayRunLine.objects.get(run=july, worker=ctx["maya"])
        maya_codes = set(maya.items.values_list("code", flat=True))
    assert codes == {"salary"}  # no CPP, EI, federal or provincial tax, no employer share
    assert {"cpp", "ei", "federal_tax", "provincial_tax", "ei_employer"} <= maya_codes
    assert line.net == line.gross == D("2615.38")
    exemptions = line.trace["inputs"]["exemptions"]
    assert (
        exemptions["withhold_pension"],
        exemptions["withhold_ei"],
        exemptions["withhold_tax"],
    ) == (False, False, False)
    notes = {e["note"] for e in line.trace["trace"]["entries"] if e["note"]}
    assert {"payroll.calc.pension_exempt.not_withheld", "payroll.calc.not_withheld"} <= notes
    # … and the pre-flight blocks the run until he is removed (paid through a bill instead).
    found = [
        c for c in preflight.run_preflight(july).checks if c.code == "payroll.preflight.contractor"
    ]
    assert len(found) == 1 and found[0].severity == "fix"
    assert found[0].worker is not None and found[0].worker["name"] == "Ravi Singh"


def test_t4a_flag_set_on_the_linked_contact(ctx: dict[str, Any]) -> None:
    with org_context(ctx["org"]):
        vendor = contact(ctx["org"], "Ravi Singh Consulting", roles=["supplier"])
        ctx["ravi"].contact = vendor
        ctx["ravi"].save(update_fields=["contact", "updated_at"])
        assert vendor.t4a_flag is False
    reclassify(ctx)
    vendor.refresh_from_db()
    assert vendor.t4a_flag is True
    with org_context(ctx["org"]):
        # Already flagged: nothing more to do; an employee has no T4A flag set for them.
        assert classification.flag_t4a_contact(ctx["ravi"], EFFECTIVE) is False
        assert classification.flag_t4a_contact(ctx["maya"], EFFECTIVE) is False


def test_no_statutory_item_survives_a_recalculation(ctx: dict[str, Any]) -> None:
    july = calculate(create_regular_run(ctx["sched"], *JULY))
    with org_context(ctx["org"]):
        line = PayRunLine.objects.get(run=july, worker=ctx["ravi"])
        assert PayRunItem.objects.filter(line=line, kind=PayItemKind.STATUTORY).exists()
    reclassify(ctx)
    july = calculate(july)  # recalculated after the determination
    with org_context(ctx["org"]):
        assert not PayRunItem.objects.filter(
            line=line, kind__in=[PayItemKind.STATUTORY, PayItemKind.EMPLOYER]
        ).exists()
