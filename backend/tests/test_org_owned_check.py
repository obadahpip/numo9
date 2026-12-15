"""A-01-T08 — system check tenancy.E001: every model in a business app inherits OrgOwnedModel,
except the allow-listed platform models."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from django.apps import apps
from django.core.management import call_command
from django.db import models
from django.test.utils import isolate_apps

from numo9.tenancy.checks import (
    PLATFORM_MODELS,
    check_business_models_are_org_owned,
    models_violating_org_ownership,
)
from numo9.tenancy.models import OrgOwnedModel, PracticeOwnedModel

BACKEND_DIR = Path(__file__).resolve().parent.parent


def test_current_project_passes() -> None:
    assert check_business_models_are_org_owned() == []
    call_command("check")  # raises SystemCheckError on any error


def test_platform_allow_list_is_exactly_the_tenancy_and_user_models() -> None:
    assert (
        frozenset(
            {
                "accounts.User",
                # Known sign-in devices (A-02-T07): reviewed — a hash per browser/system.
                "accounts.KnownDevice",
                "tenancy.Practice",
                # Usage metering (S-06-T07): reviewed — the aggregator's stream position.
                "metering.StreamOffset",
                # Demo templates (U-07-T05): reviewed — which template serves a seed version.
                "demo.DemoTemplate",
                # Founding offer (U-08-T01): reviewed — the counter and slot holders.
                "founding.FoundingCounter",
                "founding.FoundingSlot",
                # Acquisition attribution (U-08-T07): reviewed — one row per new org/practice.
                "founding.AcquisitionAttribution",
                # Monitoring (S-04-T12): reviewed — Alertmanager incidents, platform only.
                "ops.Incident",
                # Backups (S-05-T09): reviewed — backup job runs, platform only.
                "ops.BackupRun",
                "tenancy.PracticeMember",
                "tenancy.Organisation",
                "tenancy.OrganisationMember",
                "tenancy.PracticeAssignment",
                "tenancy.Invitation",
                # Roles (A-03-T02): reviewed — no organisation business data.
                "rbac.Role",
                "rbac.RolePermission",
                "rbac.RoleAssignment",
                # Product catalogue (U-01-T02/T03): reviewed — the same for every tenant.
                "catalogue.Product",
                "catalogue.FeatureKey",
                # Free trial (U-05-T01/T02): reviewed — platform settings and the trial registry.
                "entitlements.TrialConfig",
                "entitlements.TrialRegistry",
                # Trial funnel (U-05-T13): reviewed — platform metrics, never shown to tenants.
                "entitlements.TrialFunnelEvent",
                # Platform console (U-06-T05): reviewed — daily platform-wide metrics.
                "platform.PlatformMetricDaily",
                # Training library (T-03-T15): reviewed — a person's own watched ticks.
                "training.TrainingWatch",
                # Go-live (T-05-T02): reviewed — the cut-over checklist steps.
                "golive.CutoverStep",
                # Impersonation (U-06-T08): reviewed — staff sessions, read by the platform only.
                "platform.ImpersonationSession",
                # Feature flags (U-06-T12): reviewed — platform switches, no tenant data.
                "platform.FeatureFlag",
                # UAT sign-off sheet (T-02-T01): reviewed — the acceptance test's runs, rows and
                # evidence, no organisation data.
                "uat.UATRun",
                "uat.UATRow",
                "uat.UATEvidence",
                # UAT CI results (T-02-T28): reviewed — test names and outcomes only.
                "uat.UATTestResult",
                # CCA classes (I-01-T02): reviewed — CRA Schedule II rates, the same for everyone.
                "assets.CCAClass",
                # Depreciation templates (I-04-T02): reviewed — a method set of an organisation
                # or a practice (categories, rates, CCA class numbers), no business records.
                "assets.DepreciationTemplate",
                "assets.TemplateVersion",
                "assets.TemplateRow",
                # Formula Registry (H-11-T02): reviewed — equations of the platform, a practice
                # or an organisation, no business records.
                "formulas.Formula",
                # Engagement report templates (K-06-T03): reviewed — Numo9's wording and a
                # practice's versions of it, no organisation records.
                "packs.EngagementTemplate",
                # KPI definitions (H-13-T04): reviewed — platform KPI formulas and bindings;
                # thresholds and cost accounts are OrgOwned.
                "kpis.KpiDefinition",
                # Sheet templates (L-03-T02): reviewed — built-in, practice or organisation
                # working-paper templates and their published versions, no business records.
                "sheets.SheetTemplate",
                "sheets.TemplateVersion",
                # Corporate tax rates (G-08-T02): reviewed — published federal / provincial rates
                # and business limits, the same for every organisation.
                "corptax.CorporateTaxRate",
                # Return form editions (G-04-T01): reviewed — GST34 / FPZ-500 line definitions.
                "tax.ReturnForm",
                "tax.ReturnLine",
                "waffle.Switch",
                "waffle.Sample",
                # Packages (U-02-T02, T03, T06): reviewed — packages, prices, promo codes.
                "packages.Package",
                "packages.PackageProduct",
                "packages.PackagePrice",
                "packages.PromoCode",
                # CRA GIFI list (C-01-T04): reviewed — published codes, the same for every tenant.
                "ledger.GifiCode",
                # T2 Schedule 1 categories (K-07-T04): reviewed — published lines, the same for
                # every tenant.
                "ledger.TaxAdjustmentCategory",
                # CRA per-kilometre rates (E-04-T02): reviewed — published rates (the allow-list
                # had it; this test hadn't been updated).
                "purchases.MileageRate",
                # Organisation directory (V-01-T02): reviewed — derived read model of directory
                # facts, read only through workspace.search's access scope.
                "workspace.OrgDirectorySummary",
                # Saved directory views (V-01-T08): reviewed — a user's filter state, no records.
                "workspace.SavedView",
                # Practice home layout (V-04-T09): reviewed — widget order per user and practice.
                "workspace.DashboardLayout",
                # Practice email branding (A-07-T04): reviewed — name, logo address, colour.
                "notifications.PracticeBranding",
                # Email suppression list (A-07-T08): reviewed — an address and a reason.
                "notifications.EmailSuppression",
                # Stripe webhook events (U-04-T03): reviewed — Stripe's event log, idempotency.
                "billing.StripeEvent",
                # Practice groups (V-02-T02): reviewed — a practice's tree and its filing.
                "workspace.OrgGroup",
                "workspace.OrgGroupMembership",
                # Practice tags (V-02-T03): reviewed — labels and which clients carry them.
                "workspace.Tag",
                "workspace.OrgTag",
                # Group staff (V-02-T04): reviewed — practice member, group, role.
                "workspace.GroupStaffAssignment",
                # Bulk actions (V-03-T02): reviewed — practice jobs, one row per organisation.
                "bulk.BulkJob",
                "bulk.BulkJobRow",
                # Practice staff (V-05-T06): reviewed — practice-level alert log.
                "staff.DormantAlert",
                # Staff activity (V-05-T07): reviewed — per-user counts, no tenant data.
                "staff.StaffActivityDaily",
                # Currencies (R-01-T01): reviewed — the ISO 4217 list and the published feed
                # rates, the same for every tenant (an organisation's own rates are OrgOwned).
                "currencies.Currency",
                "currencies.FeedRate",
                # CRA payroll tables (N-12-T02): reviewed — T4127 / RQ editions, the same for
                # every organisation.
                "payroll.PayrollEdition",
                "payroll.FederalBracket",
                "payroll.ProvincialBracket",
                "payroll.ProvincialConstant",
                "payroll.StatutoryConstant",
                "payroll.ClaimCode",
                "payroll.MiscConstant",
                # Slip boxes and codes (N-03-T03): reviewed — T4 / T4A / RL-1 reference data,
                # the same for every organisation.
                "payroll.T4BoxCode",
                # Leave rules (M-03-T02): reviewed — employment-standards minimums per
                # jurisdiction, the same for every organisation.
                "leave.ProvincialLeaveRule",
                # Statutory holiday calendars (N-13-T02): reviewed — per jurisdiction and year,
                # the same for every organisation.
                "holidays.StatHolidayCalendar",
                "holidays.StatHoliday",
                # Stat-pay rules (N-13-T03): reviewed — employment-standards formulas per
                # jurisdiction, the same for every organisation.
                "holidays.StatPayRule",
                # ROE reference data (N-09-T02): reviewed — Service Canada codes and
                # lookback rules, the same for every organisation.
                "roe.ROEReasonCode",
                "roe.ROEPayPeriodRule",
                "roe.ROEMoneyCode",
                # Classification factor sets (N-11-T02): reviewed — the versioned CRA
                # questionnaire, the same for every organisation.
                "people.ClassificationFactorSet",
                "people.Factor",
                "people.FactorQuestion",
                # Remittance rules (N-07-T03): reviewed — CRA periods and due dates per remitter
                # type, the same for every organisation.
                "remittances.RemittanceRule",
                # Deadline roll rules (O-04-T03): reviewed — the weekend / holiday roll of each
                # deadline type, the same for every organisation.
                "deadlines.DeadlineRule",
                # Calendar regeneration runs (O-04-T10): reviewed — durations and counts only.
                "deadlines.RegenerationRun",
                # Website CMS (Q-03-T02): reviewed — Numo9's marketing pages, revisions, blog,
                # FAQ and media library, no organisation data.
                "website_cms.Page",
                "website_cms.PageLocale",
                "website_cms.PageRevision",
                "website_cms.BlogPost",
                "website_cms.FAQItem",
                "website_cms.MediaAsset",
                # Tax-payment provider accounts (P-06-T18): reviewed — the Platform Owner's
                # encrypted provider credentials, no organisation data.
                "taxproviders.ProviderAccount",
                # Payment gateway accounts (P-01-T03): reviewed — the Stripe Connect account of
                # an organisation or a practice, no business records.
                "payments.PaymentGatewayAccount",
                # Connect webhook events (P-01-T06): reviewed — like billing.StripeEvent.
                "payments.ConnectEvent",
                # Developer sandboxes (W-01-T29): reviewed — which demo organisation is whose
                # API sandbox (two ids and a date).
                "public_api.ApiSandbox",
                # Lead capture (Q-02-T02): reviewed — website enquiries sent to Numo9 itself, no
                # organisation data.
                "leads.Lead",
                "leads.LeadRoutingRule",
                # Companion-app registry (W-02, ADR-0022): reviewed — Numo9-owned app records and
                # their approved versions (manifests), no organisation data.
                "companion_apps.CompanionApp",
                "companion_apps.AppVersion",
                # Hypercare support (T-05H): reviewed — tickets (scrubbed text, technical
                # context) naming the reporter's organisation, no ledger or personal data.
                "support.SupportRequest",
                "support.DataAccessGrant",
                "support.IntegrityRun",
                "support.WarrantyAdjustment",
            }
        )
        == PLATFORM_MODELS
    )
    for label in PLATFORM_MODELS:
        assert apps.get_model(label) is not None  # no stale entries


def test_project_business_models_are_org_owned() -> None:
    checked = [
        model
        for config in apps.get_app_configs()
        if config.name.startswith(("numo9.", "tests."))
        for model in config.get_models()
        if model._meta.label not in PLATFORM_MODELS
    ]
    assert checked  # the test app's Widget/Gadget are covered
    # A practice's own records (O-01-T02) are tenant-owned too: PracticeOwnedModel.
    assert all(issubclass(model, (OrgOwnedModel, PracticeOwnedModel)) for model in checked)


def test_plain_model_is_reported_and_org_owned_or_abstract_or_proxy_are_not() -> None:
    with isolate_apps("tests.testapp") as isolated:

        class Plain(models.Model):  # noqa: DJ008
            class Meta:
                app_label = "testapp"

        class Owned(OrgOwnedModel):
            class Meta:
                app_label = "testapp"

        class AbstractBase(models.Model):
            class Meta:
                app_label = "testapp"
                abstract = True

        class OwnedProxy(Owned):
            class Meta:
                app_label = "testapp"
                proxy = True

        assert isolated is not None
        config = isolated.get_app_config("testapp")
        found = models_violating_org_ownership([config], ["tests."])
        assert [model.__name__ for model in found] == ["Plain"]
        assert models_violating_org_ownership([config], ["numo9."]) == []  # not a business app


def test_adding_a_plain_model_fails_manage_py_check() -> None:
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "tests.settings_plain_model"}
    result = subprocess.run(
        [sys.executable, "manage.py", "check"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode != 0
    assert "tenancy.E001" in result.stderr
    assert "plain_model_app.Invoice" in result.stderr
