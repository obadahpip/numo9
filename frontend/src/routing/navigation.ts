/**
 * Primary navigation of the organisation app (A-10-T05). Task-first modules that exist in Phase 0
 * (Phase 0 plan §3.2): Home · Contacts · Accounting · Documents · Settings. Each item opens a module
 * from the route registry; later deliverables add Sales, Purchases, Banking, Tax, Payroll,
 * Inventory and Reports here when their modules exist.
 *
 * Z-02-T02: the sidebar (`sidebarNav`) groups every existing page by module — Home, Sales,
 * Purchases, Banking, Contacts, Accounting, Tax, Inventory, Payroll, People, My workspace,
 * Projects, Finance, Reports, Documents, Settings. URLs are unchanged: each item opens a route that
 * exists in `app/o/[org]`. `primaryNav` (the flat list) stays for callers that need one row.
 *
 * Gated modules (U-03-T11): an item whose module's feature key isn't in the organisation's
 * package stays in the navigation, with a lock glyph and "<Product> isn't in this organisation's
 * package" as its tooltip. The link still opens the module, which shows its locked panel — the
 * item is never hidden and the route never redirects (gap-14).
 */
import type { FeatureDecision, NavIconName } from "@numo9/ui";

import { CORE } from "@/catalogue/features";
import { defineMessages, type FormatMessage, type MessageDescriptor } from "@/i18n";
import {
  findOrgModule,
  orgModuleUrl,
  practiceDirectoryUrl,
  practiceGroupsUrl,
  practiceMigrationsUrl,
  practicePayrollUrl,
  practiceDeadlinesUrl,
  practiceTasksUrl,
  practiceEngagementsUrl,
  practiceHomeUrl,
  practiceRequestsUrl,
  practiceServiceSalesUrl,
  practiceServicesUrl,
  practiceStaffUrl,
} from "@/routing/routes";

const labels = defineMessages({
  home: { id: "shell.nav.home", defaultMessage: "Home", description: "Top navigation item" },
  practiceHome: {
    id: "shell.practiceNav.home",
    defaultMessage: "Dashboard",
    description: "Practice navigation: the practice home (V-04)",
  },
  practiceDirectory: {
    id: "shell.practiceNav.directory",
    defaultMessage: "Directory",
    description: "Practice navigation: organisation directory",
  },
  practicePayroll: {
    id: "shell.practiceNav.payroll",
    defaultMessage: "Payroll",
    description:
      "Practice navigation: payroll of the organisations the person runs payroll for (N-10)",
  },
  practiceGroups: {
    id: "shell.practiceNav.groups",
    defaultMessage: "Groups and tags",
    description: "Practice navigation",
  },
  practiceStaff: {
    id: "shell.practiceNav.staff",
    defaultMessage: "Staff",
    description: "Practice navigation",
  },
  practiceEngagements: {
    id: "shell.practiceNav.engagements",
    defaultMessage: "Engagements",
    description: "Practice navigation: the engagements board and list (O-02)",
  },
  practiceRequests: {
    id: "shell.practiceNav.requests",
    defaultMessage: "Document requests",
    description: "Practice navigation: the document requests sent to clients (O-03)",
  },
  practiceDeadlines: {
    id: "shell.practiceNav.deadlines",
    defaultMessage: "Deadlines",
    description: "Practice navigation: the deadline calendar (O-04)",
  },
  practiceMigrations: {
    id: "shell.practiceNav.migrations",
    defaultMessage: "Migrations",
    description: "Practice navigation: client organisations moving from Xero (T-01-T52)",
  },
  practicePayments: {
    id: "shell.practiceNav.payments",
    defaultMessage: "Payments and payouts",
    description: "Practice navigation: the practice's own payment settings and payouts",
  },
  practiceTasks: {
    id: "shell.practiceNav.tasks",
    defaultMessage: "Tasks",
    description: "Practice navigation: the staff task board (O-06)",
  },
  practiceServices: {
    id: "shell.practiceNav.services",
    defaultMessage: "Services",
    description: "Practice navigation: the practice's service catalogue (O-01)",
  },
  practiceServiceSales: {
    id: "shell.practiceNav.serviceSales",
    defaultMessage: "Service sales",
    description: "Practice navigation: services clients bought in the portal (P-03)",
  },
  contacts: {
    id: "shell.nav.contacts",
    defaultMessage: "Contacts",
    description: "Top navigation item",
  },
  accounting: {
    id: "shell.nav.accounting",
    defaultMessage: "Accounting",
    description: "Top navigation item: chart of accounts, journals",
  },
  documents: {
    id: "shell.nav.documents",
    defaultMessage: "Documents",
    description: "Top navigation item: documents inbox",
  },
  banking: {
    id: "shell.nav.banking",
    defaultMessage: "Banking",
    description: "Top navigation item: bank, credit card and cash accounts (F-01)",
  },
  projects: {
    id: "shell.nav.projects",
    defaultMessage: "Projects",
    description: "Top navigation item: projects and their profitability (J-01)",
  },
  inventory: {
    id: "shell.nav.inventory",
    defaultMessage: "Inventory",
    description: "Top navigation item: items, price lists (H-01)",
  },
  finance: {
    id: "shell.nav.finance",
    defaultMessage: "Finance",
    description: "Top navigation item: loans (FN-01)",
  },
  reports: {
    id: "shell.nav.reports",
    defaultMessage: "Reports",
    description: "Top navigation item: the report home (K-01)",
  },
  settings: {
    id: "shell.nav.settings",
    defaultMessage: "Settings",
    description: "Top navigation item: organisation settings",
  },
  locked: {
    id: "shell.nav.locked",
    defaultMessage: "{product} isn't in this organisation's package",
    description: "Tooltip of a navigation item whose module is not in the package (lock glyph)",
  },
  lockedUnknown: {
    id: "shell.nav.lockedUnknown",
    defaultMessage: "Not in this organisation's package",
    description: "Tooltip of a locked navigation item when the product is not known",
  },
});

export interface PrimaryNavEntry {
  id: string;
  label: MessageDescriptor;
  /** Module opened by the item (a path of the route registry). */
  modulePath: string;
  /** Module paths that belong to this item: the item itself and everything below `section/`. */
  section: string;
}

