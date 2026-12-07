from typing import Any

from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PayrollConfig(AppConfig):
    """Payroll — Canada (Component N). N-12 adds the CRA payroll tables as versioned data: the
        edition template, ``PayrollEdition`` and its figures, the upload parser and validators, the
        activation service and the edition resolver (ADR-0015). N-02 adds pay schedules and pay
    runs: the state machine, population, approval, GL mapping, posting and reversal. N-03 adds
    pay item types, the slip box / code table, pay items per worker and their calculation."""

    name = "numo9.payroll"
    label = "payroll"
    verbose_name = _("Payroll")

    def ready(self) -> None:
        from django.db.models.signals import post_delete, post_migrate, post_save

        from numo9.tenancy.sweep import SWEEP_FACTORIES

        from . import notifications  # noqa: F401  (pay-run approval events, N-02-T08)
        from . import register as _register  # noqa: F401  (payroll register report, N-05-T06)
        from .models import PayRun as _PayRun
        from .stubs import on_run_saved as _stubs_after_post

        # N-05-T04: a posted run gets its pay stubs (background job, on commit).
        post_save.connect(
            _stubs_after_post, sender=_PayRun, dispatch_uid="payroll_stubs_after_post"
        )
        # N-05-T07: the register is tied out to the payroll journal after every posting.
        from .tieout import on_run_saved as _tieout_after_post

        post_save.connect(
            _tieout_after_post, sender=_PayRun, dispatch_uid="payroll_tieout_after_post"
        )

        SWEEP_FACTORIES["payroll.PayRun"] = _sweep_run
        SWEEP_FACTORIES["payroll.PayRunLine"] = _sweep_line  # N-04-T24 explain
        SWEEP_FACTORIES["payroll.PayStub"] = _sweep_stub  # N-05-T08
        # Pre-flight "TD1 missing" reads the TD1 records of M-04-T04 (seam of N-02-T06).
        from numo9.people.td1 import has_td1

        from .preflight import register_td1_lookup

        register_td1_lookup(has_td1)
        # Self-service serves the issued stub PDFs (N-05-T05 → the M-06-T03 seam).
        from numo9.people.me_api import register_stub_pdf

        from .stubs import stub_link

        register_stub_pdf(stub_link)
        # Saved views of the pay-runs list (N-02-T19).
        from numo9.workspace.saved_views import register_list

        register_list("payroll.runs", _("Pay runs"))
        SWEEP_FACTORIES["payroll.PaySchedule"] = _sweep_schedule
        SWEEP_FACTORIES["payroll.PayItemType"] = _sweep_item_type  # N-03-T12
        SWEEP_FACTORIES["payroll.WorkerPayItem"] = _sweep_pay_item
        SWEEP_FACTORIES["payroll.EmployerContributionRate"] = _sweep_rate

        # Pay-run transition events in the audit viewer (N-02-T20): labels and ?scope=payroll.
        from numo9.audit.presenter import ACTION_LABELS
        from numo9.audit.query import register_scope

        from .audit import ACTIONS, SCOPE_TYPES

        ACTION_LABELS.update(ACTIONS)
        register_scope("payroll", SCOPE_TYPES)
        from .models import PayrollEdition
        from .resolver import on_edition_change

        # The pay-date → edition cache is versioned; any edition change invalidates it (N-12-T09).
        post_save.connect(
            on_edition_change, sender=PayrollEdition, dispatch_uid="payroll_edition_cache"
        )
        post_delete.connect(
            on_edition_change, sender=PayrollEdition, dispatch_uid="payroll_edition_cache_del"
        )

        # Built constants are dropped when an edition is activated (N-01-T05).
        from .activation import edition_activated
        from .constants import on_edition_activated

        edition_activated.connect(on_edition_activated, dispatch_uid="payroll_constants_cache")
        # … and the calculated runs it now covers are recomputed by a job (N-12-T10).
        from .statutory.recompute import start_recompute

        edition_activated.connect(start_recompute, dispatch_uid="payroll_recompute_drafts")

        # The system pay item types, seeded the first time an organisation is entitled to
        # Payroll (N-03-T04; also lazily on first use).
        from numo9.entitlements.activation import on_activation

        from .item_seed import PRODUCT, seed_on_activation

        on_activation(PRODUCT, seed_on_activation)

        # Pay items become run items before any other calculator runs (N-03-T07), and as soon
        # as a run is populated.
        from .automobile import automobile_formula
        from .benefits import record_bases
        from .items import register_formula

        # Formula handlers of pay item types (N-03-T09 …).
        register_formula("automobile", automobile_formula)
        from .benefit_handlers import HANDLERS

        for formula, handler in HANDLERS.items():  # N-03-T10
            register_formula(formula, handler)
        from .employer import apply_employer_contributions, rrsp_match

        register_formula("rrsp_match", rrsp_match)  # N-03-T11
        from .items import apply_pay_items
        from .population import POPULATION_HOOKS
        from .runs import CALCULATORS

        if apply_pay_items not in CALCULATORS:
            CALCULATORS.insert(0, apply_pay_items)
        # … then the line's taxable / pensionable / insurable bases (N-03-T08).
        if record_bases not in CALCULATORS:
            CALCULATORS.insert(CALCULATORS.index(apply_pay_items) + 1, record_bases)
        # … with the automatic employer contributions (EHT, WCB) in between (N-03-T11).
        if apply_employer_contributions not in CALCULATORS:
            CALCULATORS.insert(CALCULATORS.index(record_bases), apply_employer_contributions)
        # … and last, the statutory engine on the bases just recorded (N-04, ADR-0016).
        from .statutory.engine import apply_statutory

        if apply_statutory not in CALCULATORS:
            CALCULATORS.append(apply_statutory)
        # The run's constants snapshot, stored by every calculation (N-04-T19 / N-01-T04).
        from .runs import CALCULATED_HOOKS
        from .statutory.orchestrator import store_snapshot

        if store_snapshot not in CALCULATED_HOOKS:
            CALCULATED_HOOKS.append(store_snapshot)
        if apply_pay_items not in POPULATION_HOOKS:
            POPULATION_HOOKS.append(apply_pay_items)

        # What a practice payroll specialist may do in each organisation: the organisation's
        # practice payroll access, applied by the permission resolver (N-10-T02).
        from .practice_access import register as _register_practice_access

        _register_practice_access()
        # The practice home tile "Payroll due / remittances due" (N-10-T07, V-04 registry).
        from .practice_widget import register as _register_practice_widget

        _register_practice_widget()

        # The T4 / T4A / RL-1 box and code reference table (N-03-T03), re-seeded after every
        # migrate and flush (migration 0010 seeds it first).
        post_migrate.connect(_seed_box_codes, sender=self, dispatch_uid="payroll_box_codes")


