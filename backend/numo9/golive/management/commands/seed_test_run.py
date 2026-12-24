"""``manage.py seed_test_run`` — the client test-run environment on numo9.pydusk.ca.

    manage.py seed_test_run --domain numo9.pydusk.ca --out /run/numo9/test-accounts.txt

Idempotent: a second run keeps every organisation and account and only refreshes passwords
when ``--reset-passwords`` is given. Test data only — never real client data.

What it creates:

- **packages** (when none is active): one per product (Accounting, Tax, Payroll, Inventory,
  Finance) and *Complete* with all five; monthly and annual CAD prices marked as test prices;
  the trial package = Complete (30 days);
- **Profitex practice** "Profitex Accounting & Tax (test)": practice admin, accountant,
  payroll specialist, reviewer;
- **platform owner** (SaaS console) — two-factor set-up is asked at first sign-in;
- **four organisations**, all served by the practice (accountant assigned), Complete package:
  1. *Demo* — the U-07 seeded Canadian demo (resettable from the console);
  2. *Scenario* — the training scenario: filed GST/HST quarters, invoice 101 → 101-1, fixed
     assets, a vehicle loan, an approved pay run;
  3. *Xero import* — the synthetic Xero exports (backend/tests/fixtures/xero) imported through
     the T-01 importer and tied out;
  4. *Empty* — chart of accounts only, for entering everything by hand;
- **org owner** (owner of 2, 3, 4 and of the demo) and **employee** (worker in the demo and the
  scenario organisation, M-06 self-service);
- **UAT roles**: the org owner is UAT decision maker, the practice accountant UAT tester.

Every account: verified email, a generated password (printed once and written to ``--out``).
"""

from __future__ import annotations

import datetime as dt
import secrets
import string
from pathlib import Path
from typing import Any

from allauth.account.models import EmailAddress
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from numo9.accounts.models import User
from numo9.tenancy.context import org_context
from numo9.tenancy.models import (
    Organisation,
    OrganisationMember,
    OrganisationRole,
    OrganisationStatus,
    Practice,
    PracticeAssignment,
    PracticeMember,
    PracticeRole,
)

PRACTICE_NAME = "Profitex Accounting & Tax (test)"
ORG_DEMO = "Maple Leaf Demo Co. (test run)"
ORG_SCENARIO = "Northern Trail Outfitters Ltd. (test run)"
ORG_XERO = "Refined Imports Inc. (Xero import test)"
ORG_EMPTY = "Blank Slate Consulting Inc. (empty test org)"

#: (code, name, products, monthly CAD cents, annual CAD cents) — TEST prices, replaced by the
#: client's package names and prices before go-live (Phase 0 client input).
PACKAGES = [
    ("accounting", "Accounting", ["accounting"], 2500, 25000),
    ("tax", "Tax", ["tax"], 1500, 15000),
    ("payroll", "Payroll", ["payroll"], 2000, 20000),
    ("inventory", "Inventory", ["inventory"], 2000, 20000),
    ("finance", "Finance", ["finance"], 1500, 15000),
    (
        "complete",
        "Complete",
        ["accounting", "tax", "payroll", "inventory", "finance"],
        6900,
        69000,
    ),
]

#: key → (local part, display name)
PEOPLE = {
    "platform_owner": ("platform-owner", "Platform Owner (test)"),
    "practice_admin": ("practice-admin", "Profitex Practice Admin (test)"),
    "accountant": ("accountant", "Profitex Accountant (test)"),
    "payroll_specialist": ("payroll", "Profitex Payroll Specialist (test)"),
    "reviewer": ("reviewer", "Profitex Reviewer (test)"),
    "org_owner": ("owner", "Organisation Owner (test)"),
    "employee": ("employee", "Jordan Employee (test)"),
}


def _password() -> str:
    alphabet = string.ascii_letters + string.digits
    body = "".join(secrets.choice(alphabet) for _ in range(14))
    return f"N9-{body}!"


