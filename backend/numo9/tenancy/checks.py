"""System check: every business model inherits OrgOwnedModel (A-01-T08).

A model in a business app (an installed app whose module starts with one of
``settings.TENANCY_BUSINESS_APP_PREFIXES``, default ``("numo9.",)``) that is not an
``OrgOwnedModel`` and is not on the platform allow-list fails ``manage.py check`` with
``tenancy.E001``. Without this rule a plain ``models.Model`` would bypass the organisation
scoping of ``OrgScopedManager`` and leak data between tenants.

Platform models — the tenants themselves and their users — are listed in ``PLATFORM_MODELS``.
Adding to the list is a reviewed change: the model must not hold one organisation's data.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from django.apps import AppConfig, apps
from django.conf import settings
from django.core import checks
from django.db import models

PLATFORM_MODELS: frozenset[str] = frozenset(
    {
        "accounts.User",
        # A person's known sign-in devices (A-02-T07): a hash per browser/system, no business data.
        "accounts.KnownDevice",
        "tenancy.Practice",
        # Usage metering (S-06-T07): the aggregator's position in the event stream (no tenant data).
        "metering.StreamOffset",
        # Demo templates (U-07-T05): which hidden template organisation serves a seed version.
        "demo.DemoTemplate",
        # Founding offer (U-08-T01): the platform counter and which organisation holds which slot
        # (a platform record about the organisation, no business data).
        "founding.AcquisitionAttribution",
        "founding.FoundingCounter",
        "founding.FoundingSlot",
        # Production monitoring (S-04-T12): Alertmanager incidents — platform records, no
        # organisation's data.
        "ops.Incident",
        # Backups (S-05-T09): runs reported by the backup jobs — platform records, no tenant data.
        "ops.BackupRun",
        "tenancy.PracticeMember",
        "tenancy.Organisation",
        "tenancy.OrganisationMember",
        "tenancy.PracticeAssignment",
        # Invitations name a practice or an organisation and the email of someone who is not a
        # member yet; they hold no organisation business data (A-02-T08).
        "tenancy.Invitation",
        # Roles (A-03-T02): system roles belong to no tenant; custom roles, their permissions and
        # assignments name an organisation or practice but hold none of its business data.
        # Approval limits are organisation records (rbac.ApprovalLimit is an OrgOwnedModel).
        "rbac.Role",
        "rbac.RolePermission",
        "rbac.RoleAssignment",
        # Product catalogue (U-01): products and feature keys are the same for every tenant.
        "catalogue.Product",
        # Companion-app registry (W-02-T03, ADR-0022): Numo9-owned apps and their manifest
        # versions — the same for every tenant; installations are OrgOwned.
        "companion_apps.CompanionApp",
        "companion_apps.AppVersion",
        # Free trial (U-05): the platform's trial settings (one row) and the registry of trials
        # started (normalised BN / owner email → organisation) that prevents a second trial.
        "entitlements.TrialConfig",
        "entitlements.TrialFunnelEvent",
        "entitlements.TrialRegistry",
        # Platform console (U-06): daily platform metrics (no organisation's data).
        "platform.PlatformMetricDaily",
        # Training library (T-03-T15): which training sessions a person has watched — the
        # person's own progress, no organisation's data.
        "training.TrainingWatch",
        # Go-live (T-05-T02): the platform's cut-over checklist steps — no tenant data.
        "golive.CutoverStep",
        # Impersonation (U-06-T08): a platform record about one organisation, never tenant data.
        "platform.ImpersonationSession",
        # Feature flags (U-06-T12): platform settings naming organisations/practices they apply to.
        "platform.FeatureFlag",
        # UAT sign-off sheet (T-02-T01): runs, rows and evidence of the client's acceptance test —
        # platform records about the delivery, no organisation data.
        "uat.UATRun",
        "uat.UATRow",
        "uat.UATEvidence",
        # CI results attached to UAT rows (T-02-T28): test names and outcomes, no tenant data.
        "uat.UATTestResult",
        "waffle.Switch",
        "waffle.Sample",
        "catalogue.FeatureKey",
        # Packages (U-02): packages for sale, their products, prices and promo codes (platform data;
        # promo redemptions are organisation records — packages.PromoRedemption is OrgOwned).
        "packages.Package",
        "packages.PackageProduct",
        "packages.PackagePrice",
        "packages.PromoCode",
        # CRA GIFI codes (C-01-T04): the published list, the same for every organisation.
        "ledger.GifiCode",
        # Currencies (R-01-T01): the ISO 4217 list and the published daily rates (Bank of
        # Canada), the same for every organisation; an organisation's own rates are OrgOwned.
        "currencies.Currency",
        "currencies.FeedRate",
        # Tax adjustment categories (K-07-T04): the T2 Schedule 1 lines, the same for everyone.
        "ledger.TaxAdjustmentCategory",
        # CRA per-kilometre allowance rates (E-04-T02): published rates, the same for everyone.
        "purchases.MileageRate",
        # CCA classes (I-01-T02): Schedule II of the Income Tax Regulations, effective-dated, the
        # same for everyone; an organisation's asset types and assets are OrgOwned.
        "assets.CCAClass",
        # Corporate tax rates (G-08-T02): federal and provincial rates and business limits,
        # effective-dated, the same for everyone; tax profiles and computations are OrgOwned.
        "corptax.CorporateTaxRate",
        # Client depreciation templates (I-04-T02): a method set (categories, rates, CCA class
        # numbers) of one organisation or one practice — a practice's belongs to no organisation,
        # so they can't be OrgOwned; no business records. Read and written only through
        # numo9.assets.templates, limited to the request's organisation and the practices serving
        # it (tests/test_assets_template_api.py).
        "assets.DepreciationTemplate",
        "assets.TemplateVersion",
        "assets.TemplateRow",
        # Engagement report templates (K-06-T03): Numo9's wording (no owner) and a practice's
        # versions of it (no organisation) — report wording, no business records; read and
        # written only through numo9.packs.templates, limited to Numo9's versions and the
        # practices serving the request's organisation (tests/test_packs_templates_api.py).
        "packs.EngagementTemplate",
        # Formula Registry (H-11-T02, ADR-0014): versioned equations of the platform, a practice or
        # an organisation — platform and practice versions belong to no organisation, so they
        # can't be OrgOwned; no business records. Read and written only through
        # numo9.formulas.services, limited to the request's organisation, the practices serving it
        # and the platform (tests/test_formulas_api.py).
        "formulas.Formula",
        # KPI definitions (H-13-T04): the platform's catalogue of management KPIs (formula key,
        # data-source bindings, unit, direction), the same for everyone; an organisation's
        # thresholds and cost-account mapping are OrgOwned (kpis.KpiThreshold, KpiCostAccount).
        "kpis.KpiDefinition",
        # Sheet templates (L-03-T02): working-paper layouts of Numo9, a practice or one
        # organisation — built-in and practice ones belong to no organisation, so they can't be
        # OrgOwned; no business records. Read and written only through numo9.sheets.templates,
        # limited to the request's organisation and the practices serving it.
        "sheets.SheetTemplate",
        "sheets.TemplateVersion",
        # Return form editions (G-04-T01): the CRA GST34 and Revenu Québec FPZ-500 line
        # definitions, effective-dated, the same for everyone; returns themselves are OrgOwned.
        "tax.ReturnForm",
        "tax.ReturnLine",
        # Organisation directory (V-01-T02): a derived, cross-organisation read model of directory
        # facts per practice × organisation (name, BN, province, package, status…), rebuilt from
        # the source records; read only through numo9.workspace.search, which limits it to the
        # organisations the user may access in that practice (tests/test_workspace_isolation.py).
        "workspace.OrgDirectorySummary",
        # Saved directory views (V-01-T08): one user's named filter/column/sort state in a practice;
        # names filter values, holds no organisation records.
        "workspace.SavedView",
        "workspace.DashboardLayout",
        # Email branding of a practice (A-07-T04): its name, logo address and colour in the emails
        # of its client organisations; no organisation data.
        "notifications.PracticeBranding",
        # Email suppression list (A-07-T08): an address the provider reported as bouncing or
        # complaining, not emailed for 30 days; an address, no organisation data.
        "notifications.EmailSuppression",
        # Stripe webhook events (U-04-T03): the event log as Stripe sent it, kept once per event
        # id; an event arrives before its organisation is known (filled once resolved).
        "billing.StripeEvent",
        # Practice groups of client organisations (V-02-T02): a practice's own tree and which
        # served organisations it files where; names, no organisation business data.
        "workspace.OrgGroup",
        "workspace.OrgGroupMembership",
        # Practice tags (V-02-T03): a practice's labels and which clients carry them.
        "workspace.Tag",
        "workspace.OrgTag",
        # Group staff (V-02-T04): which practice member works on which group, with a role.
        "workspace.GroupStaffAssignment",
        # Bulk actions (V-03-T02): a practice's jobs over its organisations, read through the
        # practice's API only.
        "bulk.BulkJob",
        "bulk.BulkJobRow",
        # Practice staff (V-05-T06): alerts about a practice's dormant members.
        "staff.DormantAlert",
        # Staff activity (V-05-T07): a person's daily audit-event counts, across organisations.
        "staff.StaffActivityDaily",
        # CRA payroll tables (N-12-T02): T4127 / RQ editions, effective-dated, the same for every
        # organisation; uploaded and activated by the Platform Owner (ADR-0015).
        "payroll.PayrollEdition",
        "payroll.FederalBracket",
        "payroll.ProvincialBracket",
        "payroll.ProvincialConstant",
        "payroll.StatutoryConstant",
        "payroll.ClaimCode",
        "payroll.MiscConstant",
        # T4 / T4A / RL-1 boxes and codes (N-03-T03): slip reference data, the same for every
        # organisation; pay item types are OrgOwned.
        "payroll.T4BoxCode",
        # Leave entitlement rules (M-03-T02): provincial / federal employment-standards minimums,
        # effective-dated, the same for every organisation; leave policies are OrgOwned.
        "leave.ProvincialLeaveRule",
        # Statutory holiday calendars (N-13-T02): per jurisdiction and year, the same for every
        # organisation (Platform Owner edits); an organisation's own days are OrgOwned.
        "holidays.StatHolidayCalendar",
        "holidays.StatHoliday",
        # Statutory holiday pay rules (N-13-T03): per jurisdiction, effective-dated, the same
        # for every organisation (Platform Owner edits).
        "holidays.StatPayRule",
        # ROE reference data (N-09-T02): Service Canada reason codes, pay-period lookback rules
        # and block 17/19 codes, the same for every organisation; ROEs themselves are OrgOwned.
        "roe.ROEReasonCode",
        "roe.ROEPayPeriodRule",
        "roe.ROEMoneyCode",
        # Worker-classification factor sets (N-11-T02): versioned CRA questionnaire, the same for
        # every organisation; assessments and determinations are OrgOwned.
        "people.ClassificationFactorSet",
        "people.Factor",
        "people.FactorQuestion",
        # Remittance rules (N-07-T03): CRA remitting periods and due dates per remitter type,
        # effective-dated, the same for every organisation; remitter profiles are OrgOwned.
        "remittances.RemittanceRule",
        # Deadline roll rules (O-04-T03): how each deadline type moves off a weekend or holiday,
        # the same for every organisation (Platform Owner edits, accountant confirms).
        "deadlines.DeadlineRule",
        # Nightly calendar regeneration runs (O-04-T10): durations and counts, no organisation's
        # data (the calendar_regen_seconds metric).
        "deadlines.RegenerationRun",
        # Website CMS (Q-03-T02): the public website's pages, revisions, blog posts, FAQ items and
        # media library — Numo9's own marketing content, no organisation's data.
        "website_cms.Page",
        "website_cms.PageLocale",
        "website_cms.PageRevision",
        "website_cms.BlogPost",
        "website_cms.FAQItem",
        "website_cms.MediaAsset",
        # Tax-payment provider accounts (P-06-T18): the Platform Owner's provider credentials,
        # encrypted, one per provider (ADR-0017 "credentials platform-level").
        "taxproviders.ProviderAccount",
        # Payment gateway accounts (P-01-T03, ADR-0017): the Stripe Connect account of one
        # organisation or one practice — a practice's belongs to no organisation, so they can't be
        # OrgOwned; no business records (status mirrored from Stripe and the account mapping). Read
        # and written only through numo9.payments services, resolved from the request's
        # organisation or practice (tests/test_payments_models.py).
        "payments.PaymentGatewayAccount",
        # Connect webhook events (P-01-T06): stored before the account is matched, a practice's
        # belong to no organisation — like billing.StripeEvent.
        "payments.ConnectEvent",
        # Developer sandboxes (W-01-T29): which demo organisation is a developer's API sandbox
        # (two ids and a date, read before any tenant context to allow test-mode keys).
        "public_api.ApiSandbox",
        # Lead capture (Q-02-T02): enquiries sent to Numo9 itself from the public website —
        # Numo9's own prospects, no organisation's data; only Platform owner roles read them.
        "leads.Lead",
        "leads.LeadRoutingRule",
        # Hypercare support (T-05H): tickets with their scrubbed text and technical context — a
        # platform record naming the reporter's organisation, no ledger or personal data of it.
        "support.SupportRequest",
        "support.DataAccessGrant",
        "support.IntegrityRun",
        "support.WarrantyAdjustment",
        # Native app (Y-01-T14): the devices a person signed in on — platform records about the
        # person (one app for all their organisations), no organisation's data.
        "mobile.MobileDevice",
        # The app's supported versions (Y-01-T15): one platform row, no organisation's data.
        "mobile.MobileReleasePolicy",
        # A person's app choices and the pushes sent to their devices (Y-01-T26): the device and
        # Expo's ticket; the text is cleared once sent.
        "mobile.MobilePreferences",
        "mobile.PushMessage",
    }
)

DEFAULT_BUSINESS_APP_PREFIXES: tuple[str, ...] = ("numo9.",)


def business_app_prefixes() -> tuple[str, ...]:
    return tuple(getattr(settings, "TENANCY_BUSINESS_APP_PREFIXES", DEFAULT_BUSINESS_APP_PREFIXES))


def models_violating_org_ownership(
    app_configs: Iterable[AppConfig], prefixes: Sequence[str]
) -> list[type[models.Model]]:
    """Concrete models of business apps that inherit neither OrgOwnedModel nor PracticeOwnedModel
    (a practice's own records, O-01-T02) and are not allow-listed."""
    from .models import OrgOwnedModel, PracticeOwnedModel

    violations: list[type[models.Model]] = []
    for app_config in app_configs:
        if not app_config.name.startswith(tuple(prefixes)):
            continue
        # get_models() skips abstract models and auto-created many-to-many tables.
        for model in app_config.get_models():
            if model._meta.proxy or model._meta.label in PLATFORM_MODELS:
                continue
            if not issubclass(model, (OrgOwnedModel, PracticeOwnedModel)):
                violations.append(model)
    return violations


def check_business_models_are_org_owned(
    app_configs: Sequence[AppConfig] | None = None, **kwargs: Any
) -> list[checks.CheckMessage]:
    configs = app_configs if app_configs is not None else apps.get_app_configs()
    return [
        checks.Error(
            f"{model._meta.label} is a business model but does not inherit OrgOwnedModel.",
            hint=(
                "Inherit numo9.tenancy.models.OrgOwnedModel so every row belongs to one "
                "organisation and queries are scoped. Only models that hold no organisation's "
                "data may be added to PLATFORM_MODELS in numo9/tenancy/checks.py."
            ),
            obj=model,
            id="tenancy.E001",
        )
        for model in models_violating_org_ownership(configs, business_app_prefixes())
    ]
