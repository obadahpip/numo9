"""System roles seeded with default permission sets (A-03-T03). Acceptance: 15 system roles —
16 since the platform content editor of the website CMS (Q-03-T11)."""

from __future__ import annotations

from collections.abc import Iterator
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import translation

from numo9.rbac.catalogue import Permission, Risk, Scope, catalogue
from numo9.rbac.models import Role, RolePermission
from numo9.rbac.system_roles import SYSTEM_ROLES, sync_system_roles, system_role
from numo9.tenancy.models import OrganisationRole, PracticeRole

pytestmark = pytest.mark.django_db


def grants(scope: str, key: str) -> set[str]:
    role = Role.objects.get(is_system=True, scope=scope, key=key)
    return set(role.grants.values_list("permission", flat=True))


ORG_PERMS = {p.key for p in catalogue if p.scope == Scope.ORGANISATION}
PRACTICE_PERMS = {p.key for p in catalogue if p.scope == Scope.PRACTICE}
PLATFORM_PERMS = {p.key for p in catalogue if p.scope == Scope.PLATFORM}


def test_fifteen_system_roles_are_seeded() -> None:
    system = Role.objects.filter(is_system=True)
    assert system.count() == 18
    by_scope = {s: set(system.filter(scope=s).values_list("key", flat=True)) for s in Scope}
    assert by_scope[Scope.PLATFORM] == {
        "platform_owner",
        "platform_support",
        "content_editor",
        "uat_tester",  # T-02-T03
        "uat_decision_maker",
    }
    # The membership roles of A-01 are exactly the practice and organisation system roles.
    assert by_scope[Scope.PRACTICE] == set(PracticeRole.values)
    assert by_scope[Scope.ORGANISATION] == set(OrganisationRole.values)
    assert not system.filter(organisation__isnull=False).exists()
    assert not system.filter(practice__isnull=False).exists()


def test_names_are_stored_in_english_and_translated_by_key() -> None:
    assert Role.objects.get(is_system=True, key="accountant_delegate").name == "Accountant delegate"
    with translation.override("fr-ca"):
        assert str(system_role("organisation", "owner").name) == "Propriétaire"


#: Owner-only permissions: closing the organisation (A-03) and billing (U-04-T05).
OWNER_ONLY = {"organisation.close", "organisation.billing.view", "organisation.billing.manage"}


def test_owner_only_permissions_go_to_the_owner_role_only() -> None:
    """U-04-T16: billing (and closing) never reach practice staff or broad organisation roles."""
    owner_only = {p.key for p in catalogue if p.owner_only}
    assert owner_only >= OWNER_ONLY
    for role in SYSTEM_ROLES:
        granted = role.permission_keys()
        if role.key == "owner":
            assert owner_only <= granted
        else:
            assert not granted & owner_only, role.key


def test_owner_and_admin() -> None:
    assert grants("organisation", "owner") == ORG_PERMS
    assert grants("organisation", "admin") == ORG_PERMS - OWNER_ONLY


def test_practice_admin_runs_the_practice_and_its_clients() -> None:
    assert grants("practice", "practice_admin") == PRACTICE_PERMS | (ORG_PERMS - OWNER_ONLY)


def test_accountants_keep_books_but_do_not_manage_users() -> None:
    for scope, key in [("practice", "accountant"), ("organisation", "accountant_delegate")]:
        got = grants(scope, key)
        assert "organisation.settings.manage" in got
        assert "organisation.members.view" in got
        assert not got & {
            "organisation.members.invite",
            "organisation.members.manage",
            "roles.role.manage",
            "roles.assignment.manage",
            "roles.limit.manage",
            "organisation.close",
        }
    assert grants("practice", "accountant") & PRACTICE_PERMS == {
        "practice.profile.view",
        "practice.staff.view",
        "practice.clients.create",
        "practice.directory.view",  # the organisation directory (V-01)
        "practice.services.view",  # the service catalogue, read-only (O-01-T06)
        "practice.engagements.view",  # engagements of assigned clients (O-02-T11)
        "practice.engagements.manage",
        "practice.requests.view",  # document requests of assigned clients (O-03-T07)
        "practice.requests.manage",
        "practice.requests.review",
        "practice.deadlines.view",  # deadlines of assigned clients (O-04-T12)
        "practice.deadlines.manage",  # custom deadline entries
        "practice.tasks.view",  # staff tasks of assigned clients (O-06-T07)
        "practice.tasks.manage",
    }


def test_read_only_and_reviewer_change_nothing() -> None:
    read_only = {
        p.key for p in catalogue if p.read_only and p.scope != Scope.PLATFORM and not p.owner_only
    }
    assert grants("practice", "read_only") == read_only
    reviewer = grants("practice", "reviewer")
    # The reviewer reads and approves (journals, C-04-T07) — and changes nothing else.
    assert all(
        catalogue.get(k).read_only or catalogue.get(k).action in {"approve", "review"}
        for k in reviewer
    )
    assert "accounting.journals.approve" in reviewer
    assert "practice.staff.view" in reviewer