export const PRIMARY_NAV: readonly PrimaryNavEntry[] = [
  { id: "home", label: labels.home, modulePath: "home", section: "home" },
  { id: "contacts", label: labels.contacts, modulePath: "contacts", section: "contacts" },
  {
    id: "accounting",
    label: labels.accounting,
    modulePath: "accounting/chart-of-accounts",
    section: "accounting",
  },
  { id: "banking", label: labels.banking, modulePath: "banking", section: "banking" },
  // J-01: projects (part of Accounting, gap #51).
  { id: "projects", label: labels.projects, modulePath: "projects", section: "projects" },
  // H-01: items and price lists (services are part of Accounting, so the item is never locked).
  {
    id: "inventory",
    label: labels.inventory,
    modulePath: "inventory/items",
    section: "inventory",
  },
  // FN-01: loans (the Finance product: locked, never hidden, without it).
  { id: "finance", label: labels.finance, modulePath: "finance/loans", section: "finance" },
  { id: "reports", label: labels.reports, modulePath: "reports", section: "reports" },
  { id: "documents", label: labels.documents, modulePath: "documents", section: "documents" },
  { id: "settings", label: labels.settings, modulePath: "settings/general", section: "settings" },
];

/** Navigation entry that owns a module path (`accounting/journals` → Accounting). */
export function navEntryFor(modulePath: string): PrimaryNavEntry | undefined {
  return PRIMARY_NAV.find(
    (entry) => modulePath === entry.section || modulePath.startsWith(`${entry.section}/`),
  );
}

export interface NavLink {
  id: string;
  label: string;
  href: string;
  current: boolean;
  /** Icon of a top-level link in a flat navigation (practice workspace). */
  icon?: NavIconName;
  /** The module isn't in the package: lock glyph + this tooltip (U-03-T11). */
  locked?: { label: string };
  /** Attention count shown on the item (K-09-T24: open critical + warning findings). */
  badge?: { count: number; label: string };
}

/** Badges by navigation item id (`accounting` → the assurance attention count). */
export type NavBadges = Partial<Record<string, { count: number; label: string }>>;

/** Decision for a feature key (the entitlement store's `decide`). */
export type FeatureLookup = (feature: string) => FeatureDecision;

/**
 * Primary navigation links for an organisation, with the item owning `currentPath` marked and,
 * given the entitlement store's decisions, the items whose module is gated locked.
 */
export function primaryNav(
  fm: FormatMessage,
  org: string,
  currentPath?: string,
  feature?: FeatureLookup,
  badges: NavBadges = {},
): NavLink[] {
  const current = currentPath === undefined ? undefined : navEntryFor(currentPath);
  return PRIMARY_NAV.map((entry) => {
    const link: NavLink = {
      id: entry.id,
      label: fm(entry.label),
      href: orgModuleUrl(org, entry.modulePath),
      current: entry === current,
    };
    const badge = badges[entry.id];
    if (badge && badge.count > 0) link.badge = badge;
    const key = findOrgModule(entry.modulePath)?.feature ?? CORE;
    const decision = feature && key !== CORE ? feature(key) : undefined;
    if (decision?.state === "gated") {
      const product = decision.productName ?? decision.product;
      link.locked = {
        label: product ? fm(labels.locked, { product }) : fm(labels.lockedUnknown),
      };
    }
    return link;
  });
}

/** Practice navigation (V-04): dashboard, directory, groups & tags, staff, services (O-01), engagements (O-02), requests (O-03); the item owning
 * `currentPath` (`/p/x/staff/…` → Staff) marked. */
export function practiceNav(fm: FormatMessage, practice: string, currentPath = ""): NavLink[] {
  const entries: { id: string; label: MessageDescriptor; href: string; icon: NavIconName }[] = [
    {
      id: "practice-home",
      label: labels.practiceHome,
      href: practiceHomeUrl(practice),
      icon: "home",
    },
    {
      id: "practice-directory",
      label: labels.practiceDirectory,
      href: practiceDirectoryUrl(practice),
      icon: "contacts",
    },
    {
      id: "practice-payroll",
      label: labels.practicePayroll,
      href: practicePayrollUrl(practice),
      icon: "payroll",
    },
    {
      id: "practice-groups",
      label: labels.practiceGroups,
      href: practiceGroupsUrl(practice),
      icon: "inventory",
    },
    {
      id: "practice-staff",
      label: labels.practiceStaff,
      href: practiceStaffUrl(practice),
      icon: "people",
    },
    {
      id: "practice-services",
      label: labels.practiceServices,
      href: practiceServicesUrl(practice),
      icon: "sales",
    },
    {
      id: "practice-engagements",
      label: labels.practiceEngagements,
      href: practiceEngagementsUrl(practice),
      icon: "practice",
    },
    {
      id: "practice-requests",
      label: labels.practiceRequests,
      href: practiceRequestsUrl(practice),
      icon: "documents",
    },
    {
      id: "practice-deadlines",
      label: labels.practiceDeadlines,
      href: practiceDeadlinesUrl(practice),
      icon: "recent",
    },
    {
      id: "practice-service-sales",
      label: labels.practiceServiceSales,
      href: practiceServiceSalesUrl(practice),
      icon: "finance",
    },
    {
      id: "practice-tasks",
      label: labels.practiceTasks,
      href: practiceTasksUrl(practice),
      icon: "projects",
    },
    {
      id: "practice-migrations",
      label: labels.practiceMigrations,
      href: practiceMigrationsUrl(practice),
      icon: "accounting",
    },
    {
      id: "practice-payments",
      label: labels.practicePayments,
      href: `/p/${practice}/settings/payments`,
      icon: "settings",
    },
  ];
  const path = currentPath.replace(/\/+$/, "");
  return entries.map((entry) => ({
    id: entry.id,
    label: fm(entry.label),
    href: entry.href,
    icon: entry.icon,
    current:
      entry.id === "practice-home"
        ? path === entry.href
        : path === entry.href || path.startsWith(`${entry.href}/`),
  }));
}

/* --- Z-02-T02: grouped sidebar ---------------------------------------------------------------- */

export interface SidebarItemEntry {
  id: string;
  /** Page below `/o/:org/` (an existing route; may sit below a registry module). */
  modulePath: string;
  label: MessageDescriptor;
  /** Pages the item stands for, when wider than `modulePath` (Settings → every `settings/…`). */
  match?: string;
}

export interface SidebarSectionEntry {
  id: string;
  /** `@numo9/ui` NAV_ICONS name. */
  icon: NavIconName;
  label: MessageDescriptor;
  items: readonly SidebarItemEntry[];
}

