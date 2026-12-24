import { accessOf } from "@/org/access";
import { testFormatMessage } from "@/test/intl";

import { sidebarNav } from "./navigation";
import { canOpenRoute, routeNeeds, SETTINGS_NEEDS } from "./permissions";

/**
 * Test run of 24 Dec 2026, items 21–24 and 37: the sidebar and the route guard follow the
 * person's permissions; My workspace needs an employee record.
 */
const access = (permissions: string[], employee = true) =>
  accessOf({ permissions: new Set(permissions), employee });

describe("route permissions", () => {
  it("names the permission of the most specific page", () => {
    expect(routeNeeds("sales/invoices/7")).toEqual(["sales.invoices.view"]);
    expect(routeNeeds("/payroll/runs/")).toEqual(["payroll.runs.view"]);
    expect(routeNeeds("home")).toBeUndefined();
  });

  it("opens a section with any one of its view permissions, a page with its own", () => {
    const payroll = access(["payroll.runs.view", "reports.reports.view"]);
    expect(canOpenRoute("payroll", payroll)).toBe(true);
    expect(canOpenRoute("payroll/runs/12", payroll)).toBe(true);
    expect(canOpenRoute("sales/invoices", payroll)).toBe(false);
    expect(canOpenRoute("accounting/journals", payroll)).toBe(false);
    expect(canOpenRoute("home", payroll)).toBe(true);
  });

  it("keeps everything open while the permissions are unknown (the API still refuses)", () => {
    expect(canOpenRoute("sales/invoices", accessOf(null))).toBe(true);
  });

  it("needs an employee record for My workspace", () => {
    expect(canOpenRoute("me/pay", access([], false))).toBe(false);
    expect(canOpenRoute("me/pay", access([], true))).toBe(true);
  });

  it("lists only what an employee can open in the sidebar", () => {
    const employee = access(["organisation.profile.view", "purchases.expenses.own"]);
    const sections = sidebarNav(testFormatMessage(), "acme", "home", undefined, {}, (item) =>
      item.id === "settings"
        ? employee.canAny(SETTINGS_NEEDS)
        : canOpenRoute(item.modulePath, employee),
    );
    // Home, My workspace, and the accountant's document requests (open to every member).
    expect(sections.map((section) => section.id)).toEqual(["home", "me", "documents"]);
    expect(sections.find((section) => section.id === "documents")?.items.map((i) => i.id)).toEqual([
      "documents-requests",
    ]);
  });
});
