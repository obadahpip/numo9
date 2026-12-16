// Y-01-T20: which experience and which tabs a person gets in the active organisation (ADR-0023).
//
// - Owner, Admin, Sales, Purchasing (and the other organisation roles, and accountants who reach
//   the organisation through a practice) → the owner experience: Home, Sales, Capture, Approvals,
//   More.
// - Employee → the employee experience: Home, Pay, Requests, Time.
// - A member with an owner-side role who is also an employee of the organisation (GET
//   /api/v1/me/employee answers 200) → both, with the role switcher in the header.
//
// The role always comes from the server (`/api/v1/me/organisations` membership); the app never
// derives permissions from it — the API refuses what a role may not do (403 → PermissionScreen).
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
 * The tabs a role sees in an experience. Today every owner-side role sees the five owner tabs and
 * every employee the four employee tabs. Y-02-T46 refines the limited roles here (e.g. Sales
 * without Approvals) — the tab layouts hide every tab this function leaves out (`href: null`),
 * so this is the one place to change.
 */
export function tabsForRole(experience: Experience, _role: OrgRole | null): readonly TabSpec[] {
  return experience === "owner" ? OWNER_TABS : EMPLOYEE_TABS;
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
