import type { AppShellProps } from "./AppShell";

/** Sample shell props (Canadian sample data) shared by the stories and the tests. */
export const sampleShell: Omit<AppShellProps, "children"> = {
  labels: {
    skipToContent: "Skip to content",
    primaryNav: "Main",
    breadcrumbs: "Breadcrumbs",
    openMenu: "Open navigation",
    closeMenu: "Close navigation",
    mobileNav: "Navigation",
  },
  brand: { label: "Numo9 — Home", href: "/o/maple-leaf/home" },
  nav: [
    { id: "home", label: "Home", href: "/o/maple-leaf/home", current: true },
    { id: "contacts", label: "Contacts", href: "/o/maple-leaf/contacts" },
    { id: "accounting", label: "Accounting", href: "/o/maple-leaf/accounting/chart-of-accounts" },
    { id: "documents", label: "Documents", href: "/o/maple-leaf/documents" },
    { id: "settings", label: "Settings", href: "/o/maple-leaf/settings/general" },
  ],
  practiceNav: {
    label: "Practice",
    items: [
      { id: "directory", label: "Directory", href: "/p/abuodeh-cpa/directory" },
      { id: "dashboard", label: "Dashboard", href: "/p/abuodeh-cpa/dashboard" },
    ],
  },
  breadcrumbs: [
    { label: "Abuodeh CPA", href: "/p/abuodeh-cpa/directory" },
    { label: "Maple Leaf Supply Ltd.", href: "/o/maple-leaf/home" },
    { label: "Home" },
  ],
  notifications: { label: "Notifications, 3 unread", count: 3 },
  user: {
    label: "Account menu: Dana Lee",
    name: "Dana Lee",
    initials: "DL",
    items: [
      { id: "profile", label: "Profile", href: "/me/profile" },
      { id: "preferences", label: "Preferences", href: "/me/preferences" },
      { id: "logout", label: "Log out" },
    ],
  },
};

/** Grouped sidebar sample (Z-02-T02) for the stories: a few modules with their pages. */
export const sampleSections: NonNullable<AppShellProps["navSections"]> = [
  {
    id: "home",
    label: "Home",
    icon: "home",
    items: [
      { id: "home", label: "Dashboard", href: "/o/maple-leaf/home" },
      { id: "approvals", label: "Approvals", href: "/o/maple-leaf/approvals" },
    ],
  },
  {
    id: "sales",
    label: "Sales",
    icon: "sales",
    items: [
      { id: "sales-overview", label: "Overview", href: "/o/maple-leaf/sales" },
      {
        id: "sales-invoices",
        label: "Invoices",
        href: "/o/maple-leaf/sales/invoices",
        current: true,
      },
      { id: "sales-quotes", label: "Quotes", href: "/o/maple-leaf/sales/quotes" },
      { id: "sales-payments", label: "Customer payments", href: "/o/maple-leaf/sales/payments" },
    ],
  },
  {
    id: "purchases",
    label: "Purchases",
    icon: "purchases",
    items: [
      { id: "purchases-bills", label: "Bills", href: "/o/maple-leaf/purchases/bills" },
      { id: "purchases-orders", label: "Purchase orders", href: "/o/maple-leaf/purchases/orders" },
    ],
  },
  {
    id: "banking",
    label: "Banking",
    icon: "banking",
    items: [
      { id: "banking-accounts", label: "Bank accounts", href: "/o/maple-leaf/banking" },
      { id: "banking-rules", label: "Bank rules", href: "/o/maple-leaf/banking/rules" },
    ],
  },
  {
    id: "contacts",
    label: "Contacts",
    icon: "contacts",
    items: [{ id: "contacts", label: "Contacts", href: "/o/maple-leaf/contacts" }],
  },
  {
    id: "accounting",
    label: "Accounting",
    icon: "accounting",
    items: [
      { id: "coa", label: "Chart of accounts", href: "/o/maple-leaf/accounting/chart-of-accounts" },
      { id: "journals", label: "Journals", href: "/o/maple-leaf/accounting/journals" },
      {
        id: "assurance",
        label: "Assurance",
        href: "/o/maple-leaf/accounting/assurance",
        badge: { count: 3, label: "3 assurance findings need attention" },
      },
    ],
  },
  {
    id: "payroll",
    label: "Payroll",
    icon: "payroll",
    items: [
      {
        id: "payroll-runs",
        label: "Pay runs",
        href: "/o/maple-leaf/payroll/runs",
        locked: { label: "Payroll isn't in this organisation's package" },
      },
    ],
  },
  {
    id: "reports",
    label: "Reports",
    icon: "reports",
    items: [{ id: "reports", label: "All reports", href: "/o/maple-leaf/reports" }],
  },
  {
    id: "settings",
    label: "Settings",
    icon: "settings",
    items: [{ id: "settings", label: "Settings", href: "/o/maple-leaf/settings/general" }],
  },
];

export const sampleShellLabels: AppShellProps["labels"] = {
  ...sampleShell.labels,
  collapseSidebar: "Collapse sidebar",
  expandSidebar: "Expand sidebar",
  favourites: "Favourites",
  recent: "Recently visited",
};