const sidebarLabels = defineMessages({
  sectionHome: {
    id: "shell.sidebar.section.home",
    defaultMessage: "Home",
    description: "Sidebar section (Z-02-T02)",
  },
  itemHome: {
    id: "shell.sidebar.item.home",
    defaultMessage: "Dashboard",
    description: "Sidebar page link: /o/:org/home",
  },
  itemApprovals: {
    id: "shell.sidebar.item.approvals",
    defaultMessage: "Approvals",
    description: "Sidebar page link: /o/:org/approvals",
  },
  sectionSales: {
    id: "shell.sidebar.section.sales",
    defaultMessage: "Sales",
    description: "Sidebar section (Z-02-T02)",
  },
  itemSalesOverview: {
    id: "shell.sidebar.item.salesOverview",
    defaultMessage: "Overview",
    description: "Sidebar page link: /o/:org/sales",
  },
  itemSalesInvoices: {
    id: "shell.sidebar.item.salesInvoices",
    defaultMessage: "Invoices",
    description: "Sidebar page link: /o/:org/sales/invoices",
  },
  itemSalesQuotes: {
    id: "shell.sidebar.item.salesQuotes",
    defaultMessage: "Quotes",
    description: "Sidebar page link: /o/:org/sales/quotes",
  },
  itemSalesPayments: {
    id: "shell.sidebar.item.salesPayments",
    defaultMessage: "Customer payments",
    description: "Sidebar page link: /o/:org/sales/payments",
  },
  itemSalesRecurring: {
    id: "shell.sidebar.item.salesRecurring",
    defaultMessage: "Recurring invoices",
    description: "Sidebar page link: /o/:org/sales/recurring-invoices",
  },
  itemSalesCredits: {
    id: "shell.sidebar.item.salesCredits",
    defaultMessage: "Customer credits",
    description: "Sidebar page link: /o/:org/sales/customer-credits",
  },
  itemSalesRefunds: {
    id: "shell.sidebar.item.salesRefunds",
    defaultMessage: "Refunds and disputes",
    description: "Sidebar page link: /o/:org/sales/refunds-disputes",
  },
  itemSalesReminders: {
    id: "shell.sidebar.item.salesReminders",
    defaultMessage: "Reminders",
    description: "Sidebar page link: /o/:org/sales/reminders",
  },
  itemSalesStatements: {
    id: "shell.sidebar.item.salesStatements",
    defaultMessage: "Customer statements",
    description: "Sidebar page link: /o/:org/sales/statement-runs",
  },
  sectionPurchases: {
    id: "shell.sidebar.section.purchases",
    defaultMessage: "Purchases",
    description: "Sidebar section (Z-02-T02)",
  },
  itemPurchasesOverview: {
    id: "shell.sidebar.item.purchasesOverview",
    defaultMessage: "Overview",
    description: "Sidebar page link: /o/:org/purchases",
  },
  itemPurchasesBills: {
    id: "shell.sidebar.item.purchasesBills",
    defaultMessage: "Bills",
    description: "Sidebar page link: /o/:org/purchases/bills",
  },
  itemPurchasesOrders: {
    id: "shell.sidebar.item.purchasesOrders",
    defaultMessage: "Purchase orders",
    description: "Sidebar page link: /o/:org/purchases/orders",
  },
  itemPurchasesCapture: {
    id: "shell.sidebar.item.purchasesCapture",
    defaultMessage: "Bill capture",
    description: "Sidebar page link: /o/:org/purchases/capture",
  },
  itemPurchasesCredits: {
    id: "shell.sidebar.item.purchasesCredits",
    defaultMessage: "Supplier credits",
    description: "Sidebar page link: /o/:org/purchases/supplier-credits",
  },
  itemPurchasesBatches: {
    id: "shell.sidebar.item.purchasesBatches",
    defaultMessage: "Payment batches",
    description: "Sidebar page link: /o/:org/purchases/payment-batches",
  },
  itemPurchasesRecurring: {
    id: "shell.sidebar.item.purchasesRecurring",
    defaultMessage: "Recurring bills",
    description: "Sidebar page link: /o/:org/purchases/recurring-bills",
  },
  itemPurchasesCheques: {
    id: "shell.sidebar.item.purchasesCheques",
    defaultMessage: "Cheques",
    description: "Sidebar page link: /o/:org/purchases/cheques",
  },
  itemPurchasesCommitments: {
    id: "shell.sidebar.item.purchasesCommitments",
    defaultMessage: "Commitments",
    description: "Sidebar page link: /o/:org/purchases/commitments",
  },
  sectionBanking: {
    id: "shell.sidebar.section.banking",
    defaultMessage: "Banking",
    description: "Sidebar section (Z-02-T02)",
  },
  itemBankingAccounts: {
    id: "shell.sidebar.item.bankingAccounts",
    defaultMessage: "Bank accounts",
    description: "Sidebar page link: /o/:org/banking",
  },
  itemBankingSpend: {
    id: "shell.sidebar.item.bankingSpend",
    defaultMessage: "Spend money",
    description: "Sidebar page link: /o/:org/banking/spend",
  },
  itemBankingReceive: {
    id: "shell.sidebar.item.bankingReceive",
    defaultMessage: "Receive money",
    description: "Sidebar page link: /o/:org/banking/receive",
  },
  itemBankingTransfer: {
    id: "shell.sidebar.item.bankingTransfer",
    defaultMessage: "Transfers",
    description: "Sidebar page link: /o/:org/banking/transfer",
  },
  itemBankingRules: {
    id: "shell.sidebar.item.bankingRules",
    defaultMessage: "Bank rules",
    description: "Sidebar page link: /o/:org/banking/rules",
  },
  sectionContacts: {
    id: "shell.sidebar.section.contacts",
    defaultMessage: "Contacts",
    description: "Sidebar section (Z-02-T02)",
  },
  itemContacts: {
    id: "shell.sidebar.item.contacts",
    defaultMessage: "Contacts",
    description: "Sidebar page link: /o/:org/contacts",
  },
  sectionAccounting: {
    id: "shell.sidebar.section.accounting",
    defaultMessage: "Accounting",
    description: "Sidebar section (Z-02-T02)",
  },
  itemAccountingCoa: {
    id: "shell.sidebar.item.accountingCoa",
    defaultMessage: "Chart of accounts",
    description: "Sidebar page link: /o/:org/accounting/chart-of-accounts",
  },
  itemAccountingJournals: {
    id: "shell.sidebar.item.accountingJournals",
    defaultMessage: "Journals",
    description: "Sidebar page link: /o/:org/accounting/journals",
  },
  itemAccountingRecurring: {
    id: "shell.sidebar.item.accountingRecurring",
    defaultMessage: "Recurring journals",
    description: "Sidebar page link: /o/:org/accounting/journals/recurring",
  },
  itemAccountingClose: {
    id: "shell.sidebar.item.accountingClose",
    defaultMessage: "Period close",
    description: "Sidebar page link: /o/:org/accounting/period-close",
  },
  itemAccountingAssurance: {
    id: "shell.sidebar.item.accountingAssurance",
    defaultMessage: "Assurance",
    description: "Sidebar page link: /o/:org/accounting/assurance",
  },
  itemAccountingRecode: {
    id: "shell.sidebar.item.accountingRecode",
    defaultMessage: "Find and recode",
    description: "Sidebar page link: /o/:org/accounting/recode",
  },
  itemAccountingBudgets: {
    id: "shell.sidebar.item.accountingBudgets",
    defaultMessage: "Budgets",
    description: "Sidebar page link: /o/:org/accounting/budgets",
  },
  itemAccountingSheets: {
    id: "shell.sidebar.item.accountingSheets",
    defaultMessage: "Sheets",
    description: "Sidebar page link: /o/:org/accounting/sheets",
  },
  itemAccountingAssets: {
    id: "shell.sidebar.item.accountingAssets",
    defaultMessage: "Fixed assets",
    description: "Sidebar page link: /o/:org/accounting/fixed-assets",
  },
  itemAccountingDepreciation: {
    id: "shell.sidebar.item.accountingDepreciation",
    defaultMessage: "Depreciation runs",
    description: "Sidebar page link: /o/:org/accounting/fixed-assets/depreciation-runs",
  },
  itemAccountingContinuity: {
    id: "shell.sidebar.item.accountingContinuity",
    defaultMessage: "Asset continuity",
    description: "Sidebar page link: /o/:org/accounting/fixed-assets/continuity",
  },
  itemAccountingTemplates: {
    id: "shell.sidebar.item.accountingTemplates",
    defaultMessage: "Depreciation templates",
    description: "Sidebar page link: /o/:org/accounting/fixed-assets/templates",
  },
  itemAccountingConversion: {
    id: "shell.sidebar.item.accountingConversion",
    defaultMessage: "Conversion balances",
    description: "Sidebar page link: /o/:org/accounting/conversion",
  },
  sectionTax: {
    id: "shell.sidebar.section.tax",
    defaultMessage: "Tax",
    description: "Sidebar section (Z-02-T02)",
  },
  itemTaxReturns: {
    id: "shell.sidebar.item.taxReturns",
    defaultMessage: "Sales tax returns",
    description: "Sidebar page link: /o/:org/tax/returns",
  },
  itemTaxCorporate: {
    id: "shell.sidebar.item.taxCorporate",
    defaultMessage: "Corporate tax",
    description: "Sidebar page link: /o/:org/tax/corporate",
  },
  itemTaxCca: {
    id: "shell.sidebar.item.taxCca",
    defaultMessage: "Capital cost allowance",
    description: "Sidebar page link: /o/:org/tax/cca",
  },
  itemTaxGifi: {
    id: "shell.sidebar.item.taxGifi",
    defaultMessage: "GIFI",
    description: "Sidebar page link: /o/:org/tax/gifi",
  },
  itemTaxPayments: {
    id: "shell.sidebar.item.taxPayments",
    defaultMessage: "Tax payments",
    description: "Sidebar page link: /o/:org/tax/payments",
  },
  sectionInventory: {
    id: "shell.sidebar.section.inventory",
    defaultMessage: "Inventory",
    description: "Sidebar section (Z-02-T02)",
  },
  itemInventoryItems: {
    id: "shell.sidebar.item.inventoryItems",
    defaultMessage: "Items",
    description: "Sidebar page link: /o/:org/inventory/items",
  },
  itemInventoryUnits: {
    id: "shell.sidebar.item.inventoryUnits",
    defaultMessage: "Units",
    description: "Sidebar page link: /o/:org/inventory/units",
  },
  itemInventoryLocations: {
    id: "shell.sidebar.item.inventoryLocations",
    defaultMessage: "Locations",
    description: "Sidebar page link: /o/:org/inventory/locations",
  },
  itemInventoryPrices: {
    id: "shell.sidebar.item.inventoryPrices",
    defaultMessage: "Price lists",
    description: "Sidebar page link: /o/:org/inventory/price-lists",
  },
  itemInventoryStock: {
    id: "shell.sidebar.item.inventoryStock",
    defaultMessage: "Stock on hand",
    description: "Sidebar page link: /o/:org/inventory/stock",
  },
  itemInventoryMovements: {
    id: "shell.sidebar.item.inventoryMovements",
    defaultMessage: "Stock movements",
    description: "Sidebar page link: /o/:org/inventory/movements",
  },
  itemInventoryAdjustments: {
    id: "shell.sidebar.item.inventoryAdjustments",
    defaultMessage: "Adjustments",
    description: "Sidebar page link: /o/:org/inventory/adjustments",
  },
  itemInventoryTransfers: {
    id: "shell.sidebar.item.inventoryTransfers",
    defaultMessage: "Transfers",
    description: "Sidebar page link: /o/:org/inventory/transfers",
  },
  itemInventoryTakes: {
    id: "shell.sidebar.item.inventoryTakes",
    defaultMessage: "Stock takes",
    description: "Sidebar page link: /o/:org/inventory/stock-takes",
  },
  itemInventoryTrace: {
    id: "shell.sidebar.item.inventoryTrace",
    defaultMessage: "Traceability",
    description: "Sidebar page link: /o/:org/inventory/trace",
  },
  itemInventoryReorder: {
    id: "shell.sidebar.item.inventoryReorder",
    defaultMessage: "Reorder planning",
    description: "Sidebar page link: /o/:org/inventory/reorder",
  },
  itemInventoryEoq: {
    id: "shell.sidebar.item.inventoryEoq",
    defaultMessage: "Economic order quantity",
    description: "Sidebar page link: /o/:org/inventory/eoq",
  },
  itemInventoryBest: {
    id: "shell.sidebar.item.inventoryBest",
    defaultMessage: "Best sellers",
    description: "Sidebar page link: /o/:org/inventory/analytics/best-sellers",
  },
  itemInventoryMargins: {
    id: "shell.sidebar.item.inventoryMargins",
    defaultMessage: "Margins",
    description: "Sidebar page link: /o/:org/inventory/analytics/margins",
  },
  itemInventoryMovementAnalysis: {
    id: "shell.sidebar.item.inventoryMovementAnalysis",
    defaultMessage: "Movement analysis",
    description: "Sidebar page link: /o/:org/inventory/analytics/movement",
  },
  itemInventoryScenarios: {
    id: "shell.sidebar.item.inventoryScenarios",
    defaultMessage: "Pricing scenarios",
    description: "Sidebar page link: /o/:org/inventory/pricing/scenarios",
  },
  sectionPayroll: {
    id: "shell.sidebar.section.payroll",
    defaultMessage: "Payroll",
    description: "Sidebar section (Z-02-T02)",
  },
  itemPayrollRuns: {
    id: "shell.sidebar.item.payrollRuns",
    defaultMessage: "Pay runs",
    description: "Sidebar page link: /o/:org/payroll/runs",
  },
  itemPayrollRegister: {
    id: "shell.sidebar.item.payrollRegister",
    defaultMessage: "Payroll register",
    description: "Sidebar page link: /o/:org/payroll/register",
  },
  itemPayrollRemittances: {
    id: "shell.sidebar.item.payrollRemittances",
    defaultMessage: "Remittances",
    description: "Sidebar page link: /o/:org/payroll/remittances",
  },
  itemPayrollRoe: {
    id: "shell.sidebar.item.payrollRoe",
    defaultMessage: "Records of employment",
    description: "Sidebar page link: /o/:org/payroll/roe",
  },
  itemPayrollYearEnd: {
    id: "shell.sidebar.item.payrollYearEnd",
    defaultMessage: "Year-end slips",
    description: "Sidebar page link: /o/:org/payroll/year-end",
  },
  itemPayrollT5: {
    id: "shell.sidebar.item.payrollT5",
    defaultMessage: "T5 slips",
    description: "Sidebar page link: /o/:org/payroll/year-end/t5",
  },
  sectionPeople: {
    id: "shell.sidebar.section.people",
    defaultMessage: "People",
    description: "Sidebar section (Z-02-T02)",
  },
  itemPeopleEmployees: {
    id: "shell.sidebar.item.peopleEmployees",
    defaultMessage: "Employees",
    description: "Sidebar page link: /o/:org/people/employees",
  },
  itemPeopleDepartments: {
    id: "shell.sidebar.item.peopleDepartments",
    defaultMessage: "Departments",
    description: "Sidebar page link: /o/:org/people/departments",
  },
  itemPeopleOrgChart: {
    id: "shell.sidebar.item.peopleOrgChart",
    defaultMessage: "Org chart",
    description: "Sidebar page link: /o/:org/people/org-chart",
  },
  itemPeopleHrDocuments: {
    id: "shell.sidebar.item.peopleHrDocuments",
    defaultMessage: "HR documents",
    description: "Sidebar page link: /o/:org/people/hr-documents",
  },
  itemPeoplePolicies: {
    id: "shell.sidebar.item.peoplePolicies",
    defaultMessage: "Policies",
    description: "Sidebar page link: /o/:org/people/policies",
  },
  itemPeopleLeave: {
    id: "shell.sidebar.item.peopleLeave",
    defaultMessage: "Leave",
    description: "Sidebar page link: /o/:org/people/leave",
  },
  itemPeopleLeaveApprovals: {
    id: "shell.sidebar.item.peopleLeaveApprovals",
    defaultMessage: "Leave approvals",
    description: "Sidebar page link: /o/:org/people/leave/approvals",
  },
  sectionMe: {
    id: "shell.sidebar.section.me",
    defaultMessage: "My workspace",
    description: "Sidebar section (Z-02-T02)",
  },
  itemMeHome: {
    id: "shell.sidebar.item.meHome",
    defaultMessage: "Overview",
    description: "Sidebar page link: /o/:org/me",
  },
  itemMePay: {
    id: "shell.sidebar.item.mePay",
    defaultMessage: "My pay",
    description: "Sidebar page link: /o/:org/me/pay",
  },
  itemMeSlips: {
    id: "shell.sidebar.item.meSlips",
    defaultMessage: "My slips",
    description: "Sidebar page link: /o/:org/me/slips",
  },
  itemMeClaims: {
    id: "shell.sidebar.item.meClaims",
    defaultMessage: "My claims",
    description: "Sidebar page link: /o/:org/me/claims",
  },
  itemMeLeave: {
    id: "shell.sidebar.item.meLeave",
    defaultMessage: "My leave",
    description: "Sidebar page link: /o/:org/me/leave",
  },
  itemMeTimesheets: {
    id: "shell.sidebar.item.meTimesheets",
    defaultMessage: "My timesheets",
    description: "Sidebar page link: /o/:org/me/timesheets",
  },
  itemMeProfile: {
    id: "shell.sidebar.item.meProfile",
    defaultMessage: "My profile",
    description: "Sidebar page link: /o/:org/me/profile",
  },
  sectionProjects: {
    id: "shell.sidebar.section.projects",
    defaultMessage: "Projects",
    description: "Sidebar section (Z-02-T02)",
  },
  itemProjectsList: {
    id: "shell.sidebar.item.projectsList",
    defaultMessage: "Projects",
    description: "Sidebar page link: /o/:org/projects",
  },
  itemProjectsTimesheets: {
    id: "shell.sidebar.item.projectsTimesheets",
    defaultMessage: "Timesheets",
    description: "Sidebar page link: /o/:org/projects/timesheets",
  },
  itemProjectsApprovals: {
    id: "shell.sidebar.item.projectsApprovals",
    defaultMessage: "Time approvals",
    description: "Sidebar page link: /o/:org/projects/time-approvals",
  },
  sectionFinance: {
    id: "shell.sidebar.section.finance",
    defaultMessage: "Finance",
    description: "Sidebar section (Z-02-T02)",
  },
  itemFinanceLoans: {
    id: "shell.sidebar.item.financeLoans",
    defaultMessage: "Loans",
    description: "Sidebar page link: /o/:org/finance/loans",
  },
  itemFinanceCreditTerms: {
    id: "shell.sidebar.item.financeCreditTerms",
    defaultMessage: "Credit terms",
    description: "Sidebar page link: /o/:org/finance/credit-terms",
  },
  sectionReports: {
    id: "shell.sidebar.section.reports",
    defaultMessage: "Reports",
    description: "Sidebar section (Z-02-T02)",
  },
  itemReportsHome: {
    id: "shell.sidebar.item.reportsHome",
    defaultMessage: "All reports",
    description: "Sidebar page link: /o/:org/reports",
  },
  itemReportsKpis: {
    id: "shell.sidebar.item.reportsKpis",
    defaultMessage: "KPIs",
    description: "Sidebar page link: /o/:org/reports/kpis",
  },
  itemReportsPacks: {
    id: "shell.sidebar.item.reportsPacks",
    defaultMessage: "Report packs",
    description: "Sidebar page link: /o/:org/reports/packs",
  },
  sectionDocuments: {
    id: "shell.sidebar.section.documents",
    defaultMessage: "Documents",
    description: "Sidebar section (Z-02-T02)",
  },
  itemDocumentsLibrary: {
    id: "shell.sidebar.item.documentsLibrary",
    defaultMessage: "Document library",
    description: "Sidebar page link: /o/:org/documents",
  },
  itemDocumentsRequests: {
    id: "shell.sidebar.item.documentsRequests",
    defaultMessage: "Document requests",
    description: "Sidebar page link: /o/:org/document-requests",
  },
  sectionSettings: {
    id: "shell.sidebar.section.settings",
    defaultMessage: "Settings",
    description: "Sidebar section (Z-02-T02)",
  },
  itemSettings: {
    id: "shell.sidebar.item.settings",
    defaultMessage: "Settings",
    description: "Sidebar page link: /o/:org/settings/general",
  },
});

