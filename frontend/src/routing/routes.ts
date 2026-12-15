/**
 * Route registry (S-01-T14): the canonical organisation-app URLs that exist today and the
 * legacy-style aliases that redirect to them. Later deliverables add their modules here so the
 * redirect map, the 404 page search and the `gap-02` crawler stay in step with the real routes.
 *
 * URL scheme (Phase 0 information architecture): `/o/:org/<module>`, e.g. `/o/acme/home`.
 */
import { CORE, type FeatureDeclaration } from "@/catalogue/features";
import { defineMessages, type MessageDescriptor } from "@/i18n";

/** Organisation slug: lowercase letters, digits and inner hyphens, 1–63 characters. */
export const ORG_SLUG = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

/** Cookie holding the last organisation the user opened (written by the org switcher, A-10/V-01). */
export const CURRENT_ORG_COOKIE = "numo9_org";

const labels = defineMessages({
  home: {
    id: "routes.home",
    defaultMessage: "Home",
    description: "Module name: organisation home",
  },
  contacts: { id: "routes.contacts", defaultMessage: "Contacts", description: "Module name" },
  chartOfAccounts: {
    id: "routes.chartOfAccounts",
    defaultMessage: "Chart of accounts",
    description: "Module name (Accounting)",
  },
  journals: {
    id: "routes.journals",
    defaultMessage: "Journals",
    description: "Module name (Accounting)",
  },
  moveToNumo9: {
    id: "routes.moveToNumo9",
    defaultMessage: "Move to Numo9",
    description: "Module name (Settings › Data, the Xero importer, T-01)",
  },
  conversion: {
    id: "routes.conversion",
    defaultMessage: "Conversion balances",
    description: "Module name (Accounting, C-05)",
  },
  assurance: {
    id: "routes.assurance",
    defaultMessage: "Assurance",
    description: "Module name (Accounting, K-09: exceptions engine)",
  },
  documents: { id: "routes.documents", defaultMessage: "Documents", description: "Module name" },
  banking: { id: "routes.banking", defaultMessage: "Banking", description: "Module name" },
  reports: { id: "routes.reports", defaultMessage: "Reports", description: "Module name (K-01)" },
  bills: { id: "routes.bills", defaultMessage: "Bills", description: "Module name (E-02)" },
  capture: {
    id: "routes.capture",
    defaultMessage: "Capture inbox",
    description: "Module name (E-05): receipts and bills read from documents, to review",
  },
  sales: {
    id: "routes.sales",
    defaultMessage: "Sales overview",
    description: "Module name (D-09-T07): the sales overview",
  },
  purchases: {
    id: "routes.purchases",
    defaultMessage: "Purchases overview",
    description: "Module name (E-02-T15): the purchases overview",
  },
  purchaseOrders: {
    id: "routes.purchaseOrders",
    defaultMessage: "Purchase orders",
    description: "Module name (E-01)",
  },
  items: {
    id: "routes.items",
    defaultMessage: "Items",
    description: "Module name (H-01): the items catalog",
  },
  budgets: {
    id: "routes.budgets",
    defaultMessage: "Budgets",
    description: "Module name (K-04): budgets and the budget grid",
  },
  sheets: {
    id: "routes.sheets",
    defaultMessage: "Sheets",
    description: "Module name (L-01): working papers — spreadsheets inside the organisation",
  },
  departments: {
    id: "routes.departments",
    defaultMessage: "Departments & positions",
    description: "Module name (M-02): the department tree and positions",
  },
  orgChart: {
    id: "routes.orgChart",
    defaultMessage: "Org chart",
    description: "Module name (M-02): the reporting tree",
  },
  hrDocuments: {
    id: "routes.hrDocuments",
    defaultMessage: "HR documents",
    description: "Module name (M-05): HR letter templates and letters",
  },
  leave: {
    id: "routes.leave",
    defaultMessage: "Leave",
    description: "Module name (M-03): the leave calendar",
  },
  leaveApprovals: {
    id: "routes.leaveApprovals",
    defaultMessage: "Leave approvals",
    description: "Module name (M-03): the leave approval inbox",
  },
  policies: {
    id: "routes.policies",
    defaultMessage: "Policies",
    description: "Module name (M-05): HR policy library with acknowledgements",
  },
  selfService: {
    id: "routes.selfService",
    defaultMessage: "My self-service",
    description: "Module name (M-06): the employee's own pay, time off, claims, time and profile",
  },
  employees: {
    id: "routes.employees",
    defaultMessage: "Employees",
    description: "Module name (M-01): People — employees and contractors",
  },
  projects: {
    id: "routes.projects",
    defaultMessage: "Projects",
    description: "Module name (J-01): projects and their profitability",
  },
  timesheets: {
    id: "routes.timesheets",
    defaultMessage: "Timesheet",
    description: "Module name (J-02): the weekly timesheet",
  },
  timeApprovals: {
    id: "routes.timeApprovals",
    defaultMessage: "Time approvals",
    description: "Module name (J-02): the time approval inbox",
  },
  priceLists: {
    id: "routes.priceLists",
    defaultMessage: "Price lists",
    description: "Module name (H-01): price lists",
  },
  units: {
    id: "routes.units",
    defaultMessage: "Units of measure",
    description: "Module name (H-02): the unit catalogue",
  },
  locations: {
    id: "routes.locations",
    defaultMessage: "Locations",
    description: "Module name (H-03): stock locations",
  },
  stockOnHand: {
    id: "routes.stockOnHand",
    defaultMessage: "Stock on hand",
    description: "Module name (H-03): the on-hand pivot",
  },
  stockAdjustments: {
    id: "routes.stockAdjustments",
    defaultMessage: "Stock adjustments",
    description: "Module name (H-04): stock adjustments",
  },
  stockTransfers: {
    id: "routes.stockTransfers",
    defaultMessage: "Stock transfers",
    description: "Module name (H-04): stock transfers",
  },
  stockMovements: {
    id: "routes.stockMovements",
    defaultMessage: "Stock movements",
    description: "Module name (H-04): the movement list",
  },
  traceability: {
    id: "routes.traceability",
    defaultMessage: "Traceability",
    description: "Route label (H-06): batch / serial traceability report",
  },
  bestSellers: {
    id: "routes.bestSellers",
    defaultMessage: "Best sellers",
    description: "Inventory analytics: items ranked by quantity, revenue and margin (H-09)",
  },
  movementCover: {
    id: "routes.movementCover",
    defaultMessage: "Movement & cover",
    description: "Inventory analytics: velocity, days of cover, slow and dead stock (H-10)",
  },
  eoqParameters: {
    id: "routes.eoqParameters",
    defaultMessage: "EOQ parameters",
    description: "Route label (H-11): economic order quantity inputs per item",
  },
  kpiDashboard: {
    id: "routes.kpiDashboard",
    defaultMessage: "Management KPIs",
    description: "Reports: management-accounting KPI dashboard (H-13)",
  },
  kpiCostAccounts: {
    id: "routes.kpiCostAccounts",
    defaultMessage: "Cost accounts for KPIs",
    description: "Reports: which accounts are fixed and variable costs for the KPIs (H-13)",
  },
  marginsPricing: {
    id: "routes.marginsPricing",
    defaultMessage: "Margins & pricing",
    description: "Inventory analytics: contribution margin and the waterfall (H-12)",
  },
  priceScenarios: {
    id: "routes.priceScenarios",
    defaultMessage: "Price scenarios",
    description: "Inventory pricing: what-if price changes, compare and apply (H-12)",
  },
  reorderSuggestions: {
    id: "routes.reorderSuggestions",
    defaultMessage: "Reorder suggestions",
    description: "Route label (H-07): reorder suggestions and draft POs",
  },
  stockTakes: {
    id: "routes.stockTakes",
    defaultMessage: "Stock takes",
    description: "Route label (H-07): stock counts",
  },
  inventorySettings: {
    id: "routes.inventorySettings",
    defaultMessage: "Inventory settings",
    description: "Route label: inventory settings (costing)",
  },
  fixedAssets: {
    id: "routes.fixedAssets",
    defaultMessage: "Fixed assets",
    description: "Module name (I-01): the fixed-asset register (Accounting)",
  },
  depreciationRuns: {
    id: "routes.depreciationRuns",
    defaultMessage: "Depreciation runs",
    description: "Module name (Fixed assets, I-02): run, post and roll back depreciation",
  },
  depreciationTemplates: {
    id: "routes.depreciationTemplates",
    defaultMessage: "Depreciation templates",
    description: "Module name (Fixed assets, I-04): the client's depreciation template versions",
  },
  ccaSchedule: {
    id: "routes.ccaSchedule",
    defaultMessage: "CCA schedule",
    description: "Module name (Tax, I-03): the capital cost allowance schedule and claim",
  },
  gifiMapping: {
    id: "routes.gifiMapping",
    defaultMessage: "GIFI mapping and T2 export",
    description:
      "Module name (Tax, G-07): map accounts to GIFI codes and export Schedules 100/125/141",
  },
  corporateTax: {
    id: "routes.corporateTax",
    defaultMessage: "Corporate tax",
    description: "Module name (Tax, G-08): the corporate income tax computation from the tax book",
  },
  taxPayments: {
    id: "routes.taxPayments",
    defaultMessage: "Tax payments",
    description:
      "Module name (Tax, G-09): pay or record GST/HST, QST, payroll remittances and corporate tax",
  },
  assetContinuity: {
    id: "routes.assetContinuity",
    defaultMessage: "Fixed asset continuity",
    description: "Module name (Fixed assets, I-02): the continuity report",
  },
  loans: {
    id: "routes.loans",
    defaultMessage: "Loans",
    description: "Module name (FN-01): the loan register (Finance)",
  },
  creditTerms: {
    id: "routes.creditTerms",
    defaultMessage: "Credit terms & interest",
    description:
      "Route label (FN-04): discounts captured / missed, interest charged / received, interest run",
  },
  financeSettings: {
    id: "routes.financeSettings",
    defaultMessage: "Finance settings",
    description: "Route label (FN-04): Finance settings (credit terms accounts)",
  },
  payRuns: {
    id: "routes.payRuns",
    defaultMessage: "Pay runs",
    description: "Route label (N-02-T19): Payroll — the pay runs list and wizard",
  },
  payrollSettings: {
    id: "routes.payrollSettings",
    defaultMessage: "Payroll settings",
    description: "Route label (N-01): Payroll settings (constants in use)",
  },
  yearEnd: {
    id: "routes.yearEnd",
    defaultMessage: "Year-end slips",
    description: "Route label (N-08): T4 / T4A / T5 slips, XML returns, RL-1 (year-end hub)",
  },
  t5Worksheet: {
    id: "routes.t5Worksheet",
    defaultMessage: "T5 worksheet",
    description: "Route label (N-08): dividends and interest paid, recipients (year-end)",
  },
  payrollRemittances: {
    id: "routes.payrollRemittances",
    defaultMessage: "Remittances",
    description: "Route label (N-07): source-deduction remittances to the CRA",
  },
  payrollRegister: {
    id: "routes.payrollRegister",
    defaultMessage: "Payroll register",
    description: "Route label (N-05): employees × pay items per run, tied to the payroll journal",
  },
  payrollRoe: {
    id: "routes.payrollRoe",
    defaultMessage: "Records of Employment",
    description: "Route label (N-09): Record of Employment data for ROE Web",
  },
  settingsGeneral: {
    id: "routes.settingsGeneral",
    defaultMessage: "Settings: General",
    description: "Settings section: organisation details",
  },
  settingsRegistrations: {
    id: "routes.settingsRegistrations",
    defaultMessage: "Settings: Tax registrations",
    description: "Settings section: BN, GST/HST, QST registrations",
  },
  settingsTaxCodes: {
    id: "routes.settingsTaxCodes",
    defaultMessage: "Settings: Tax codes",
    description: "Settings section: GST/HST, QST and PST codes and rates (G-01)",
  },
  settingsFormulas: {
    id: "routes.settingsFormulas",
    defaultMessage: "Settings: Formula Registry",
    description:
      "Settings section: versioned formulas (EOQ, safety stock…) and their approval (H-11)",
  },
  settingsPaymentTerms: {
    id: "routes.settingsPaymentTerms",
    defaultMessage: "Settings: Payment terms",
    description: "Settings section: the payment terms master and its editor (B-01, FN-04)",
  },
  settingsTaxPaymentRoute: {
    id: "routes.settingsTaxPaymentRoute",
    defaultMessage: "Settings: Tax payment route",
    description:
      "Settings section: how tax payments are sent — provider, bank file or assisted (P-06)",
  },
  settingsCurrencies: {
    id: "routes.settingsCurrencies",
    defaultMessage: "Settings: Currencies",
    description: "Settings section",
  },
  settingsLockDates: {
    id: "routes.settingsLockDates",
    defaultMessage: "Settings: Lock dates",
    description: "Settings section",
  },
  settingsUsersRoles: {
    id: "routes.settingsUsersRoles",
    defaultMessage: "Settings: Users and roles",
    description: "Settings section",
  },
  settingsEmailDomain: {
    id: "routes.settingsEmailDomain",
    defaultMessage: "Settings: Email domain",
    description: "Settings section",
  },
  settingsDevelopers: {
    id: "routes.settingsDevelopers",
    defaultMessage: "Settings: Developers",
    description: "Settings section (W-01-T28: API keys, OAuth apps, webhooks, request log)",
  },
  settingsApps: {
    id: "routes.settingsApps",
    defaultMessage: "Settings: Numo9 apps",
    description:
      "Settings section (W-02-T19: Numo9's own companion apps — install, uninstall, activity)",
  },
  settingsNotifications: {
    id: "routes.settingsNotifications",
    defaultMessage: "Settings: Notifications",
    description: "Settings section",
  },
  settingsSubscription: {
    id: "routes.settingsSubscription",
    defaultMessage: "Settings: Subscription",
    description: "Settings section",
  },
  settingsPayments: {
    id: "routes.settingsPayments",
    defaultMessage: "Settings: Online payments",
    description: "Settings section (P-01): Stripe connection, methods, accounts",
  },
  settingsNumbering: {
    id: "routes.settingsNumbering",
    defaultMessage: "Settings: Numbering",
    description: "Settings section",
  },
  settingsCustomFields: {
    id: "routes.settingsCustomFields",
    defaultMessage: "Settings: Custom fields",
    description: "Settings section",
  },
  settingsDocumentTemplates: {
    id: "routes.settingsDocumentTemplates",
    defaultMessage: "Settings: Document templates",
    description: "Settings section: invoice and statement templates, EN/FR preview (X-02-T45)",
  },
  settingsAuditLog: {
    id: "routes.settingsAuditLog",
    defaultMessage: "Settings: Audit log",
    description: "Settings section",
  },
  settingsPackageFeatures: {
    id: "routes.settingsPackageFeatures",
    defaultMessage: "Settings: Package and features",
    description: "Settings section: what each package includes (feature matrix)",
  },
});

