/**
 * Primary navigation of the organisation app (A-10-T05). Task-first modules that exist in Phase 0
 * (Phase 0 plan §3.2): Home · Contacts · Accounting · Documents · Settings. Each item opens a module
 * from the route registry; later deliverables add Sales, Purchases, Banking, Tax, Payroll,
 * Inventory and Reports here when their modules exist.
 *
 * Gated modules (U-03-T11): an item whose module's feature key isn't in the organisation's
 * package stays in the navigation, with a lock glyph and "<Product> isn't in this organisation's
 * package" as its tooltip. The link still opens the module, which shows its locked panel — the
 * item is never hidden and the route never redirects (gap-14).
 */
import type { FeatureDecision } from "@numo9/ui";

import { CORE } from "@/catalogue/features";
import { defineMessages, type FormatMessage, type MessageDescriptor } from "@/i18n";
import {
  findOrgModule,
  orgModuleUrl,
  practiceDirectoryUrl,
  practiceGroupsUrl,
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
    defaultMessage: "Groups & tags",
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
    defaultMessage: "Requests",
    description: "Practice navigation: the document requests sent to clients (O-03)",
  },
  practiceDeadlines: {
    id: "shell.practiceNav.deadlines",
    defaultMessage: "Deadlines",
    description: "Practice navigation: the deadline calendar (O-04)",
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
  const entries = [
    { id: "practice-home", label: labels.practiceHome, href: practiceHomeUrl(practice) },
    {
      id: "practice-directory",
      label: labels.practiceDirectory,
      href: practiceDirectoryUrl(practice),
    },
    { id: "practice-payroll", label: labels.practicePayroll, href: practicePayrollUrl(practice) },
    { id: "practice-groups", label: labels.practiceGroups, href: practiceGroupsUrl(practice) },
    { id: "practice-staff", label: labels.practiceStaff, href: practiceStaffUrl(practice) },
    {
      id: "practice-services",
      label: labels.practiceServices,
      href: practiceServicesUrl(practice),
    },
    {
      id: "practice-engagements",
      label: labels.practiceEngagements,
      href: practiceEngagementsUrl(practice),
    },
    {
      id: "practice-requests",
      label: labels.practiceRequests,
      href: practiceRequestsUrl(practice),
    },
    {
      id: "practice-deadlines",
      label: labels.practiceDeadlines,
      href: practiceDeadlinesUrl(practice),
    },
    {
      id: "practice-service-sales",
      label: labels.practiceServiceSales,
      href: practiceServiceSalesUrl(practice),
    },
    { id: "practice-tasks", label: labels.practiceTasks, href: practiceTasksUrl(practice) },
  ];
  const path = currentPath.replace(/\/+$/, "");
  return entries.map((entry) => ({
    id: entry.id,
    label: fm(entry.label),
    href: entry.href,
    current:
      entry.id === "practice-home"
        ? path === entry.href
        : path === entry.href || path.startsWith(`${entry.href}/`),
  }));
}
