"""N-11-T05 — determination service: a user confirms the outcome with an effective date and a
reason, audited; updates the worker type and treatment.

Acceptance: the determination is stored and audited. Also: the suggestion at the time and the
previous type are kept; treatment by pay date (statutory / T4 before, no withholding / T4A box 048
from the effective date — the seam payroll reads); the worker type follows today's
determination (a future one applies from its day); refusals (no person, unknown outcome, no
reason, before the first day of employment, not after the latest determination, incomplete
questionnaire, already determined); a choice that differs from the suggestion is flagged;
reassessment history; reason scrubbed of SIN shapes.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.exceptions import ValidationError

from numo9.accounts.models import User
from numo9.audit.models import AuditEvent
from numo9.people import classification, lifecycle
from numo9.people.classification_models import AssessmentStatus, Treatment
from numo9.tenancy.context import org_context
from numo9.tenancy.models import Organisation
from tests.people_helpers import worker

pytestmark = pytest.mark.django_db
D = dt.date
TODAY = D(2026, 11, 23)
FIXTURE = Path(__file__).parent / "fixtures" / "classification" / "cra_v1_scenarios.json"
SCENARIOS = {
    s["name"].split(" ")[0]: s["answers"] for s in json.loads(FIXTURE.read_text())["scenarios"]
}
CONTRACTOR_WAY = SCENARIOS["Ravi"]
EMPLOYEE_WAY = SCENARIOS["warehouse"]


@pytest.fixture
def org() -> Organisation:
    return Organisation.objects.create(name="Maple & Pine Supply Co.")


@pytest.fixture
def dana() -> User:
    return User.objects.create_user(
        email="dana@mapleandpine.ca", password="x" * 12, name="Dana Owen"
    )


@pytest.fixture
def ravi(org: Organisation) -> Any:
    row = worker(org, legal_first_name="Ravi", legal_last_name="Singh", email="ravi@example.ca")
    with org_context(org):
        lifecycle.activate(row)
    return row


def answered(row: Any, answers: dict[str, str]) -> Any:
    draft = classification.start_assessment(row)
    for code, value in answers.items():
        classification.answer(draft, code, value)
    return draft


def codes(error: ValidationError) -> dict[str, list[str]]:
    return {f: [str(e.code) for e in errs] for f, errs in error.error_dict.items()}


def test_determination_is_stored_audited_and_drives_treatment(
    org: Organisation, ravi: Any, dana: User
) -> None:
    with org_context(org):
        draft = answered(ravi, CONTRACTOR_WAY)
        done = classification.determine(
            draft,
            "contractor",
            D(2026, 7, 1),
            "Signed services agreement; own van.",
            dana,
            ip="203.0.113.7",
            today=TODAY,
        )
        done.refresh_from_db()
        assert done.status == AssessmentStatus.DETERMINED
        assert (done.determination, done.treatment, done.previous_type) == (
            "contractor",
            Treatment.NO_WITHHOLDING,
            "employee",
        )
        assert done.effective_from == D(2026, 7, 1) and done.determined_by == dana
        assert done.determined_at is not None and done.suggestion == "contractor_leaning"
        assert done.reason == "Signed services agreement; own van."
        ravi.refresh_from_db()
        assert ravi.type == "contractor"  # in force today
        event = AuditEvent.objects.get(action="people.classification.determined")
        assert event.object_type == "people.Worker" and event.object_id == str(ravi.public_id)
        assert event.actor_user == dana and str(event.ip) == "203.0.113.7"
        assert event.meta["determination"] == "contractor"
        assert event.meta["treatment"] == "no_withholding"
        assert event.meta["effective_from"] == "2026-07-01"
        assert event.meta["previous_type"] == "employee"
        assert event.meta["suggestion"] == "contractor_leaning"
        assert event.meta["differs_from_suggestion"] is False
        assert event.meta["factor_set"] == "cra v1"
        assert AuditEvent.objects.filter(
            action="people.classificationassessment.updated", object_id=str(done.public_id)
        ).exists()
        assert AuditEvent.objects.filter(action="people.worker.updated").exists()  # type change

        before = classification.payroll_treatment(ravi, D(2026, 6, 30))
        assert (before.code, before.slip, before.regular_run_allowed) == ("statutory", "T4", True)
        assert before.withhold_cpp_qpp and before.withhold_ei and before.withhold_income_tax
        after = classification.payroll_treatment(ravi, D(2026, 7, 1))
        assert (after.code, after.slip, after.t4a_box) == ("no_withholding", "T4A", "048")
        assert not (after.withhold_cpp_qpp or after.withhold_ei or after.withhold_income_tax)
        assert after.regular_run_allowed is False
        assert classification.type_on(ravi, D(2026, 1, 5)) == "employee"


def test_future_dated_determination_applies_from_its_day(
    org: Organisation, ravi: Any, dana: User
) -> None:
    with org_context(org):
        classification.determine(
            answered(ravi, CONTRACTOR_WAY),
            "contractor",
            D(2027, 1, 1),
            "From the new contract.",
            dana,
            today=TODAY,
        )
        ravi.refresh_from_db()
        assert ravi.type == "employee"
        assert classification.type_on(ravi, D(2027, 1, 1)) == "contractor"
        classification.sync_worker_type(ravi, today=D(2027, 1, 2))
        ravi.refresh_from_db()
        assert ravi.type == "contractor"


def test_refusals(org: Organisation, ravi: Any, dana: User) -> None:
    with org_context(org):
        draft = answered(ravi, CONTRACTOR_WAY)
        for nobody in (None, AnonymousUser()):
            with pytest.raises(ValidationError) as error:
                classification.determine(draft, "contractor", D(2026, 7, 1), "x", nobody)
            assert codes(error.value) == {"determined_by": ["people.classification.user_required"]}
        with pytest.raises(ValidationError) as many:
            classification.determine(draft, "freelancer", D(2025, 12, 1), "   ", dana)
        assert codes(many.value) == {
            "determination": ["people.classification.outcome"],
            "reason": ["people.classification.reason_required"],
            "effective_from": ["people.classification.before_hire"],
        }
        classification.determine(draft, "contractor", D(2026, 7, 1), "Agreement", dana, today=TODAY)
        with pytest.raises(ValidationError) as again:
            classification.determine(draft, "contractor", D(2026, 8, 1), "Again", dana)
        assert codes(again.value) == {"assessment": ["people.classification.assessment_locked"]}
        second = answered(ravi, EMPLOYEE_WAY)
        for day in (D(2026, 7, 1), D(2026, 6, 1)):
            with pytest.raises(ValidationError) as backdated:
                classification.determine(second, "employee", day, "Back on staff", dana)
            assert codes(backdated.value) == {"effective_from": ["people.classification.backdated"]}
        assert second.status == AssessmentStatus.DRAFT


def test_incomplete_questionnaire_is_refused(org: Organisation, ravi: Any, dana: User) -> None:
    with org_context(org):
        partial = {k: v for k, v in CONTRACTOR_WAY.items() if not k.startswith("integration")}
        draft = answered(ravi, partial)
        with pytest.raises(ValidationError) as error:
            classification.determine(draft, "contractor", D(2026, 7, 1), "Agreement", dana)
        assert codes(error.value) == {"answers": ["people.classification.incomplete"]}
        assert "Integration" in str(error.value)


def test_choice_differing_from_suggestion_and_reassessment_history(
    org: Organisation, ravi: Any, dana: User
) -> None:
    with org_context(org):
        first = classification.determine(
            answered(ravi, CONTRACTOR_WAY),
            "employee",
            D(2026, 3, 1),
            "Owner confirms Ravi works only our routes under our dispatch.",
            dana,
            today=TODAY,
        )
        event = AuditEvent.objects.get(action="people.classification.determined")
        assert event.meta["differs_from_suggestion"] is True
        assert first.suggestion == "contractor_leaning" and first.determination == "employee"
        second = classification.determine(
            answered(ravi, CONTRACTOR_WAY),
            "contractor",
            D(2026, 7, 1),
            "New agreement",
            dana,
            today=TODAY,
        )
        assert second.previous_type == "employee"
        history = list(classification.determinations(ravi))
        assert [(h.effective_from, h.determination) for h in history] == [
            (D(2026, 7, 1), "contractor"),
            (D(2026, 3, 1), "employee"),
        ]
        assert [
            classification.type_on(ravi, d) for d in (D(2026, 2, 1), D(2026, 4, 1), D(2026, 7, 2))
        ] == [
            "employee",
            "employee",
            "contractor",
        ]


def test_reason_is_scrubbed_and_rehire_uses_the_first_day(
    org: Organisation, ravi: Any, dana: User
) -> None:
    with org_context(org):
        lifecycle.terminate(ravi, D(2026, 3, 31), "Contract ended")
        lifecycle.rehire(ravi, D(2026, 5, 1))
        ravi.refresh_from_db()
        assert ravi.hire_date == D(2026, 5, 1)
        done = classification.determine(
            answered(ravi, CONTRACTOR_WAY),
            "contractor",
            D(2026, 2, 1),  # before the rehire, after the first hire: allowed
            "Invoices show SIN 046 454 286",
            dana,
            today=TODAY,
        )
        assert "046" not in done.reason and "[REDACTED]" in done.reason
        event = AuditEvent.objects.get(action="people.classification.determined")
        assert "046 454 286" not in json.dumps(event.meta)