class Command(BaseCommand):
    help = "Create or refresh the client test-run environment (test data only)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--domain", default="numo9.pydusk.ca", help="Host of the test run.")
        parser.add_argument("--email-domain", default="", help="Domain of the test addresses.")
        parser.add_argument("--out", default="", help="File for the account list (mode 600).")
        parser.add_argument(
            "--reset-passwords", action="store_true", help="New passwords for existing accounts."
        )
        parser.add_argument("--skip-xero", action="store_true", help="No Xero import org.")

    # ---- entry -------------------------------------------------------------------------------

    def handle(self, *args: Any, **options: Any) -> None:
        self.domain = options["domain"]
        self.email_domain = options["email_domain"] or f"test.{self.domain}"
        self.reset = options["reset_passwords"]
        self.lines: list[str] = []
        self.complete = self._packages()
        users = {key: self._user(key) for key in PEOPLE}
        self._platform_owner(users["platform_owner"])
        practice, members = self._practice(users)
        orgs: dict[str, Organisation] = {}
        orgs["demo"] = self._demo(users)
        orgs["scenario"] = self._scenario(users)
        if not options["skip_xero"]:
            orgs["xero"] = self._xero(users)
        orgs["empty"] = self._empty(users)
        for organisation in orgs.values():
            self._serve(practice, members, organisation)
            self._subscribe(organisation)
        self._uat_roles(users)
        self._repair_tax_lines()
        self._report(orgs, options["out"])

    def _repair_tax_lines(self) -> None:
        """Bank transactions posted before the fix carried their control role as the tax line's
        component (``gst_hst_payable``, no rate): point them at the tax code's component."""
        from numo9.banking.transactions import ROLE_COMPONENT_KINDS, _code_component
        from numo9.tax.models import TaxLine
        from numo9.tenancy.context import org_context

        fixed = 0
        stale = TaxLine.objects.unscoped(reason="seed_test_run: repair bank tax lines").filter(
            component__in=list(ROLE_COMPONENT_KINDS)
        )
        with transaction.atomic():
            for line in stale.exclude(code="").select_related("organisation"):
                with org_context(line.organisation):
                    component = _code_component(line.code, line.component, line.date)
                if component is None:
                    continue
                line.component, line.kind, line.rate = component.key, component.kind, component.rate
                line.save(update_fields=["component", "kind", "rate"])
                fixed += 1
        if fixed:
            self.stdout.write(f"Tax lines repaired: {fixed}")

    # ---- packages ----------------------------------------------------------------------------

    @transaction.atomic
    def _packages(self) -> Any:
        from numo9.catalogue.models import Product
        from numo9.entitlements.models import TrialConfig
        from numo9.packages.models import (
            BillingInterval,
            Package,
            PackagePrice,
            PackageProduct,
            PackageStatus,
        )

        complete = Package.objects.filter(code="complete").first()
        if complete is None and Package.objects.filter(status=PackageStatus.ACTIVE).exists():
            complete = (
                Package.objects.filter(status=PackageStatus.ACTIVE).order_by("-sort", "-pk").first()
            )
        if complete is None:
            for sort, (code, name, products, monthly, annual) in enumerate(PACKAGES):
                package = Package.objects.create(
                    code=code,
                    name_i18n={"en-CA": name, "fr-CA": name},
                    sort=sort,
                    is_founding_eligible=True,
                )
                for product in products:
                    PackageProduct.objects.create(
                        package=package, product=Product.objects.get(code=product)
                    )
                for interval, cents in (
                    (BillingInterval.MONTH, monthly),
                    (BillingInterval.YEAR, annual),
                ):
                    PackagePrice.objects.create(
                        package=package,
                        interval=interval,
                        amount_cents=cents,
                        effective_from=timezone.localdate() - dt.timedelta(days=1),
                    )
                package.status = PackageStatus.ACTIVE
                package.save()
                if code == "complete":
                    complete = package
            self.stdout.write(
                "Packages created (test prices): " + ", ".join(p[1] for p in PACKAGES)
            )
        config = TrialConfig.current()
        if config.package_id is None:
            config.package = complete
            config.save()
        return complete

    # ---- people ------------------------------------------------------------------------------

    def _user(self, key: str) -> User:
        local, name = PEOPLE[key]
        email = f"{local}@{self.email_domain}"
        user = User.objects.filter(email__iexact=email).first()
        password = ""
        if user is None:
            password = _password()
            user = User.objects.create_user(email=email, password=password, name=name)
        elif self.reset:
            password = _password()
            user.set_password(password)
            user.save(update_fields=["password"])
        EmailAddress.objects.update_or_create(
            user=user, email=user.email, defaults={"verified": True, "primary": True}
        )
        self.lines.append(
            f"{key:<20} {email:<45} {password or '(unchanged — use --reset-passwords)'}"
        )
        return user

    def _platform_owner(self, user: User) -> None:
        from numo9.rbac.models import Role, RoleAssignment

        role = Role.objects.get(scope="platform", key="platform_owner", is_system=True)
        RoleAssignment.objects.get_or_create(role=role, user=user, organisation=None, practice=None)

    @transaction.atomic
    def _practice(self, users: dict[str, User]) -> tuple[Practice, list[PracticeMember]]:
        practice = Practice.objects.filter(name=PRACTICE_NAME).first() or Practice.objects.create(
            name=PRACTICE_NAME
        )
        members = []
        for key, role in (
            ("practice_admin", PracticeRole.PRACTICE_ADMIN),
            ("accountant", PracticeRole.ACCOUNTANT),
            ("payroll_specialist", PracticeRole.PAYROLL_SPECIALIST),
            ("reviewer", PracticeRole.REVIEWER),
        ):
            member, _ = PracticeMember.objects.get_or_create(
                practice=practice, user=users[key], defaults={"role": role}
            )
            members.append(member)
        return practice, members

    def _serve(
        self, practice: Practice, members: list[PracticeMember], organisation: Organisation
    ) -> None:
        assignment, _ = PracticeAssignment.objects.get_or_create(
            practice=practice, organisation=organisation
        )
        for member in members:
            if member.role != PracticeRole.PRACTICE_ADMIN:
                assignment.assigned_staff.add(member)

    def _member(self, organisation: Organisation, user: User, role: str) -> None:
        OrganisationMember.objects.update_or_create(
            organisation=organisation, user=user, defaults={"role": role}
        )

    def _worker(self, organisation: Organisation, user: User) -> None:
        from numo9.people.lifecycle import activate
        from numo9.people.models import Worker, WorkerStatus
        from numo9.people.worker_users import link, link_of

        with org_context(organisation):
            if link_of(user, organisation) is not None:
                return
            worker = Worker.objects.filter(email=user.email, deleted_at__isnull=True).first()
            if worker is None:
                worker = Worker(
                    organisation=organisation,
                    legal_first_name="Jordan",
                    legal_last_name="Employee",
                    email=user.email,
                    province_of_employment="ON",
                    hire_date=timezone.localdate() - dt.timedelta(days=365),
                )
                worker.full_clean()
                worker.save()
            if worker.status == WorkerStatus.DRAFT:
                activate(worker)
            link(worker, user)

    # ---- organisations -----------------------------------------------------------------------

    def _find(self, name: str) -> Organisation | None:
        return Organisation.objects.filter(name=name).order_by("created_at", "pk").first()

    def _demo(self, users: dict[str, User]) -> Organisation:
        from numo9.demo.cloning import create_demo
        from numo9.demo.reset import reset_demo
        from numo9.demo.seeders import SEED_VERSION

        organisation = self._find(ORG_DEMO) or create_demo(name=ORG_DEMO)
        if (organisation.demo_seed_version or 0) < SEED_VERSION:
            # A newer seed (v3: real invoices and bills, recent dates): bring the demo to it.
            reset_demo(organisation)
            organisation.refresh_from_db()
            self.stdout.write(f"Demo organisation reset to seed v{SEED_VERSION}")
        with transaction.atomic():
            self._member(organisation, users["org_owner"], OrganisationRole.OWNER)
            self._member(organisation, users["employee"], OrganisationRole.EMPLOYEE)
            self._worker(organisation, users["employee"])
            Organisation.objects.filter(pk=organisation.pk).update(last_active_at=timezone.now())
            self._rename_profile(organisation, ORG_DEMO)
        self.stdout.write(f"Demo organisation ready: {organisation.public_id}")
        return organisation

    def _scenario(self, users: dict[str, User]) -> Organisation:
        from numo9.demo.seeders import SEED_VERSION
        from numo9.training.models import TrainingOrganisation
        from numo9.training.organisation import (
            build_training_organisation,
            current_training_organisation,
            retire,
        )

        organisation = current_training_organisation()
        if organisation is not None:
            with org_context(organisation):
                built_on = (
                    TrainingOrganisation.objects.values_list("seed_version", flat=True).first() or 0
                )
            if built_on < SEED_VERSION:
                # Built on an older seed (receivables with no invoices behind them): retire it
                # and build the scenario again on the current seed.
                with transaction.atomic():
                    retire(organisation)
                self.stdout.write(f"Scenario organisation retired (seed v{built_on})")
                organisation = None
        if organisation is None:
            result = build_training_organisation(
                trainer_email=users["org_owner"].email, name=ORG_SCENARIO
            )
            organisation = result.organisation
            self.stdout.write(f"Scenario organisation built: {result.built}")
        with transaction.atomic():
            self._member(organisation, users["org_owner"], OrganisationRole.OWNER)
            self._member(organisation, users["employee"], OrganisationRole.EMPLOYEE)
            self._worker(organisation, users["employee"])
            Organisation.objects.filter(pk=organisation.pk).update(name=ORG_SCENARIO)
            self._rename_profile(organisation, ORG_SCENARIO)
        organisation.refresh_from_db()
        return organisation

    def _rename_profile(self, organisation: Organisation, name: str) -> None:
        """Keep Settings → General (report headers, letters, templates) on the test-run name."""
        from numo9.orgsettings.models import OrganisationSettings

        legal = name.replace(" (test run)", "")
        OrganisationSettings.objects.unscoped(reason="seed_test_run: org profile name").filter(
            organisation_id=organisation.pk
        ).update(display_name=name, legal_name=legal)

    def _new_org(self, name: str, owner: User) -> tuple[Organisation, bool]:
        from numo9.ledger.models import Account
        from numo9.ledger.template import load_template

        organisation = self._find(name)
        created = organisation is None
        if organisation is None:
            organisation = Organisation.objects.create(
                name=name, status=OrganisationStatus.ACTIVE, time_zone="America/Toronto"
            )
        self._member(organisation, owner, OrganisationRole.OWNER)
        with org_context(organisation):
            if not Account.objects.exists():
                load_template(organisation, "ON")
        return organisation, created

    def _xero(self, users: dict[str, User]) -> Organisation:
        """A new organisation imported from the synthetic Xero exports (tests/xero_dataset —
        the dataset of the T-01 CI smoke), conversion date 1 July 2026, tie-out 0.00."""
        import json
        import tempfile
        from decimal import Decimal

        from numo9.orgsettings.models import TaxRegistration
        from numo9.orgsettings.service import get_settings
        from numo9.rbac.models import ApprovalDocumentType, ApprovalLimit
        from numo9.xero_import.models import ImportBatch

        organisation = self._find(ORG_XERO)
        if organisation is None:
            organisation = Organisation.objects.create(
                name=ORG_XERO, status=OrganisationStatus.ACTIVE, time_zone="America/Toronto"
            )
        owner = users["org_owner"]
        self._member(organisation, owner, OrganisationRole.OWNER)
        with org_context(organisation):
            if ImportBatch.objects.filter(status="imported").exists():
                return organisation
            org_settings = get_settings(organisation)
            org_settings.physical_province = "ON"
            org_settings.save()
            if not TaxRegistration.objects.filter(type="rt").exists():
                TaxRegistration(
                    organisation=organisation,
                    type="rt",
                    number="123456782RT0001",
                    effective_from=dt.date(2020, 1, 1),
                ).save()
            for doc_type in ApprovalDocumentType.values:
                ApprovalLimit.objects.get_or_create(
                    organisation=organisation,
                    user=owner,
                    doc_type=doc_type,
                    defaults={"max_amount": Decimal("1e8")},
                )
            if ImportBatch.objects.exists():
                self.stderr.write("Xero import org has an unfinished batch: left as it is.")
                return organisation
        try:
            from tests.xero_dataset import sample
        except ImportError as error:
            self.stderr.write(f"Synthetic Xero dataset not in this image: {error}")
            return organisation
        import io

        with tempfile.TemporaryDirectory() as folder:
            for _kind, name, data in sample().files():
                (Path(folder) / name).write_bytes(data)
            out = io.StringIO()
            try:
                call_command(
                    "import_xero",
                    org=str(organisation.public_id),
                    dir=folder,
                    user=owner.email,
                    conversion_date="2026-07-01",
                    accept_suggestions=True,
                    stdout=out,
                )
                result = json.loads(out.getvalue() or "{}")
                self.stdout.write(
                    f"Xero import: imported={result.get('imported')} "
                    f"difference={result.get('difference')}"
                )
            except Exception as error:  # the other organisations stay usable
                self.stderr.write(f"Xero import did not finish: {error}")
        return organisation

    def _empty(self, users: dict[str, User]) -> Organisation:
        organisation, _created = self._new_org(ORG_EMPTY, users["org_owner"])
        return organisation

    def _subscribe(self, organisation: Organisation) -> None:
        from numo9.entitlements.cache import bump_organisation
        from numo9.entitlements.models import Subscription, SubscriptionStatus

        if organisation.is_demo:
            return
        with org_context(organisation), transaction.atomic():
            current = (
                Subscription.objects.filter(organisation=organisation, deleted_at__isnull=True)
                .exclude(status=SubscriptionStatus.CANCELLED)
                .first()
            )
            if current is None:
                Subscription.objects.create(
                    organisation=organisation,
                    package=self.complete,
                    status=SubscriptionStatus.ACTIVE,
                    current_period_end=timezone.now() + dt.timedelta(days=365),
                    status_changed_at=timezone.now(),
                )
        bump_organisation(str(organisation.public_id))

    def _uat_roles(self, users: dict[str, User]) -> None:
        from numo9.rbac.models import Role, RoleAssignment

        for key, role_key in (("org_owner", "uat_decision_maker"), ("accountant", "uat_tester")):
            role = Role.objects.filter(scope="platform", key=role_key, is_system=True).first()
            if role is not None:
                RoleAssignment.objects.get_or_create(
                    role=role, user=users[key], organisation=None, practice=None
                )

    # ---- output ------------------------------------------------------------------------------

    def _report(self, orgs: dict[str, Organisation], out: str) -> None:
        text = [
            f"Numo9 test run — https://{self.domain}",
            f"Generated {timezone.now():%Y-%m-%d %H:%M} UTC",
            "",
            "ACCOUNTS (role, email, password)",
            *self.lines,
            "",
            "ORGANISATIONS",
            *(f"{key:<10} {org.name}  ({org.public_id})" for key, org in orgs.items()),
            "",
            f"Practice: {PRACTICE_NAME} — serves every organisation above.",
            "Platform owner: two-factor set-up is requested at first sign-in (authenticator app).",
        ]
        body = "\n".join(text) + "\n"
        self.stdout.write(body)
        if out:
            path = Path(out)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
            path.chmod(0o600)
