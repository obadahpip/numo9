"""The training organisation (T-03-T02): the U-07 demo seed plus the training scenarios.

``build_training_organisation(trainer_email=…)`` creates a **new** organisation (never a demo:
it is not purged and keeps its members), runs the U-07 demo seeders into it (company, chart,
contacts, opening balances, bank accounts) and adds, through the modules' own services, what
the recordings and live sessions show:

- **people** — the trainer as owner; a practice "Numo9 Training Practice" serving the
  organisation with an accountant who reviews returns and approves;
- **filed GST/HST periods** — RT registration from 1 Jan 2026, quarterly; a sale and a purchase
  in Q1 and Q2; both returns prepared, reviewed by the accountant and filed (the tax lock moves
  to 30 June);
- **invoice revision** — the golden scenario: 101 at 1,130.00 revised to 101-1 at 1,017.00,
  dated in Q3 after the filed periods;
- **fixed assets** — computers and shelving bought by journal and registered (book method and
  CCA class from their types);
- **loan** — a vehicle loan of 35,000.00 at 6.99 % for 60 months, disbursed, active, scheduled;
- **payroll** — gross wages mapped, a bi-weekly schedule, two salaried employees and a
  calculated, submitted and approved pay run.

``reset_training_organisation()`` retires the current training organisation (renamed with the
date, status *cancelled*, marker ``retired_at``) and builds a fresh one; the trainers (members
of the retired one) become owners of the new one. Business records are never deleted — a
reset is a new organisation, so the append-only ledger and the audit trail stay intact.

Everything runs in one transaction: the organisation is complete or not created at all.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.utils import timezone

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationStatus,
    Practice,
    PracticeAssignment,
    PracticeMember,
)

from .models import TrainingOrganisation

SCENARIO_VERSION = 1
NAME = "Numo9 Training — Maple & Pine Supply Co."
PRACTICE_NAME = "Numo9 Training Practice"
ACCOUNTANT_EMAIL = "accountant@training.numo9.invalid"
YEAR = 2026
QUARTERS = (
    (dt.date(YEAR, 2, 12), dt.date(YEAR, 3, 4)),
    (dt.date(YEAR, 5, 14), dt.date(YEAR, 6, 3)),
)
REVISION_DATE = dt.date(YEAR, 7, 15)


class TrainingSeedError(RuntimeError):
    """The training organisation can't be built (a missing prerequisite, named in the message)."""


@dataclass
class TrainingResult:
    organisation: Organisation
    trainer: User
    accountant: User
    built: dict[str, Any] = field(default_factory=dict)


def current_training_organisation() -> Organisation | None:
    marker = (
        TrainingOrganisation._base_manager.filter(retired_at__isnull=True, deleted_at__isnull=True)
        .select_related("organisation")
        .order_by("-created_at")
        .first()
    )
    return marker.organisation if marker else None


def _user(email: str, name: str, password: str | None = None) -> User:
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        user = User.objects.create_user(email=email, password=password, name=name)
    elif password:
        user.set_password(password)
        user.save(update_fields=["password"])
    return user


def _people(org: Organisation, trainer: User) -> User:
    OrganisationMember.objects.get_or_create(
        organisation=org, user=trainer, defaults={"role": "owner"}
    )
    practice = Practice.objects.filter(name=PRACTICE_NAME).first() or Practice.objects.create(
        name=PRACTICE_NAME
    )
    accountant = _user(ACCOUNTANT_EMAIL, "Sam Patel (training accountant)")
    member, _ = PracticeMember.objects.get_or_create(
        practice=practice, user=accountant, defaults={"role": "accountant"}
    )
    assignment, _ = PracticeAssignment.objects.get_or_create(practice=practice, organisation=org)
    assignment.assigned_staff.add(member)
    return accountant


def _account(org: Organisation, **lookup: Any) -> Any:
    from numo9.ledger.models import Account

    with org_context(org):
        found = Account.objects.filter(**lookup).order_by("code").first()
    if found is None:
        raise TrainingSeedError(f"The training chart has no account matching {lookup}.")
    return found


def _bank(org: Organisation) -> Any:
    """The seed's business chequing account (1010), funded by the opening balances."""
    return _account(org, code="1010")