const sectionLabels = defineMessages({
  settings: {
    id: "settings.nav.settings",
    defaultMessage: "Settings",
    description: "Settings navigation heading and breadcrumb (organisation settings)",
  },
  general: {
    id: "settings.nav.general",
    defaultMessage: "General",
    description: "Settings section",
  },
  registrations: {
    id: "settings.nav.registrations",
    defaultMessage: "Tax registrations",
    description: "Settings section: BN, GST/HST, QST registrations",
  },
  taxCodes: {
    id: "settings.nav.taxCodes",
    defaultMessage: "Tax codes",
    description: "Settings section: GST/HST, QST and PST codes and rates",
  },
  formulas: {
    id: "settings.nav.formulas",
    defaultMessage: "Formula Registry",
    description: "Settings section: versioned formulas and their approval (H-11)",
  },
  paymentTerms: {
    id: "settings.nav.paymentTerms",
    defaultMessage: "Payment terms",
    description: "Settings section: due dates, early-payment discounts and late interest",
  },
  taxPaymentRoute: {
    id: "settings.nav.taxPaymentRoute",
    defaultMessage: "Tax payment route",
    description: "Settings section: how tax payments are sent (provider, bank file or assisted)",
  },
  currencies: {
    id: "settings.nav.currencies",
    defaultMessage: "Currencies",
    description: "Settings section",
  },
  lockDates: {
    id: "settings.nav.lockDates",
    defaultMessage: "Lock dates",
    description: "Settings section",
  },
  usersRoles: {
    id: "settings.nav.usersRoles",
    defaultMessage: "Users and roles",
    description: "Settings section",
  },
  emailDomain: {
    id: "settings.nav.emailDomain",
    defaultMessage: "Email domain",
    description: "Settings section",
  },
  developers: {
    id: "settings.nav.developers",
    defaultMessage: "Developers",
    description: "Settings section",
  },
  apps: {
    id: "settings.nav.apps",
    defaultMessage: "Numo9 apps",
    description: "Settings section",
  },
  notifications: {
    id: "settings.nav.notifications",
    defaultMessage: "Notifications",
    description: "Settings section: the person's own notification choices",
  },
  subscription: {
    id: "settings.nav.subscription",
    defaultMessage: "Subscription",
    description: "Settings section",
  },
  payments: {
    id: "settings.nav.payments",
    defaultMessage: "Online payments",
    description: "Settings section (P-01)",
  },
  numbering: {
    id: "settings.nav.numbering",
    defaultMessage: "Numbering",
    description: "Settings section: document number patterns",
  },
  customFields: {
    id: "settings.nav.customFields",
    defaultMessage: "Custom fields",
    description: "Settings section",
  },
  documentTemplates: {
    id: "settings.nav.documentTemplates",
    defaultMessage: "Document templates",
    description: "Settings section: invoice and statement templates, EN/FR preview",
  },
  auditLog: {
    id: "settings.nav.auditLog",
    defaultMessage: "Audit log",
    description: "Settings section",
  },
  packageFeatures: {
    id: "settings.nav.packageFeatures",
    defaultMessage: "Package and features",
    description: "Settings section: what each package includes (feature matrix)",
  },
});