export const sidebarChrome = defineMessages({
  collapse: {
    id: "shell.sidebar.collapse",
    defaultMessage: "Collapse sidebar",
    description: "Button folding the sidebar into the icon rail",
  },
  expand: {
    id: "shell.sidebar.expand",
    defaultMessage: "Expand sidebar",
    description: "Button unfolding the sidebar from the icon rail",
  },
  favourites: {
    id: "shell.sidebar.favourites",
    defaultMessage: "Favourites",
    description: "Sidebar heading: pages the person starred",
  },
  recent: {
    id: "shell.sidebar.recent",
    defaultMessage: "Recently visited",
    description: "Sidebar heading: pages recently opened in this organisation",
  },
  addFavourite: {
    id: "shell.sidebar.addFavourite",
    defaultMessage: "Add {page} to favourites",
    description: "Star button in the top bar (current page)",
  },
  removeFavourite: {
    id: "shell.sidebar.removeFavourite",
    defaultMessage: "Remove {page} from favourites",
    description: "Star button in the top bar when the page is a favourite",
  },
  appearance: {
    id: "shell.sidebar.appearance",
    defaultMessage: "Appearance",
    description: "Account menu group: light, dark or system appearance",
  },
  appearanceLight: {
    id: "shell.sidebar.appearanceLight",
    defaultMessage: "Light",
    description: "Appearance option",
  },
  appearanceDark: {
    id: "shell.sidebar.appearanceDark",
    defaultMessage: "Dark",
    description: "Appearance option",
  },
  appearanceSystem: {
    id: "shell.sidebar.appearanceSystem",
    defaultMessage: "Match my device",
    description: "Appearance option: follow the operating system",
  },
});