def _post(org: Organisation, user: User, day: dt.date, lines: list[Any], narration: str) -> Any:
    from numo9.ledger.services import post_journal
    from numo9.ledger.validation import JournalSpec

    with org_context(org):
        return post_journal(
            JournalSpec(date=day, lines=lines, narration=narration), organisation=org, user=user
        )


def _filed_gst_periods(org: Organisation, trainer: User, accountant: User) -> list[str]:
    from numo9.orgsettings.models import TaxRegistration
    from numo9.tax import returns
    from numo9.tax.filing_service import switch_frequency

    with org_context(org):
        registration = TaxRegistration(
            organisation=org,
            type="rt",
            number=f"{_bn(org)}RT0001",
            effective_from=dt.date(YEAR, 1, 1),
        )
        registration.save()
    periods, _warnings = switch_frequency(
        registration, "quarterly", dt.date(YEAR, 1, 1), today=dt.date(YEAR, 1, 2)
    )
    from numo9.banking.models import BankAccount
    from numo9.banking.transactions import MoneyLine, MoneySpec, TaxPortion, record_bank_transaction

    revenue = _account(org, code="4000")
    expense = _account(org, code="6100")
    with org_context(org):
        chequing = BankAccount.objects.get(gl_account=_bank(org))
    filed: list[str] = []
    for n, (sale_day, purchase_day) in enumerate(QUARTERS):
        sale = Decimal("2400.00") + 600 * n
        purchase = Decimal("800.00") + 200 * n
        # Tax-coded bank transactions (not plain journals): their tax lines feed the return.
        record_bank_transaction(
            MoneySpec(
                kind="receive",
                bank_account=chequing,
                date=sale_day,
                reference=f"Training: counter sales Q{n + 1}",
                tax_mode="exclusive",
                lines=[
                    MoneyLine(
                        revenue,
                        sale,
                        description="Counter sales",
                        tax_code="sales.ON.standard",
                        taxes=[TaxPortion("gst_hst_payable", sale * Decimal("0.13"))],
                    )
                ],
            ),
            user=trainer,
        )
        record_bank_transaction(
            MoneySpec(
                kind="spend",
                bank_account=chequing,
                date=purchase_day,
                reference=f"Training: supplies Q{n + 1}",
                tax_mode="exclusive",
                lines=[
                    MoneyLine(
                        expense,
                        purchase,
                        description="Shop supplies",
                        tax_code="purchase.ON.standard",
                        taxes=[TaxPortion("itc_receivable", purchase * Decimal("0.13"))],
                    )
                ],
            ),
            user=trainer,
        )
        period = periods[n]
        prepared = returns.prepare(period, trainer)
        reviewed = returns.review(prepared, accountant)
        done = returns.file(
            reviewed,
            trainer,
            confirmation_no=f"TRAINING-Q{n + 1}-{YEAR}",
            filed_on=period.end + dt.timedelta(days=20),
        )
        filed.append(str(done.period))
    return filed


def _bn(org: Organisation) -> str:
    from numo9.orgsettings.models import TaxRegistration

    with org_context(org):
        bn = TaxRegistration.objects.filter(type="bn").values_list("number", flat=True).first()
    if not bn:
        raise TrainingSeedError("The demo seed registered no Business Number.")
    return str(bn)


def _revision(org: Organisation, trainer: User) -> str:
    from numo9.contacts.models import Contact
    from numo9.sales.golden import build_revision_golden

    with org_context(org):
        customer = Contact.objects.filter(roles__contains=["customer"]).order_by("pk").first()
    if customer is None:
        raise TrainingSeedError("The demo seed has no customer for the revision scenario.")
    scenario = build_revision_golden(org, trainer, customer, date=REVISION_DATE)
    return str(scenario.revision.number_display)