/** Heading of the settings navigation and middle breadcrumb of every settings page. */
export const SETTINGS_LABEL = sectionLabels.settings;

/** Path prefix of the organisation settings sections. */
export const SETTINGS_PREFIX = "settings/";

export interface OrgModule {
  /** Path below `/o/:org/`, lowercase, no leading or trailing slash. */
  path: string;
  label: MessageDescriptor;
  /**
   * Legacy-style paths (lowercase, no leading slash) that land on this module: Numo9 short
   * forms, common words and the Xero URLs Profitex staff have bookmarked (teardown §0–§6).
   */
  aliases: readonly string[];
  /**
   * Feature key the module needs (`accounting.journals.read`), or `CORE` when every organisation
   * has it — the entitlement engine (U-03) gates the route from this; eslint
   * `numo9/route-feature` requires it on every entry (U-01-T08).
   */
  feature: FeatureDeclaration;
  /**
   * Settings sections (`settings/…`) only: the section's name in the settings navigation and the
   * breadcrumb ("Lock dates"), where `label` is the full name ("Settings: Lock dates").
   */
  sectionLabel?: MessageDescriptor;
  /**
   * Modules only: the settings section that configures this module — the module's gear links
   * there (A-05-T10, gap-03: never one generic settings page for every module).
   */
  settings?: string;
}