export const SIDEBAR: readonly SidebarSectionEntry[] = [
  {
    id: "home",
    icon: "home",
    label: sidebarLabels.sectionHome,
    items: [
      { id: "home", modulePath: "home", label: sidebarLabels.itemHome },
      { id: "approvals", modulePath: "approvals", label: sidebarLabels.itemApprovals },
    ],
  },
  {
    id: "sales",
    icon: "sales",
    label: sidebarLabels.sectionSales,
    items: [
      { id: "sales-overview", modulePath: "sales", label: sidebarLabels.itemSalesOverview },
      {
        id: "sales-invoices",
        modulePath: "sales/invoices",
        label: sidebarLabels.itemSalesInvoices,
      },
      { id: "sales-quotes", modulePath: "sales/quotes", label: sidebarLabels.itemSalesQuotes },
      {
        id: "sales-payments",
        modulePath: "sales/payments",
        label: sidebarLabels.itemSalesPayments,
      },
      {
        id: "sales-recurring",
        modulePath: "sales/recurring-invoices",
        label: sidebarLabels.itemSalesRecurring,
      },
      {
        id: "sales-credits",
        modulePath: "sales/customer-credits",
        label: sidebarLabels.itemSalesCredits,
      },
      {
        id: "sales-refunds",
        modulePath: "sales/refunds-disputes",
        label: sidebarLabels.itemSalesRefunds,
      },
      {
        id: "sales-reminders",
        modulePath: "sales/reminders",
        label: sidebarLabels.itemSalesReminders,
      },
      {
        id: "sales-statements",
        modulePath: "sales/statement-runs",
        label: sidebarLabels.itemSalesStatements,
      },
    ],
  },
  {
    id: "purchases",
    icon: "purchases",
    label: sidebarLabels.sectionPurchases,
    items: [
      {
        id: "purchases-overview",
        modulePath: "purchases",
        label: sidebarLabels.itemPurchasesOverview,
      },
      {
        id: "purchases-bills",
        modulePath: "purchases/bills",
        label: sidebarLabels.itemPurchasesBills,
      },
      {
        id: "purchases-orders",
        modulePath: "purchases/orders",
        label: sidebarLabels.itemPurchasesOrders,
      },
      {
        id: "purchases-capture",
        modulePath: "purchases/capture",
        label: sidebarLabels.itemPurchasesCapture,
      },
      {
        id: "purchases-credits",
        modulePath: "purchases/supplier-credits",
        label: sidebarLabels.itemPurchasesCredits,
      },
      {
        id: "purchases-batches",
        modulePath: "purchases/payment-batches",
        label: sidebarLabels.itemPurchasesBatches,
      },
      {
        id: "purchases-recurring",
        modulePath: "purchases/recurring-bills",
        label: sidebarLabels.itemPurchasesRecurring,
      },
      {
        id: "purchases-cheques",
        modulePath: "purchases/cheques",
        label: sidebarLabels.itemPurchasesCheques,
      },
      {
        id: "purchases-commitments",
        modulePath: "purchases/commitments",
        label: sidebarLabels.itemPurchasesCommitments,
      },
    ],
  },
  {
    id: "banking",
    icon: "banking",
    label: sidebarLabels.sectionBanking,
    items: [
      { id: "banking-accounts", modulePath: "banking", label: sidebarLabels.itemBankingAccounts },
      { id: "banking-spend", modulePath: "banking/spend", label: sidebarLabels.itemBankingSpend },
      {
        id: "banking-receive",
        modulePath: "banking/receive",
        label: sidebarLabels.itemBankingReceive,
      },
      {
        id: "banking-transfer",
        modulePath: "banking/transfer",
        label: sidebarLabels.itemBankingTransfer,
      },
      { id: "banking-rules", modulePath: "banking/rules", label: sidebarLabels.itemBankingRules },
    ],
  },
  {
    id: "contacts",
    icon: "contacts",
    label: sidebarLabels.sectionContacts,
    items: [{ id: "contacts", modulePath: "contacts", label: sidebarLabels.itemContacts }],
  },
  {
    id: "accounting",
    icon: "accounting",
    label: sidebarLabels.sectionAccounting,
    items: [
      {
        id: "accounting-coa",
        modulePath: "accounting/chart-of-accounts",
        label: sidebarLabels.itemAccountingCoa,
      },
      {
        id: "accounting-journals",
        modulePath: "accounting/journals",
        label: sidebarLabels.itemAccountingJournals,
      },
      {
        id: "accounting-recurring",
        modulePath: "accounting/journals/recurring",
        label: sidebarLabels.itemAccountingRecurring,
      },
      {
        id: "accounting-close",
        modulePath: "accounting/period-close",
        label: sidebarLabels.itemAccountingClose,
      },
      {
        id: "accounting-assurance",
        modulePath: "accounting/assurance",
        label: sidebarLabels.itemAccountingAssurance,
      },
      {
        id: "accounting-recode",
        modulePath: "accounting/recode",
        label: sidebarLabels.itemAccountingRecode,
      },
      {
        id: "accounting-budgets",
        modulePath: "accounting/budgets",
        label: sidebarLabels.itemAccountingBudgets,
      },
      {
        id: "accounting-sheets",
        modulePath: "accounting/sheets",
        label: sidebarLabels.itemAccountingSheets,
      },
      {
        id: "accounting-assets",
        modulePath: "accounting/fixed-assets",
        label: sidebarLabels.itemAccountingAssets,
      },
      {
        id: "accounting-depreciation",
        modulePath: "accounting/fixed-assets/depreciation-runs",
        label: sidebarLabels.itemAccountingDepreciation,
      },
      {
        id: "accounting-continuity",
        modulePath: "accounting/fixed-assets/continuity",
        label: sidebarLabels.itemAccountingContinuity,
      },
      {
        id: "accounting-templates",
        modulePath: "accounting/fixed-assets/templates",
        label: sidebarLabels.itemAccountingTemplates,
      },
      {
        id: "accounting-conversion",
        modulePath: "accounting/conversion",
        label: sidebarLabels.itemAccountingConversion,
      },
    ],
  },
  {
    id: "tax",
    icon: "tax",
    label: sidebarLabels.sectionTax,
    items: [
      { id: "tax-returns", modulePath: "tax/returns", label: sidebarLabels.itemTaxReturns },
      { id: "tax-corporate", modulePath: "tax/corporate", label: sidebarLabels.itemTaxCorporate },
      { id: "tax-cca", modulePath: "tax/cca", label: sidebarLabels.itemTaxCca },
      { id: "tax-gifi", modulePath: "tax/gifi", label: sidebarLabels.itemTaxGifi },
      { id: "tax-payments", modulePath: "tax/payments", label: sidebarLabels.itemTaxPayments },
    ],
  },
  {
    id: "inventory",
    icon: "inventory",
    label: sidebarLabels.sectionInventory,
    items: [
      {
        id: "inventory-items",
        modulePath: "inventory/items",
        label: sidebarLabels.itemInventoryItems,
      },
      {
        id: "inventory-units",
        modulePath: "inventory/units",
        label: sidebarLabels.itemInventoryUnits,
      },
      {
        id: "inventory-locations",
        modulePath: "inventory/locations",
        label: sidebarLabels.itemInventoryLocations,
      },
      {
        id: "inventory-prices",
        modulePath: "inventory/price-lists",
        label: sidebarLabels.itemInventoryPrices,
      },
      {
        id: "inventory-stock",
        modulePath: "inventory/stock",
        label: sidebarLabels.itemInventoryStock,
      },
      {
        id: "inventory-movements",
        modulePath: "inventory/movements",
        label: sidebarLabels.itemInventoryMovements,
      },
      {
        id: "inventory-adjustments",
        modulePath: "inventory/adjustments",
        label: sidebarLabels.itemInventoryAdjustments,
      },
      {
        id: "inventory-transfers",
        modulePath: "inventory/transfers",
        label: sidebarLabels.itemInventoryTransfers,
      },
      {
        id: "inventory-takes",
        modulePath: "inventory/stock-takes",
        label: sidebarLabels.itemInventoryTakes,
      },
      {
        id: "inventory-trace",
        modulePath: "inventory/trace",
        label: sidebarLabels.itemInventoryTrace,
      },
      {
        id: "inventory-reorder",
        modulePath: "inventory/reorder",
        label: sidebarLabels.itemInventoryReorder,
      },
      { id: "inventory-eoq", modulePath: "inventory/eoq", label: sidebarLabels.itemInventoryEoq },
      {
        id: "inventory-best",
        modulePath: "inventory/analytics/best-sellers",
        label: sidebarLabels.itemInventoryBest,
      },
      {
        id: "inventory-margins",
        modulePath: "inventory/analytics/margins",
        label: sidebarLabels.itemInventoryMargins,
      },
      {
        id: "inventory-movement-analysis",
        modulePath: "inventory/analytics/movement",
        label: sidebarLabels.itemInventoryMovementAnalysis,
      },
      {
        id: "inventory-scenarios",
        modulePath: "inventory/pricing/scenarios",
        label: sidebarLabels.itemInventoryScenarios,
      },
    ],
  },
  {
    id: "payroll",
    icon: "payroll",
    label: sidebarLabels.sectionPayroll,
    items: [
      { id: "payroll-runs", modulePath: "payroll/runs", label: sidebarLabels.itemPayrollRuns },
      {
        id: "payroll-register",
        modulePath: "payroll/register",
        label: sidebarLabels.itemPayrollRegister,
      },
      {
        id: "payroll-remittances",
        modulePath: "payroll/remittances",
        label: sidebarLabels.itemPayrollRemittances,
      },
      { id: "payroll-roe", modulePath: "payroll/roe", label: sidebarLabels.itemPayrollRoe },
      {
        id: "payroll-year-end",
        modulePath: "payroll/year-end",
        label: sidebarLabels.itemPayrollYearEnd,
      },
      { id: "payroll-t5", modulePath: "payroll/year-end/t5", label: sidebarLabels.itemPayrollT5 },
    ],
  },
  {
    id: "people",
    icon: "people",
    label: sidebarLabels.sectionPeople,
    items: [
      {
        id: "people-employees",
        modulePath: "people/employees",
        label: sidebarLabels.itemPeopleEmployees,
      },
      {
        id: "people-departments",
        modulePath: "people/departments",
        label: sidebarLabels.itemPeopleDepartments,
      },
      {
        id: "people-org-chart",
        modulePath: "people/org-chart",
        label: sidebarLabels.itemPeopleOrgChart,
      },
      {
        id: "people-hr-documents",
        modulePath: "people/hr-documents",
        label: sidebarLabels.itemPeopleHrDocuments,
      },
      {
        id: "people-policies",
        modulePath: "people/policies",
        label: sidebarLabels.itemPeoplePolicies,
      },
      { id: "people-leave", modulePath: "people/leave", label: sidebarLabels.itemPeopleLeave },
      {
        id: "people-leave-approvals",
        modulePath: "people/leave/approvals",
        label: sidebarLabels.itemPeopleLeaveApprovals,
      },
    ],
  },
  {
    id: "me",
    icon: "me",
    label: sidebarLabels.sectionMe,
    items: [
      { id: "me-home", modulePath: "me", label: sidebarLabels.itemMeHome },
      { id: "me-pay", modulePath: "me/pay", label: sidebarLabels.itemMePay },
      { id: "me-slips", modulePath: "me/slips", label: sidebarLabels.itemMeSlips },
      { id: "me-claims", modulePath: "me/claims", label: sidebarLabels.itemMeClaims },
      { id: "me-leave", modulePath: "me/leave", label: sidebarLabels.itemMeLeave },
      { id: "me-timesheets", modulePath: "me/timesheets", label: sidebarLabels.itemMeTimesheets },
      { id: "me-profile", modulePath: "me/profile", label: sidebarLabels.itemMeProfile },
    ],
  },
  {
    id: "projects",
    icon: "projects",
    label: sidebarLabels.sectionProjects,
    items: [
      { id: "projects-list", modulePath: "projects", label: sidebarLabels.itemProjectsList },
      {
        id: "projects-timesheets",
        modulePath: "projects/timesheets",
        label: sidebarLabels.itemProjectsTimesheets,
      },
      {
        id: "projects-approvals",
        modulePath: "projects/time-approvals",
        label: sidebarLabels.itemProjectsApprovals,
      },
    ],
  },
  {
    id: "finance",
    icon: "finance",
    label: sidebarLabels.sectionFinance,
    items: [
      { id: "finance-loans", modulePath: "finance/loans", label: sidebarLabels.itemFinanceLoans },
      {
        id: "finance-credit-terms",
        modulePath: "finance/credit-terms",
        label: sidebarLabels.itemFinanceCreditTerms,
      },
    ],
  },
  {
    id: "reports",
    icon: "reports",
    label: sidebarLabels.sectionReports,
    items: [
      { id: "reports-home", modulePath: "reports", label: sidebarLabels.itemReportsHome },
      { id: "reports-kpis", modulePath: "reports/kpis", label: sidebarLabels.itemReportsKpis },
      { id: "reports-packs", modulePath: "reports/packs", label: sidebarLabels.itemReportsPacks },
    ],
  },
  {
    id: "documents",
    icon: "documents",
    label: sidebarLabels.sectionDocuments,
    items: [
      {
        id: "documents-library",
        modulePath: "documents",
        label: sidebarLabels.itemDocumentsLibrary,
      },
      {
        id: "documents-requests",
        modulePath: "document-requests",
        label: sidebarLabels.itemDocumentsRequests,
      },
    ],
  },
  {
    id: "settings",
    icon: "settings",
    label: sidebarLabels.sectionSettings,
    items: [
      {
        id: "settings",
        modulePath: "settings/general",
        match: "settings",
        label: sidebarLabels.itemSettings,
      },
    ],
  },
];

