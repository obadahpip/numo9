// Y-01-T20: which experience and which tabs a person gets in the active organisation (ADR-0023).
//
// - Owner, Admin, Sales, Purchasing (and the other organisation roles, and accountants who reach
//   the organisation through a practice) → the owner experience: Home, Sales, Capture, Approvals,
//   More.
// - Employee → the employee experience: Home, Pay, Requests, Time.
// - A member with an owner-side role who is also an employee of the organisation (GET
//   /api/v1/me/employee answers 200) → both, with the role switcher in the header.
//
// The role always comes from the server (`/api/v1/me/organisations` membership). Y-02-T46: the
// limited roles' tabs come from the member's permissions (`GET /api/v1/o/{org}/my-permissions`,
// the A-03 catalogue keys); while they load (or if they fail) the system role's defaults apply.
// The API still refuses what a role may not do (403 → PermissionScreen).
import type { IconName } from "@/ui";
import type { Experience } from "@/shell/prefs";
import type { OrgRole } from "@/state";

import type { MyOrganisation } from "./organisations";

export type { Experience };

/** Route names of the tabs (files in app/(owner)/ and app/(employee)/). */
export type OwnerTab = "home" | "sales" | "capture" | "approvals" | "more";
export type EmployeeTab = "me" | "pay" | "requests" | "time";
export type TabName = OwnerTab | EmployeeTab;

export interface TabSpec {
  /** The route file name in the experience's group. */
  name: TabName;
  /** Label key in `mobileShell.tabs`. */
  labelKey: string;
  icon: IconName;
  /** The centre, raised action (Capture). */
  raised?: boolean;
}

export const OWNER_TABS: readonly TabSpec[] = [
  { name: "home", labelKey: "home", icon: "home" },
  { name: "sales", labelKey: "sales", icon: "sales" },
  { name: "capture", labelKey: "capture", icon: "camera", raised: true },
  { name: "approvals", labelKey: "approvals", icon: "approvals" },
  { name: "more", labelKey: "more", icon: "more" },
];

export const EMPLOYEE_TABS: readonly TabSpec[] = [
  { name: "me", labelKey: "home", icon: "home" },
  { name: "pay", labelKey: "pay", icon: "wallet" },
  { name: "requests", labelKey: "requests", icon: "inbox" },
  { name: "time", labelKey: "time", icon: "clock" },
];

/** The first route of each experience (where "/" sends the person). */
export const EXPERIENCE_HOME: Record<Experience, "/home" | "/me"> = {
  owner: "/home",
  employee: "/me",
};

/**
 * Permission keys (A-03 catalogue, backend numo9.rbac) that open each owner tab — any one of them.
 * Home and More are everyone's. Sales: invoices; Capture: receipts / own expenses; Approvals: an
 * approve permission of a kind the approvals inbox lists (bills, expense claims, purchase orders,
 * journals, pay runs, leave, time, tax payments) — not `sales.invoices.approve` (a sales clerk's
 * own invoice approval happens on the invoice, not in the inbox).
 */
export const TAB_PERMISSIONS: Readonly<Partial<Record<OwnerTab, readonly string[]>>> = {
  sales: ["sales.invoices.view", "sales.quotes.view"],
  capture: ["documents.capture.view", "purchases.expenses.own"],
  approvals: [
    "purchases.bills.approve",
    "purchases.expenses.approve",
    "purchases.orders.approve",
    "accounting.journals.approve",
    "payroll.runs.approve",
    "hr.leave.approve",
    "accounting.time.approve",
    "tax.payments.approve",
  ],
};

/**
 * The system roles' tabs while the permissions are unknown (backend numo9.rbac.system_roles):
 * Sales → Sales + Capture (no Approvals); Purchasing → Capture + Approvals (no Sales).
 */
const ROLE_HIDES: Readonly<Partial<Record<OrgRole, readonly OwnerTab[]>>> = {
  sales: ["approvals"],
  purchasing: ["sales"],
};

/**
 * The tabs a role sees in an experience — the one place limited roles hide tabs (the tab layouts
 * hide every tab left out with `href: null`). Employee: the four employee tabs. Owner side: with
 * the member's `permissions`, each tab of TAB_PERMISSIONS needs one of its keys (Home and More
 * always); without them, the system role's defaults (ROLE_HIDES).
 */
export function tabsForRole(
  experience: Experience,
  role: OrgRole | null,
  permissions?: ReadonlySet<string> | null,
): readonly TabSpec[] {
  if (experience === "employee") return EMPLOYEE_TABS;
  if (permissions) {
    return OWNER_TABS.filter((tab) => {
      const needed = TAB_PERMISSIONS[tab.name as OwnerTab];
      return !needed || needed.some((key) => permissions.has(key));
    });
  }
  const hidden = (role && ROLE_HIDES[role]) ?? [];
  return OWNER_TABS.filter((tab) => !hidden.includes(tab.name as OwnerTab));
}

/**
 * The experiences a person has in an organisation: from the membership role, plus "employee"
 * when the employee check (GET /api/v1/me/employee) found their worker record.
 */
export function experiencesFor(
  org: Pick<MyOrganisation, "membership"> | null,
  isEmployee: boolean,
): Experience[] {
  if (!org) return [];
  const role = org.membership?.role ?? null;
  if (role === "employee") return ["employee"];
  return isEmployee ? ["owner", "employee"] : ["owner"];
}

/** The membership role needs the employee check (an employee-only member never does). */
export function needsEmployeeCheck(org: Pick<MyOrganisation, "membership"> | null): boolean {
  return !!org?.membership && org.membership.role !== "employee";
}