export const ORG_MODULES: readonly OrgModule[] = [
  {
    path: "home",
    feature: CORE,
    label: labels.home,
    aliases: [
      "homepage",
      "dashboard",
      "overview",
      "start",
      "app",
      "index",
      "index.html",
      "default.aspx",
      "home.aspx",
      "dashboard.aspx",
    ],
  },
  {
    path: "contacts",
    feature: "accounting.contacts.read",
    label: labels.contacts,
    settings: "settings/custom-fields",
    aliases: [
      "contact",
      "customers",
      "suppliers",
      "contacts/all",
      "contacts/customers",
      "contacts/suppliers",
    ],
  },
  {
    path: "accounting/chart-of-accounts",
    feature: "accounting.chart_of_accounts.read",
    label: labels.chartOfAccounts,
    settings: "settings/general",
    aliases: [
      "accounting",
      "accounts",
      "chart-of-accounts",
      "chartofaccounts",
      "coa",
      "generalledger/chartofaccounts.aspx",
    ],
  },
  {
    path: "accounting/journals",
    feature: "accounting.journals.read",
    label: labels.journals,
    settings: "settings/lock-dates",
    aliases: ["journals", "journal", "manual-journals", "journal/search.aspx"],
  },
  {
    path: "accounting/conversion",
    feature: "accounting.conversion_balances.read",
    label: labels.conversion,
    settings: "settings/lock-dates",
    aliases: [
      "conversion",
      "conversion-balances",
      "opening-balances",
      "setup/welcome/editconversionbalances.aspx",
    ],
  },
  {
    // K-09-T24: the exceptions engine — findings, rule settings, activity.
    path: "accounting/assurance",
    feature: "accounting.assurance.read",
    label: labels.assurance,
    aliases: ["assurance", "exceptions", "gl-exceptions"],
  },
  {
    // I-01-T16: the fixed-asset register — usable immediately (gap #34: Xero's /FixedAssets is a
    // hard 404 and the module sits behind a start-date wall). Legacy-style URLs redirect here.
    path: "accounting/fixed-assets",
    feature: "accounting.fixed_assets.read",
    label: labels.fixedAssets,
    aliases: [
      "fixed-assets",
      "fixedassets",
      "fixed-asset",
      "assets",
      "asset-register",
      "fixedassets/register",
      "fixed-assets/register",
      "fixedassets/default.aspx",
    ],
  },
  {
    // K-04-T06: budgets by account and project per month (Accounting product).
    path: "accounting/budgets",
    feature: "accounting.budgets.read",
    label: labels.budgets,
    aliases: ["budgets", "budget", "budget-manager", "budgets/list", "reports/budgetmanager"],
  },
  {
    // M-01: People — the worker master (employees and contractors), part of Payroll.
    path: "people/employees",
    feature: "payroll.hr_core.read",
    label: labels.employees,
    aliases: ["people", "employees", "employee", "staff-list", "workers", "contractors"],
  },
  {
    // M-02: People — departments, positions (tree editor).
    path: "people/departments",
    feature: "payroll.hr_core.read",
    label: labels.departments,
    aliases: ["departments", "positions", "cost-centres"],
  },
  {
    // M-02: People — the org chart (reporting lines on a date).
    path: "people/org-chart",
    feature: "payroll.hr_core.read",
    label: labels.orgChart,
    aliases: ["org-chart", "orgchart", "organisation-chart", "organization-chart"],
  },
  {
    // M-05: People — HR letter templates (editor with merge fields and live preview).
    path: "people/hr-documents",
    feature: "payroll.hr_documents.read",
    label: labels.hrDocuments,
    aliases: ["hr-documents", "hr-letters", "letters", "letter-templates"],
  },
  {
    // M-03: People — the leave calendar (month / team views).
    path: "people/leave",
    feature: "payroll.hr_leave.read",
    label: labels.leave,
    aliases: ["leave", "leave-calendar", "absences"],
  },
  {
    // M-03: People — the leave approval inbox (bulk approve / reject).
    path: "people/leave/approvals",
    feature: "payroll.hr_leave.read",
    label: labels.leaveApprovals,
    aliases: ["leave-approvals", "leave/approvals", "leave-requests"],
  },
  {
    // M-06: employee self-service — the signed-in person's own records only (/api/v1/o/:org/me).
    path: "me",
    feature: "payroll.hr_core.read",
    label: labels.selfService,
    aliases: ["self-service", "selfservice", "my-pay", "my-profile", "employee-self-service"],
  },
  {
    // M-05: People — policy library (versions, acknowledgement %, reminders).
    path: "people/policies",
    feature: "payroll.hr_documents.read",
    label: labels.policies,
    aliases: ["policies", "policy-library", "hr-policies", "acknowledgements"],
  },
  {
    // L-01: working papers (Sheets) — spreadsheets with formulas inside the organisation.
    path: "accounting/sheets",
    feature: "accounting.sheets.read",
    label: labels.sheets,
    aliases: ["sheets", "sheet", "workpapers", "working-papers", "working-paper"],
  },
  {
    path: "banking",
    feature: "accounting.banking.read",
    label: labels.banking,
    settings: "settings/lock-dates",
    aliases: ["bank", "bank-accounts", "bankaccounts", "bank/bankaccounts.aspx", "cash"],
  },
  {
    // D-09-T07: the sales overview (the shared OverviewPage, D-09-T06).
    path: "sales",
    feature: "accounting.sales_invoices.read",
    label: labels.sales,
    settings: "settings/lock-dates",
    aliases: ["sales-overview", "accountsreceivable/search.aspx"],
  },
  {
    // E-02-T15: the purchases overview (the shared OverviewPage, D-09-T06).
    path: "purchases",
    feature: "accounting.bills.read",
    label: labels.purchases,
    settings: "settings/lock-dates",
    aliases: ["purchase", "purchases-overview"],
  },
  {
    path: "purchases/bills",
    feature: "accounting.bills.read",
    label: labels.bills,
    settings: "settings/lock-dates",
    aliases: ["bills", "bill", "payables", "accounts-payable", "accountspayable/search.aspx"],
  },
  {
    // E-05-T15: receipts and bills read from the documents inbox, reviewed in a split view
    // (capture is part of Accounting, gap #51).
    path: "purchases/capture",
    feature: "accounting.documents.read",
    label: labels.capture,
    aliases: ["capture", "receipts", "receipt-capture", "bill-capture", "files/capture"],
  },
  {
    path: "purchases/orders",
    feature: "accounting.purchase_orders.read",
    label: labels.purchaseOrders,
    aliases: [
      "purchase-orders",
      "purchaseorders",
      "po",
      "pos",
      "accountspayable/purchaseorders.aspx",
    ],
  },
  {
    // H-01-T16: the items catalog. Services and untracked goods are part of Accounting, so the
    // list is open on every package; tracked stock is gated inside it (inventory.items).
    path: "inventory/items",
    feature: "accounting.items_basic.read",
    label: labels.items,
    aliases: [
      "inventory",
      "items",
      "item",
      "products",
      "products-and-services",
      "inventory/items/list",
      "inventory/browse.aspx",
    ],
  },
  {
    // J-01-T09: projects — part of the Accounting product (gap #51), not an add-on.
    path: "projects",
    feature: "accounting.projects.read",
    label: labels.projects,
    aliases: ["project", "jobs", "engagements", "projects/list", "projects/projects.aspx"],
  },
  {
    // J-02-T08: the weekly timesheet (time on projects, part of Accounting).
    path: "projects/timesheets",
    feature: "accounting.project_time.read",
    label: labels.timesheets,
    aliases: ["timesheets", "timesheet", "time", "time-entries", "projects/time"],
  },
  {
    // J-02-T10: the time approval inbox.
    path: "projects/time-approvals",
    feature: "accounting.project_time.approve",
    label: labels.timeApprovals,
    aliases: ["time-approvals", "approve-time", "timesheets/approvals"],
  },
  {
    // H-01-T19: price lists and customer prices.
    path: "inventory/price-lists",
    feature: "accounting.items_basic.read",
    label: labels.priceLists,
    aliases: ["price-lists", "pricelists", "pricing"],
  },
  {
    // H-02-T11: the unit catalogue (units are on every package's document lines).
    path: "inventory/units",
    feature: "accounting.items_basic.read",
    label: labels.units,
    aliases: ["units", "uom", "units-of-measure"],
  },
  {
    // H-03-T09: stock locations (Inventory product).
    path: "inventory/locations",
    feature: "inventory.items.read",
    label: labels.locations,
    aliases: ["locations", "warehouses", "inventory/warehouses"],
  },
  {
    // H-03-T10: the on-hand pivot (Inventory product).
    path: "inventory/stock",
    feature: "inventory.items.read",
    label: labels.stockOnHand,
    aliases: ["stock", "on-hand", "stock-on-hand", "inventory/on-hand"],
  },
  {
    // H-04-T15: stock adjustments and transfers (Inventory product).
    path: "inventory/adjustments",
    feature: "inventory.items.read",
    label: labels.stockAdjustments,
    aliases: ["adjustments", "stock-adjustments", "inventory/adjustment"],
  },
  {
    path: "inventory/transfers",
    feature: "inventory.items.read",
    label: labels.stockTransfers,
    aliases: ["stock-transfer", "stock-transfers", "inventory/transfer"],
  },
  {
    // H-04-T16: the stock movement list (Inventory product).
    path: "inventory/movements",
    feature: "inventory.items.read",
    label: labels.stockMovements,
    aliases: ["movements", "stock-movements", "inventory/history"],
  },
  {
    // H-06-T12: batch / serial traceability (Inventory product).
    path: "inventory/trace",
    feature: "inventory.items.read",
    label: labels.traceability,
    aliases: ["trace", "traceability", "recall", "lots", "batches", "serials"],
  },
  {
    // H-09-T09: best-selling SKU rankings by quantity, revenue and margin (Inventory analytics).
    path: "inventory/analytics/best-sellers",
    feature: "inventory.analytics.read",
    label: labels.bestSellers,
    aliases: [
      "best-sellers",
      "bestsellers",
      "top-sellers",
      "sku-rankings",
      "sales-by-item",
      "inventory/analytics",
    ],
  },
  {
    // H-10-T08: stock-movement analysis — velocity, cover, slow and dead stock (Inventory analytics).
    path: "inventory/analytics/movement",
    feature: "inventory.analytics.read",
    label: labels.movementCover,
    aliases: [
      "movement-analysis",
      "stock-movement",
      "days-of-cover",
      "dead-stock",
      "slow-stock",
      "slow-movers",
      "sell-through",
    ],
  },
  {
    // H-12-T11: margins & pricing — contribution margin pivot and waterfall (Inventory pricing).
    path: "inventory/analytics/margins",
    feature: "inventory.pricing.read",
    label: labels.marginsPricing,
    aliases: [
      "margins",
      "contribution-margin",
      "cogs-to-profit",
      "profit-by-item",
      "margin-analysis",
    ],
  },
  {
    // H-12-T12: price scenarios — model price changes, compare, apply to a price list.
    path: "inventory/pricing/scenarios",
    feature: "inventory.pricing.read",
    label: labels.priceScenarios,
    aliases: ["price-scenarios", "pricing", "price-what-if", "markdowns", "price-optimisation"],
  },
  {
    // H-07-T13: reorder suggestions → draft purchase orders (Inventory product).
    path: "inventory/reorder",
    feature: "inventory.items.read",
    label: labels.reorderSuggestions,
    aliases: ["reorder", "reorder-suggestions", "low-stock", "replenish"],
  },
  {
    // H-11-T12: EOQ parameters — the economic order quantity inputs per item (Inventory product).
    path: "inventory/eoq",
    feature: "inventory.eoq.read",
    label: labels.eoqParameters,
    aliases: ["eoq", "eoq-parameters", "economic-order-quantity", "safety-stock"],
  },
  {
    // H-07-T14: stock takes — count a location, approve the variances (Inventory product).
    path: "inventory/stock-takes",
    feature: "inventory.items.read",
    label: labels.stockTakes,
    aliases: [
      "stock-take",
      "stocktake",
      "stock-count",
      "count",
      "physical-count",
      "inventory-count",
    ],
  },
  {
    // H-05-T13: inventory settings — the costing card (Inventory product).
    path: "inventory/settings",
    feature: "inventory.items.read",
    label: labels.inventorySettings,
    aliases: ["inventory-settings", "costing", "costing-method"],
  },
  {
    // I-02-T12/T13: depreciation runs and the continuity report, beside the register (I-01).
    path: "accounting/fixed-assets/depreciation-runs",
    feature: "accounting.fixed_assets.read",
    label: labels.depreciationRuns,
    aliases: [
      "depreciation",
      "depreciation-runs",
      "run-depreciation",
      "assets/depreciation",
      "assets/depreciation-runs",
      "fixed-assets/depreciation-runs",
    ],
  },
  {
    // I-04-T10: the client's depreciation templates (versions, compare, apply) and the importer.
    path: "accounting/fixed-assets/templates",
    feature: "accounting.fixed_assets.read",
    label: labels.depreciationTemplates,
    aliases: [
      "depreciation-templates",
      "asset-templates",
      "fixed-assets/templates",
      "assets/templates",
    ],
  },
  {
    path: "accounting/fixed-assets/continuity",
    feature: "accounting.fixed_assets.read",
    label: labels.assetContinuity,
    aliases: [
      "asset-continuity",
      "continuity",
      "fixed-asset-continuity",
      "assets/continuity",
      "fixed-assets/continuity",
    ],
  },
  {
    // FN-01-T13: the loan register (Finance product).
    path: "finance/loans",
    feature: "finance.loans.read",
    label: labels.loans,
    aliases: ["finance", "loans", "loan", "financing", "finance/loans/list"],
  },
  {
    // FN-04-T15: Credit terms & interest — discount analytics, interest tabs, interest run.
    path: "finance/credit-terms",
    feature: "finance.credit_terms.read",
    label: labels.creditTerms,
    aliases: ["credit-terms-interest", "discounts", "interest-run", "late-interest"],
  },
  {
    // FN-04-T11: Finance settings — the credit terms accounts (Finance product).
    path: "finance/settings",
    feature: "finance.credit_terms.read",
    label: labels.financeSettings,
    aliases: ["finance-settings", "credit-terms-accounts", "interest-accounts"],
  },
  {
    // N-01-T07: Payroll settings — the constants in use (Payroll product).
    path: "payroll/settings",
    feature: "payroll.core.read",
    label: labels.payrollSettings,
    aliases: ["payroll-settings", "payroll-constants", "cra-tables-in-use"],
  },
  {
    // N-02-T19: pay runs — the list and the pay-run wizard (Payroll product).
    path: "payroll/runs",
    feature: "payroll.core.read",
    label: labels.payRuns,
    aliases: ["pay-runs", "payruns", "pay-run", "run-payroll", "payroll/pay-runs"],
  },
  {
    // N-08-T11: the T5 worksheet — dividends and interest paid, recipients (Payroll product).
    path: "payroll/year-end/t5",
    feature: "payroll.yearend.read",
    label: labels.t5Worksheet,
    aliases: ["t5", "t5-worksheet", "dividends-paid", "t5-slips"],
  },
  {
    // N-08-T21: the year-end hub — readiness, slip grids, XML returns, downloads (Payroll).
    path: "payroll/year-end",
    feature: "payroll.yearend.read",
    label: labels.yearEnd,
    aliases: ["year-end", "yearend", "t4", "t4a", "t4-slips", "slips", "rl1", "rl-1"],
  },
  {
    // N-07-T13: Remittances — calendar, list and PD7A-style summary (Payroll product).
    path: "payroll/remittances",
    feature: "payroll.core.read",
    label: labels.payrollRemittances,
    aliases: ["remittances", "source-deductions", "pd7a", "payroll-remittances"],
  },
  {
    // N-05-T09: the payroll register — run or pay dates, tie-out, drill-down (Payroll product).
    path: "payroll/register",
    feature: "payroll.core.read",
    label: labels.payrollRegister,
    aliases: ["payroll-register", "register", "registre-de-paie"],
  },
  {
    // N-09-T09: Records of Employment — prefilled ROE form, validation, ROE Web export.
    path: "payroll/roe",
    feature: "payroll.yearend.read",
    label: labels.payrollRoe,
    aliases: ["roe", "record-of-employment", "records-of-employment", "roe-web"],
  },
  {
    // I-03-T20: the CCA schedule (Schedule 8) per tax year, in the tax book (Tax product).
    path: "tax/cca",
    feature: "tax.cca.read",
    label: labels.ccaSchedule,
    aliases: [
      "cca",
      "capital-cost-allowance",
      "schedule-8",
      "schedule8",
      "ucc",
      "tax/capital-cost-allowance",
    ],
  },
  {
    // G-07-T09: the GIFI mapper and the T2 GIFI export, from the tax book (Tax product).
    path: "tax/gifi",
    feature: "tax.gifi.read",
    label: labels.gifiMapping,
    aliases: ["gifi", "gifi-mapping", "t2", "t2-export", "schedule-100", "schedule-125"],
  },
  {
    // T-01-T25: Move to Numo9, the Xero importer (Settings › Data) — in every package and the
    // trial (the plan's platform.migration is never gated).
    path: "settings/data/move-to-numo9",
    feature: CORE,
    label: labels.moveToNumo9,
    sectionLabel: labels.moveToNumo9, // its short name in the settings navigation (A-05-T10)
    aliases: ["move-to-numo9", "xero-import", "migrate-from-xero", "import/xero"],
  },
  {
    // H-13-T09: the management KPI dashboard — each KPI group is gated by its own feature key when
    // its figures load (402 → the locked panel in place), so the module itself is core.
    path: "reports/kpis",
    feature: CORE,
    label: labels.kpiDashboard,
    aliases: ["kpis", "kpi", "management-kpis", "kpi-dashboard", "analytics/kpis"],
  },
  {
    // H-13-T07: the KPI cost-account mapping — an organisation setting shared by every KPI group.
    path: "reports/kpis/cost-accounts",
    feature: CORE,
    label: labels.kpiCostAccounts,
    aliases: ["kpi-cost-accounts", "fixed-costs", "reports/kpis/costs"],
  },
  {
    // G-08-T15: the corporate tax computation per tax year, from the tax book (Tax product).
    path: "tax/corporate",
    feature: "tax.corporate.read",
    label: labels.corporateTax,
    aliases: ["corporate-tax", "income-tax", "t2", "tax-provision", "tax/income-tax"],
  },
  {
    // G-09-T28: tax payments — obligations owing by due date, pay / schedule / record (Tax).
    path: "tax/payments",
    feature: "tax.payments.read",
    label: labels.taxPayments,
    aliases: ["tax-payments", "pay-taxes", "pay-cra", "cra-payments", "taxes-due"],
  },
  {
    // K-01: the report home lists every report, gated ones too (named, never hidden), so the
    // module is core; each report is gated by its own feature key when it runs.
    path: "reports",
    feature: CORE,
    label: labels.reports,
    aliases: ["report", "reporting", "reports/index", "reporting/index.aspx", "report/index.aspx"],
  },
  {
    path: "documents",
    feature: "accounting.documents.read",
    label: labels.documents,
    aliases: ["document", "files", "inbox"],
  },
  {
    path: "settings/general",
    feature: CORE,
    label: labels.settingsGeneral,
    sectionLabel: sectionLabels.general,
    aliases: [
      "settings",
      "setup",
      "preferences",
      "organisation-settings",
      "organization-settings",
      "settings/organisation",
      "settings/organization",
      "setup/financialsettings.aspx",
    ],
  },
  {
    path: "settings/registrations",
    feature: CORE,
    label: labels.settingsRegistrations,
    sectionLabel: sectionLabels.registrations,
    aliases: ["settings/tax", "tax-settings", "registrations"],
  },
  {
    path: "settings/tax-codes",
    feature: CORE,
    label: labels.settingsTaxCodes,
    sectionLabel: sectionLabels.taxCodes,
    aliases: ["tax-codes", "tax-rates", "settings/tax-rates", "setup/taxrates.aspx"],
  },
  {
    // H-11-T06: the Formula Registry (ADR-0014) — part of every organisation's settings.
    path: "settings/formulas",
    feature: CORE,
    label: labels.settingsFormulas,
    sectionLabel: sectionLabels.formulas,
    aliases: ["formulas", "formula-registry", "settings/formula-registry", "eoq-formula"],
  },
  {
    // FN-04-T13: the payment terms master (B-01) with the term editor and its summary sentence.
    path: "settings/payment-terms",
    feature: "accounting.contacts.read",
    label: labels.settingsPaymentTerms,
    sectionLabel: sectionLabels.paymentTerms,
    aliases: ["payment-terms", "terms", "credit-terms", "settings/terms"],
  },
  {
    // P-06-T15: how tax payments are sent (ADR-0017) — part of the Tax product (tax.payments).
    path: "settings/tax-payment-route",
    feature: "tax.payments.read",
    label: labels.settingsTaxPaymentRoute,
    sectionLabel: sectionLabels.taxPaymentRoute,
    aliases: ["tax-payment-route", "payment-route", "settings/tax-payments"],
  },
  {
    // R-01-T09: multi-currency is part of the Accounting product (gap-11).
    path: "settings/currencies",
    feature: "accounting.multi_currency.read",
    label: labels.settingsCurrencies,
    sectionLabel: sectionLabels.currencies,
    aliases: ["currencies", "settings/currency", "exchange-rates", "setup/currencies.aspx"],
  },
  {
    path: "settings/lock-dates",
    feature: CORE,
    label: labels.settingsLockDates,
    sectionLabel: sectionLabels.lockDates,
    aliases: ["lock-dates", "settings/lockdates"],
  },
  {
    path: "settings/users-roles",
    feature: CORE,
    label: labels.settingsUsersRoles,
    sectionLabel: sectionLabels.usersRoles,
    aliases: ["users", "team", "settings/users", "settings/roles"],
  },
  {
    path: "settings/email-domain",
    feature: CORE,
    label: labels.settingsEmailDomain,
    sectionLabel: sectionLabels.emailDomain,
    aliases: ["settings/email"],
  },
  {
    // W-01-T28: API keys, OAuth apps, webhooks and the request log (every organisation).
    path: "settings/developers",
    feature: CORE,
    label: labels.settingsDevelopers,
    sectionLabel: sectionLabels.developers,
    aliases: ["developers/settings", "settings/api", "settings/api-keys", "settings/webhooks"],
  },
  {
    // W-02-T19: Numo9's own companion apps (Numo9 Bank, Receipts, Commerce) — every organisation;
    // what an installed app may do is its scopes and its own product (ADR-0022).
    path: "settings/apps",
    feature: CORE,
    label: labels.settingsApps,
    sectionLabel: sectionLabels.apps,
    aliases: ["apps", "numo9-apps", "connected-apps", "settings/connected-apps", "app-store"],
  },
  {
    path: "settings/notifications",
    feature: CORE,
    label: labels.settingsNotifications,
    sectionLabel: sectionLabels.notifications,
    aliases: ["notifications", "settings/notification-preferences"],
  },
  {
    path: "settings/subscription",
    feature: CORE,
    label: labels.settingsSubscription,
    sectionLabel: sectionLabels.subscription,
    aliases: ["subscription", "billing", "settings/billing"],
  },
  {
    path: "settings/numbering",
    feature: CORE,
    label: labels.settingsNumbering,
    sectionLabel: sectionLabels.numbering,
    aliases: [],
  },
  {
    path: "settings/custom-fields",
    label: labels.settingsCustomFields,
    sectionLabel: sectionLabels.customFields,
    aliases: [],
    feature: CORE,
  },
  {
    // X-02-T45: the templates side by side in English and French with Canadian sample data.
    path: "settings/document-templates",
    label: labels.settingsDocumentTemplates,
    sectionLabel: sectionLabels.documentTemplates,
    aliases: ["templates", "invoice-templates", "settings/templates", "modeles"],
    feature: CORE,
  },
  {
    path: "settings/audit-log",
    feature: CORE,
    label: labels.settingsAuditLog,
    sectionLabel: sectionLabels.auditLog,
    aliases: ["audit-log", "audit", "history"],
  },
  {
    path: "settings/package-features",
    feature: CORE,
    label: labels.settingsPackageFeatures,
    sectionLabel: sectionLabels.packageFeatures,
    aliases: ["package", "packages", "plans", "features", "feature-matrix", "settings/package"],
  },
  {
    path: "settings/payments",
    feature: "accounting.online_payments.read",
    label: labels.settingsPayments,
    sectionLabel: sectionLabels.payments,
    aliases: ["payments", "online-payments", "settings/online-payments", "stripe"],
  },
];