def _assets(org: Organisation, trainer: User) -> list[str]:
    from numo9.assets.cca import seed_cca_classes
    from numo9.assets.creation import apply_type_defaults
    from numo9.assets.models import AssetType, FixedAsset
    from numo9.assets.register import register_asset
    from numo9.ledger.models import JournalLine
    from numo9.ledger.validation import LineSpec

    seed_cca_classes()  # platform reference data (idempotent): the CCA classes by number
    bank = _bank(org)
    made: list[str] = []
    for key, name, cost, day in (
        ("computer", "Front-office computers", Decimal("4200.00"), dt.date(YEAR, 3, 20)),
        ("furniture", "Showroom shelving", Decimal("8400.00"), dt.date(YEAR, 4, 8)),
    ):
        with org_context(org):
            asset_type = AssetType.objects.filter(template_key=key).first()
        if asset_type is None or asset_type.cost_account_id is None:
            raise TrainingSeedError(f"The chart has no '{key}' asset type with a cost account.")
        entry = _post(
            org,
            trainer,
            day,
            [
                LineSpec(asset_type.cost_account_id, debit=cost, description=name),
                LineSpec(bank, credit=cost, description=name),
            ],
            f"Training: {name}",
        )
        with org_context(org):
            line_id = (
                JournalLine._base_manager.filter(
                    organisation=org, entry_id=entry.pk, account_id=asset_type.cost_account_id
                )
                .values_list("id", flat=True)
                .first()
            )
            asset = FixedAsset(
                organisation=org,
                asset_type=asset_type,
                name=name,
                purchase_date=day,
                in_service_date=day,
                cost=cost,
            )
            apply_type_defaults(asset)
            asset.save()
        if line_id is None:
            raise TrainingSeedError("The asset journal has no cost line.")
        register_asset(asset, trainer, journal_entry=entry, line_id=line_id)
        made.append(name)
    return made


def _loan(org: Organisation) -> str:
    from numo9.contacts.models import Contact
    from numo9.finance.disbursement import disburse
    from numo9.finance.models import Loan, LoanType
    from numo9.finance.provisioning import LoanAccountProvisioner
    from numo9.finance.schedules import ensure_schedule
    from numo9.finance.status import activate

    with org_context(org):
        lender = Contact(organisation=org, display_name="Lakeview Credit Union", roles=["supplier"])
        lender.save()
        loan = Loan(
            organisation=org,
            type=LoanType.VEHICLE,
            contact=lender,
            reference="TRAINING-VL-01",
            principal=Decimal("35000.00"),
            nominal_annual_rate=Decimal("6.99"),
            term_months=60,
            disbursement_date=dt.date(YEAR, 8, 15),
            first_payment_date=dt.date(YEAR, 9, 1),
            bank_account=_bank(org),
        )
        loan.full_clean()
        loan.save()
    LoanAccountProvisioner(loan).apply()
    loan.refresh_from_db()
    disburse(loan, not_duplicate=True)
    loan.refresh_from_db()
    activate(loan)
    loan.refresh_from_db()
    ensure_schedule(loan)
    return str(loan.reference)