def _seed_box_codes(sender: AppConfig, **kwargs: Any) -> None:
    from django.apps import apps as global_apps

    from .box_codes import seed_box_codes

    # The migration state's model, like the data migration (no audit: platform reference data).
    state = kwargs.get("apps") or global_apps
    try:
        model = state.get_model("payroll", "T4BoxCode")
    except LookupError:  # migrated to a state before 0010
        return
    seed_box_codes(model)


def _sweep_item_type(organisation: Any) -> Any:
    """A custom (archivable) reimbursement type for the tenant sweep."""
    import uuid

    from numo9.tenancy.context import org_context

    from .models import PayItemType

    with org_context(organisation):
        return PayItemType.objects.create(
            organisation=organisation,
            code=f"sweep-{uuid.uuid4().hex[:8]}",
            name="Sweep",
            category="reimbursement",
            not_reported=True,
        )


def _sweep_pay_item(organisation: Any) -> Any:
    """A union-dues pay item of a new worker (N-03-T12 tenant sweep)."""
    import datetime as dt
    from decimal import Decimal

    from numo9.tenancy.context import org_context
    from numo9.tenancy.sweep import make_row

    from .item_seed import ensure_system_item_types
    from .models import PayItemType, WorkerPayItem

    ensure_system_item_types(organisation)
    from numo9.people.models import Worker

    worker = make_row(Worker, organisation)
    with org_context(organisation):
        return WorkerPayItem.objects.create(
            organisation=organisation,
            worker=worker,
            item_type=PayItemType.objects.get(code="union_dues"),
            amount=Decimal("20.00"),
            effective_from=dt.date(2026, 1, 1),
        )


def _sweep_rate(organisation: Any) -> Any:
    from numo9.tenancy.context import org_context

    from .item_seed import ensure_system_item_types
    from .models import EmployerContributionRate

    ensure_system_item_types(organisation)
    with org_context(organisation):
        return EmployerContributionRate.objects.filter(organisation=organisation).first()


def _sweep_run(organisation: Any) -> Any:
    """A bonus run (no schedule needed) for the tenant sweep (N-02-T18)."""
    import datetime as dt

    from django.db import transaction

    from numo9.tenancy.context import org_context

    from .models import PayRun, PayRunType

    with org_context(organisation), transaction.atomic():
        run = PayRun(
            organisation=organisation,
            run_type=PayRunType.BONUS,
            period_start=dt.date(2026, 12, 18),
            period_end=dt.date(2026, 12, 18),
            pay_date=dt.date(2026, 12, 18),
        )
        run.save()
        return run


def _sweep_line(organisation: Any) -> Any:
    """A line of a bonus run for a new worker (N-04-T24 tenant sweep)."""
    from numo9.people.models import Worker
    from numo9.tenancy.context import org_context
    from numo9.tenancy.sweep import make_row

    from .models import PayRunLine

    run = _sweep_run(organisation)
    worker = make_row(Worker, organisation)
    with org_context(organisation):
        return PayRunLine.objects.create(organisation=organisation, run=run, worker=worker)


def _sweep_stub(organisation: Any) -> Any:
    """A pending stub of a sweep run's line (N-05-T08)."""
    from numo9.people.models import Worker
    from numo9.tenancy.context import org_context

    from .models import PayRunLine, PayStub

    run = _sweep_run(organisation)
    with org_context(organisation):
        worker = Worker.objects.create(
            organisation=organisation,
            legal_first_name="Sweep",
            legal_last_name="Worker",
            province_of_employment="ON",
            hire_date=run.pay_date,
        )
        line = PayRunLine.objects.create(organisation=organisation, run=run, worker=worker)
        return PayStub.objects.create(organisation=organisation, run=run, line=line, worker=worker)


def _sweep_schedule(organisation: Any) -> Any:
    """A bi-weekly schedule for the tenant sweep (N-02-T13)."""
    import datetime as dt
    import uuid

    from numo9.tenancy.context import org_context

    from .models import PayFrequency, PaySchedule

    with org_context(organisation):
        row = PaySchedule(
            organisation=organisation,
            name=f"Sweep {uuid.uuid4().hex[:8]}",
            frequency=PayFrequency.BIWEEKLY,
            anchor_date=dt.date(2026, 1, 4),
            pay_date_offset_days=6,
        )
        row.save()
        return row