/** Is the module path a settings section (`settings/general`…)? */
export function isSettingsSection(path: string): boolean {
  return path.startsWith(SETTINGS_PREFIX);
}

/** The settings sections in navigation order (the registry's order, wireframe 04-settings). */
export function settingsSections(): OrgModule[] {
  return ORG_MODULES.filter((module) => isSettingsSection(module.path));
}

/** Module whose path is `path` (exact, lowercase), if any. */
export function findOrgModule(path: string): OrgModule | undefined {
  return ORG_MODULES.find((module) => module.path === path);
}

/** Canonical URL of a module in an organisation. */
export function orgModuleUrl(org: string, modulePath: string): string {
  return `/o/${org}/${modulePath}`;
}

/**
 * URL of the equivalent page in another organisation (A-01-T14 org switcher): the same module, so
 * Contacts stays Contacts and Settings → Lock dates stays Settings → Lock dates. Paths below a
 * module (a record such as `contacts/<id>`) belong to the old organisation, so they land on the
 * module itself; an unknown path lands on Home.
 */
export function equivalentOrgUrl(targetOrg: string, currentPath?: string): string {
  const path = (currentPath ?? "").toLowerCase().replace(/^\/+|\/+$/g, "");
  let best: OrgModule | undefined;
  for (const entry of ORG_MODULES) {
    const matches = path === entry.path || path.startsWith(`${entry.path}/`);
    if (matches && (best === undefined || entry.path.length > best.path.length)) best = entry;
  }
  return orgModuleUrl(targetOrg, best?.path ?? "home");
}