def _payroll(org: Organisation, trainer: User, accountant: User) -> str:
    from numo9.payroll.approvals import approve, submit_for_approval
    from numo9.payroll.models import (
        GLPurpose,
        PayBasis,
        PayFrequency,
        PayItemKind,
        PayrollGLMap,
        PaySchedule,
        WorkerPay,
    )
    from numo9.payroll.population import create_regular_run
    from numo9.payroll.runs import add_item, calculate
    from numo9.people.models import Worker
    from numo9.rbac.models import ApprovalLimit

    wages = _account(org, code="6300")
    with org_context(org):
        PayrollGLMap(organisation=org, purpose=GLPurpose.GROSS_WAGES, account=wages).save()
        schedule = PaySchedule(
            organisation=org,
            name="Bi-weekly staff",
            frequency=PayFrequency.BIWEEKLY,
            anchor_date=dt.date(YEAR, 1, 4),
            pay_date_offset_days=6,
        )
        schedule.full_clean()
        schedule.save()
        for first, last, salary in (("Maya", "Chen", "68000.00"), ("Omar", "Haddad", "92500.00")):
            worker = Worker(
                organisation=org,
                legal_first_name=first,
                legal_last_name=last,
                email=f"{first.lower()}.{last.lower()}@training.numo9.invalid",
                province_of_employment="ON",
                hire_date=dt.date(YEAR, 1, 5),
                status="active",
            )
            worker.full_clean()
            worker.save()
            pay = WorkerPay(
                organisation=org,
                worker=worker,
                schedule=schedule,
                pay_basis=PayBasis.SALARY,
                annual_salary=Decimal(salary),
                effective_from=worker.hire_date,
            )
            pay.full_clean()
            pay.save()
        ApprovalLimit.objects.create(
            organisation=org, user=accountant, doc_type="pay_run", max_amount=Decimal("50000")
        )
    pay_run = create_regular_run(
        schedule, dt.date(YEAR, 11, 22), dt.date(YEAR, 12, 5), user=trainer
    )
    with org_context(org):
        # Statutory amounts of the training run (the recordings explain the calculation from
        # the CRA tables; the training organisation must not depend on an edition being loaded).
        for row in pay_run.lines.all():
            for kind, code, amount in (
                (PayItemKind.STATUTORY, "cpp", "143.27"),
                (PayItemKind.STATUTORY, "ei", "42.63"),
                (PayItemKind.STATUTORY, "income_tax", "382.10"),
                (PayItemKind.EMPLOYER, "cpp_employer", "143.27"),
                (PayItemKind.EMPLOYER, "ei_employer", "59.68"),
            ):
                add_item(row, kind=kind, code=code, amount=Decimal(amount), manual=False)
    pay_run = calculate(pay_run, trainer)
    pay_run = submit_for_approval(pay_run, trainer)
    pay_run = approve(pay_run, accountant)
    return str(pay_run.status)


@transaction.atomic
def build_training_organisation(
    *, trainer_email: str, trainer_password: str | None = None, name: str = NAME
) -> TrainingResult:
    """A new, complete training organisation (module docstring)."""
    from numo9.demo.seeders import SEED_VERSION, run_seed

    trainer = _user(trainer_email, "Training lead", trainer_password)
    org = Organisation.objects.create(
        name=name, status=OrganisationStatus.ACTIVE, time_zone="America/Toronto"
    )
    run_seed(org, relative=False)
    with org_context(org):
        TrainingOrganisation(
            organisation=org, seed_version=SEED_VERSION, scenario_version=SCENARIO_VERSION
        ).save()
    accountant = _people(org, trainer)
    result = TrainingResult(org, trainer, accountant)
    result.built["filed_periods"] = _filed_gst_periods(org, trainer, accountant)
    result.built["revision"] = _revision(org, trainer)
    result.built["assets"] = _assets(org, trainer)
    result.built["loan"] = _loan(org)
    result.built["pay_run"] = _payroll(org, trainer, accountant)
    # Seed v3: receivables and payables are real invoices and bills — after the scenario, so the
    # golden invoice keeps its number 101.
    from numo9.demo.documents import add_documents

    result.built["documents"] = add_documents(org)
    return result


@transaction.atomic
def retire(org: Organisation) -> list[User]:
    """Retire a training organisation; the people who were its members (to carry over)."""
    marker = TrainingOrganisation._base_manager.select_for_update().get(
        organisation=org, retired_at__isnull=True
    )
    now = timezone.now()
    members = [m.user for m in OrganisationMember.objects.filter(organisation=org)]
    OrganisationMember.objects.filter(organisation=org).delete()
    org.name = f"{org.name} (retired {timezone.localdate(now).isoformat()})"[:200]
    org.status = OrganisationStatus.CANCELLED
    org.save(update_fields=["name", "status", "updated_at"])
    with org_context(org):
        marker.retired_at = now
        marker.save(update_fields=["retired_at", "updated_at"])
    return members


@transaction.atomic
def reset_training_organisation(
    *, trainer_email: str, trainer_password: str | None = None
) -> TrainingResult:
    """Retire the current training organisation (if any) and build a fresh one."""
    previous = current_training_organisation()
    carried = retire(previous) if previous is not None else []
    result = build_training_organisation(
        trainer_email=trainer_email, trainer_password=trainer_password
    )
    for user in carried:
        if user.pk not in (result.trainer.pk, result.accountant.pk):
            OrganisationMember.objects.get_or_create(
                organisation=result.organisation, user=user, defaults={"role": "owner"}
            )
    result.built["retired"] = previous.public_id if previous is not None else None
    return result