def test_functional_roles_start_small() -> None:
    # Documents are read-only for the functional roles (A-06); their own modules arrive later.
    # Sales and purchasing keep contacts (B-01-T11): customers and suppliers are their work; each
    # sees its own side's documents (D-01-T09); sales sees, writes, approves and emails invoices
    # (D-03a) and manages quotes (D-02), records payments received and their credits (D-05);
    # purchasing writes, approves (within a limit) and receives purchase orders (E-01) and enters
    # and approves bills (E-02) and expense claims (E-04). Every
    # functional role that reads reports runs them (K-01).
    for key, own in (
        (
            "sales",
            {
                "sales.document.view",
                "sales.document.regenerate",  # X-02-T24: renditions in the other language
                "sales.invoices.view",
                "sales.invoices.write",
                "sales.invoices.approve",
                "sales.invoices.send",
                "sales.quotes.view",
                "sales.quotes.manage",
                "sales.payments.view",
                "sales.payments.write",
                "sales.payments.delete",
                "payments.refund",  # online refunds within the approval limit (P-05-T07)
                "payments.disputes.manage",  # responds to card disputes (P-05-T07)
                "reports.reports.view",
                "purchases.expenses.own",  # self-service (E-04-T08)
                "accounting.time.own",  # their own time on projects (J-02)
                "inventory.items.view",  # picks items on quotes and invoices (H-01-T10)
                "inventory.stock.view",  # sees stock on hand and stock cards (H-03-T08)
                "inventory.analytics.view",  # best sellers (H-09): inventory is read-only to them
                "inventory.pricing.view",  # margins and price scenarios (H-12), read-only
                "reports.kpis.view",  # the KPI dashboard (H-13) follows reading reports
            },
        ),
        (
            "purchasing",
            {
                "purchases.document.view",
                "purchases.document.regenerate",  # X-02-T24
                "purchases.orders.view",
                "purchases.orders.write",
                "purchases.orders.approve",
                "purchases.orders.receive",
                "purchases.bills.view",
                "purchases.bills.write",
                "purchases.bills.approve",
                "purchases.expenses.view",
                "purchases.expenses.write",
                "purchases.expenses.approve",
                "purchases.expenses.own",
                "purchases.practice_services.view",  # buys the accountant's services (P-03)
                "purchases.practice_services.buy",
                "accounting.time.own",  # their own time on projects (J-02)
                "reports.reports.view",
                "inventory.items.view",  # inventory read-only (H-01-T10)
                "inventory.stock.view",  # stock read-only: receipts move it (H-03-T08)
                "inventory.analytics.view",  # best sellers (H-09), read-only like the rest
                "inventory.pricing.view",  # margins and price scenarios (H-12), read-only
                "reports.kpis.view",  # the KPI dashboard (H-13) follows reading reports
            },
        ),
    ):
        assert grants("organisation", key) == {
            "organisation.profile.view",
            "documents.file.view",
            "documents.capture.view",  # capture items of the inbox, read-only (E-05-T14)
            "contacts.contacts.view",
            "contacts.contacts.manage",
            *own,
        }, key
    assert grants("organisation", "payroll") == {
        "organisation.profile.view",
        "documents.file.view",
        "documents.capture.view",
        "reports.reports.view",
        "purchases.expenses.own",
        "accounting.time.own",
        "payroll.constants.view",  # the payroll tables in use (N-01-T06)
        "reports.kpis.view",  # the KPI dashboard (H-13) follows reading reports
        # M-01-T09: sees the workers it pays (HR read-only) and reveals SIN / bank details.
        "hr.worker.view",
        "payroll.sin.view",
        "payroll.bank.view",
        # N-02-T18: see, approve (within their limit, never their own) and post pay runs.
        "payroll.runs.view",
        "payroll.runs.approve",
        "payroll.runs.post",
        "hr.documents.view",  # M-05-T05: HR letters read-only
        "hr.leave.view",  # M-03-T10: leave read-only (vacation flows into pay runs)
        # N-02-T13: prepare pay runs and manage pay schedules.
        "payroll.runs.prepare",
        "payroll.schedules.manage",
        # N-03-T12: pay item types, employer rates and employees' pay items.
        "payroll.items.view",
        "payroll.items.manage",
        "payroll.pay_items.manage",
        # N-06-T09: create / download the direct-deposit file; set up EFT originators.
        "payroll.eft.generate",
        "payroll.eft.settings",
        # N-07-T12: remittances — see them, set the remitter type, record payments.
        "payroll.remittances.view",
        "payroll.remittances.manage",
        "payroll.remittances.pay",
        # N-08: year-end slips (T4A / T5 worksheet, transmitter) — by the module rule.
        "payroll.yearend.view",
        "payroll.yearend.manage",
        # N-09-T08: Records of Employment — see, prepare, export the ROE Web file.
        "payroll.roe.view",
        "payroll.roe.manage",
        "payroll.roe.generate",
        # N-11-T08: worker classification — questionnaire, evidence and the determination.
        "payroll.classification.view",
        "payroll.classification.edit",
        "payroll.classification.determine",
        # N-13-T10: statutory holiday calendars, organisation holidays, stat-pay rules.
        "payroll.holidays.view",
        "payroll.holidays.manage",
    }
    assert grants("organisation", "hr") == {
        "organisation.profile.view",
        "documents.file.view",
        "documents.capture.view",
        "purchases.expenses.own",
        "accounting.time.own",
        "hr.worker.view",  # M-01-T09: the worker master, never the SIN / bank reveal
        "hr.worker.edit",
        "hr.leave.approve",  # M-03-T09: the HR fallback of leave approval
        "hr.documents.view",  # M-05-T05: letter templates and letters
        "hr.documents.edit",
        "hr.documents.generate",
        "hr.leave.view",  # M-03-T10: leave policies, requests, balances, calendar
        "hr.leave.edit",
    }
    # Employees: their own expense claims (self-service, E-04-T08) and time (J-02).
    assert grants("organisation", "employee") == {
        "organisation.profile.view",
        "purchases.expenses.own",
        "accounting.time.own",
    }