/** Practice home (V-04): the cross-organisation dashboard. */
export function practiceHomeUrl(practice: string): string {
  return `/p/${practice}`;
}

/**
 * The directory with filters in its address (V-04-T07 drill-downs, shareable):
 * `/p/x/directory?status=trial&trial_ending=yes`.
 */
export function practiceDirectoryFilteredUrl(
  practice: string,
  filters: Record<string, string[]>,
): string {
  const params = new URLSearchParams();
  for (const [key, values] of Object.entries(filters)) {
    for (const value of values) params.append(key, value);
  }
  const query = params.toString();
  return query ? `${practiceDirectoryUrl(practice)}?${query}` : practiceDirectoryUrl(practice);
}

/** Practice directory (V-01): the accountant's list of client organisations. */
export function practiceDirectoryUrl(practice: string): string {
  return `/p/${practice}/directory`;
}

/**
 * Practice payroll (N-10-T06): organisations the member runs payroll for; `filter` as in the
 * address (`attention` is the practice home tile's drill-down, N-10-T07).
 */
export function practicePayrollUrl(practice: string, filter?: string): string {
  const base = `/p/${practice}/payroll`;
  return filter && filter !== "all" ? `${base}?filter=${encodeURIComponent(filter)}` : base;
}

/** Practice groups and tags (V-02-T09): the group tree, tags and staff of groups. */
export function practiceGroupsUrl(practice: string): string {
  return `/p/${practice}/groups`;
}