/** Registry module owning a page (`sales/invoices` → `sales`), for its feature key. */
function owningModule(modulePath: string) {
  const parts = modulePath.split("/");
  for (let n = parts.length; n > 0; n--) {
    const found = findOrgModule(parts.slice(0, n).join("/"));
    if (found) return found;
  }
  return undefined;
}

/** The sidebar item of a page: the longest item path containing it (`sales/invoices/7` → Invoices). */
export function sidebarItemFor(pagePath: string): SidebarItemEntry | undefined {
  const path = pagePath.replace(/^\/+|\/+$/g, "");
  let best: SidebarItemEntry | undefined;
  for (const section of SIDEBAR) {
    for (const item of section.items) {
      const base = item.match ?? item.modulePath;
      const hit = path === base || path.startsWith(`${base}/`);
      if (hit && (!best || base.length > (best.match ?? best.modulePath).length)) best = item;
    }
  }
  return best;
}

export interface SidebarSectionLink {
  id: string;
  label: string;
  icon: NavIconName;
  items: NavLink[];
}

/**
 * Sidebar sections for an organisation (Z-02-T02): every page link with the current page marked
 * (`currentPath` is the page below `/o/:org/`), gated modules locked — never hidden, the link still
 * opens the locked panel (U-03-T11, gap-14) — and attention badges by item id.
 *
 * `allowed` (the person's permissions, `routing/permissions.ts`) leaves out the pages their role
 * can't open — unlike a package lock, nothing they could do about those — and a section left
 * with no page is not listed at all.
 */