def test_platform_roles() -> None:
    assert grants("platform", "platform_owner") == PLATFORM_PERMS
    assert grants("platform", "platform_support") == {
        "platform.console.view",
        "platform.jobs.view",
        "platform.ops.view",  # S-04-T12: Operations › Monitoring / Backups (read only)
        "platform.impersonate",
        "platform.audit.view",  # A-04-T07
    }
    # UAT (T-02-T03): a tester can't sign; the decision-maker signs and reads the sheet.
    assert grants("platform", "uat_tester") == {"uat.test"}
    assert grants("platform", "uat_decision_maker") == {"uat.test", "uat.sign"}


def test_every_tenant_role_can_see_the_organisation_details() -> None:
    for definition in SYSTEM_ROLES:
        if definition.scope != Scope.PLATFORM:
            assert "organisation.profile.view" in grants(definition.scope, definition.key)


def test_every_grant_is_valid_for_its_role() -> None:
    for grant in RolePermission.objects.select_related("role"):
        grant.clean()  # in the catalogue and grantable at the role's scope


# ---- the sync keeps roles in step with the catalogue -------------------------------------------


@pytest.fixture
def new_permissions() -> Iterator[None]:
    added = [
        Permission("sales.invoice.view", "View invoices", "sales", Risk.LOW),
        Permission("sales.invoice.approve", "Approve invoices", "sales", Risk.HIGH),
        Permission("sales.invoice.void", "Void invoices", "sales", Risk.CRITICAL),
        Permission("payroll.payrun.post", "Post pay runs", "payroll", Risk.HIGH),
    ]
    for permission in added:
        catalogue.register(permission)
    yield
    for permission in added:
        catalogue.unregister(permission.key)


def test_sync_grants_permissions_declared_later_and_removes_dropped_ones(
    new_permissions: None,
) -> None:
    counts = sync_system_roles(Role, RolePermission)
    assert counts["roles_created"] == 0
    assert {"sales.invoice.view", "sales.invoice.approve"} <= grants("organisation", "sales")
    assert "sales.invoice.void" not in grants("organisation", "sales")  # critical
    assert "sales.invoice.void" in grants("organisation", "owner")
    assert grants("practice", "reviewer") >= {"sales.invoice.view", "sales.invoice.approve"}
    assert "payroll.payrun.post" in grants("organisation", "payroll")
    assert "payroll.payrun.post" in grants("practice", "payroll_specialist")
    assert "payroll.payrun.post" not in grants("organisation", "sales")
    assert grants("organisation", "employee") == {
        "organisation.profile.view",
        "purchases.expenses.own",
        "accounting.time.own",
    }

    for key in ("sales.invoice.view", "sales.invoice.approve", "sales.invoice.void"):
        catalogue.unregister(key)
    counts = sync_system_roles(Role, RolePermission)
    assert counts["permissions_removed"] > 0
    assert not any(k.startswith("sales.invoice.") for k in grants("organisation", "owner"))


def test_sync_is_idempotent_and_restores_a_deleted_role() -> None:
    assert sync_system_roles(Role, RolePermission) == {
        "roles_created": 0,
        "permissions_added": 0,
        "permissions_removed": 0,
    }
    Role.objects.get(is_system=True, key="hr").delete()
    out = StringIO()
    call_command("sync_system_roles", stdout=out)
    assert "1 created" in out.getvalue()
    assert grants("organisation", "hr") == {
        "organisation.profile.view",
        "documents.file.view",
        "documents.capture.view",
        "purchases.expenses.own",
        "accounting.time.own",
        "hr.worker.view",
        "hr.worker.edit",
        "hr.leave.approve",
        "hr.documents.view",
        "hr.documents.edit",
        "hr.documents.generate",
        "hr.leave.view",
        "hr.leave.edit",
    }