/** Practice staff (V-05-T09): the staff list. */
export function practiceStaffUrl(practice: string): string {
  return `/p/${practice}/staff`;
}

/** The practice's service catalogue (O-01-T10): services, prices, client preview. */
export function practiceServicesUrl(practice: string): string {
  return `/p/${practice}/services`;
}

/** What clients bought in the portal (P-03-T10): status and links. */
export function practiceServiceSalesUrl(practice: string): string {
  return `/p/${practice}/service-sales`;
}

/** The practice's migrations board (T-01-T52): client organisations moving from Xero. */
export function practiceMigrationsUrl(practice: string): string {
  return `/p/${practice}/migrations`;
}

/** The practice's engagements (O-02-T12): board, list, detail. */
export function practiceEngagementsUrl(practice: string): string {
  return `/p/${practice}/engagements`;
}

/** The practice's document requests (O-03-T10): list, builder, status view. */
export function practiceRequestsUrl(practice: string): string {
  return `/p/${practice}/document-requests`;
}

/** One engagement (O-02-T14): tabs Overview, Letter & signature, Tasks, Requests, Billing, Activity. */
export function practiceEngagementUrl(practice: string, engagement: string): string {
  return `/p/${practice}/engagements/${engagement}`;
}

/** The practice's deadline calendar (O-04-T14): agenda, week, month and the side panel. */
export function practiceDeadlinesUrl(practice: string): string {
  return `/p/${practice}/deadlines`;
}

/** The practice's staff tasks (O-06-T08): board and list, "My tasks" by default. */
export function practiceTasksUrl(practice: string): string {
  return `/p/${practice}/tasks`;
}

/** A practice staff member (V-05-T09): activity, assignments, suspend / remove. */
export function practiceStaffMemberUrl(practice: string, member: string): string {
  return `/p/${practice}/staff/${member}`;
}