export function sidebarNav(
  fm: FormatMessage,
  org: string,
  currentPath?: string,
  feature?: FeatureLookup,
  badges: NavBadges = {},
  allowed?: (entry: SidebarItemEntry) => boolean,
): SidebarSectionLink[] {
  const current = currentPath === undefined ? undefined : sidebarItemFor(currentPath);
  return SIDEBAR.map((section) => ({
    id: section.id,
    label: fm(section.label),
    icon: section.icon,
    items: section.items
      .filter((entry) => !allowed || allowed(entry))
      .map((entry) => {
        const link: NavLink = {
          id: entry.id,
          label: fm(entry.label),
          href: orgModuleUrl(org, entry.modulePath),
          current: entry === current,
        };
        const badge = badges[entry.id];
        if (badge && badge.count > 0) link.badge = badge;
        const key = owningModule(entry.modulePath)?.feature ?? CORE;
        const decision = feature && key !== CORE ? feature(key) : undefined;
        if (decision?.state === "gated") {
          const product = decision.productName ?? decision.product;
          link.locked = {
            label: product ? fm(labels.locked, { product }) : fm(labels.lockedUnknown),
          };
        }
        return link;
      }),
  })).filter((section) => section.items.length > 0);
}

/** Every sidebar link by id (favourites and recent pages are stored as ids). */
export function sidebarLinksById(sections: readonly SidebarSectionLink[]): Map<string, NavLink> {
  return new Map(sections.flatMap((section) => section.items.map((item) => [item.id, item])));
}
