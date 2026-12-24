import { testFormatMessage } from "@/test/intl";

import { findOrgModule } from "./routes";
import {
  navEntryFor,
  practiceNav,
  PRIMARY_NAV,
  primaryNav,
  SIDEBAR,
  sidebarItemFor,
  sidebarNav,
} from "./navigation";

describe("primary navigation (A-10-T05)", () => {
  it("lists the modules in task order (Banking from F-01, Reports from K-01)", () => {
    expect(PRIMARY_NAV.map((entry) => entry.id)).toEqual([
      "home",
      "contacts",
      "accounting",
      "banking",
      "projects",
      "inventory",
      "finance",
      "reports",
      "documents",
      "settings",
    ]);
  });

  it("every item opens a module that exists in the route registry", () => {
    for (const entry of PRIMARY_NAV) {
      expect(findOrgModule(entry.modulePath), entry.id).toBeDefined();
    }
  });

  it("builds organisation URLs and marks the item that owns the current module", () => {
    const links = primaryNav(testFormatMessage(), "acme", "accounting/journals");
    expect(links.find((l) => l.id === "accounting")).toEqual({
      id: "accounting",
      label: "Accounting",
      href: "/o/acme/accounting/chart-of-accounts",
      current: true,
    });
    expect(links.filter((l) => l.current)).toHaveLength(1);
  });

  it("maps every settings section to Settings and leaves unknown paths unmarked", () => {
    expect(navEntryFor("settings/lock-dates")?.id).toBe("settings");
    expect(navEntryFor("settingsx")).toBeUndefined();
    expect(primaryNav(testFormatMessage(), "acme").some((l) => l.current)).toBe(false);
  });

  it("locks the items whose module is gated, with the product in the tooltip (U-03-T11)", () => {
    const links = primaryNav(testFormatMessage(), "acme", "home", (feature) =>
      feature.startsWith("accounting.chart_of_accounts")
        ? { feature, state: "gated", product: "accounting", productName: "Accounting" }
        : { feature, state: "allowed" },
    );
    expect(links.find((l) => l.id === "accounting")?.locked).toEqual({
      label: "Accounting isn't in this organisation's package",
    });
    // Still in the navigation, same URL (never hidden, never redirected).
    expect(links.find((l) => l.id === "accounting")?.href).toBe(
      "/o/acme/accounting/chart-of-accounts",
    );
    expect(links.filter((l) => l.locked)).toHaveLength(1);
    // CORE modules are never asked.
    const asked: string[] = [];
    primaryNav(testFormatMessage(), "acme", "home", (feature) => {
      asked.push(feature);
      return { feature, state: "gated" };
    });
    expect(asked).not.toContain("@core");
    expect(
      primaryNav(testFormatMessage(), "acme", "home", (feature) => ({ feature, state: "gated" }))
        .filter((l) => l.locked)
        .map((l) => [l.id, l.locked?.label]),
    ).toEqual([
      ["contacts", "Not in this organisation's package"],
      ["accounting", "Not in this organisation's package"],
      ["banking", "Not in this organisation's package"],
      ["projects", "Not in this organisation's package"],
      ["inventory", "Not in this organisation's package"],
      ["finance", "Not in this organisation's package"],
      ["documents", "Not in this organisation's package"],
    ]);
  });
});

describe("practiceNav (V-04)", () => {
  const fm = testFormatMessage();

  it("links the practice pages and marks the current one", () => {
    const links = practiceNav(fm, "firm", "/p/firm/staff/u1");
    expect(links.map((l) => [l.label, l.href, l.current])).toEqual([
      ["Dashboard", "/p/firm", false],
      ["Directory", "/p/firm/directory", false],
      ["Payroll", "/p/firm/payroll", false], // N-10-T06
      ["Groups and tags", "/p/firm/groups", false],
      ["Staff", "/p/firm/staff", true],
      ["Services", "/p/firm/services", false],
      ["Engagements", "/p/firm/engagements", false],
      ["Document requests", "/p/firm/document-requests", false], // O-03
      ["Deadlines", "/p/firm/deadlines", false], // O-04-T14
      ["Service sales", "/p/firm/service-sales", false], // P-03-T10
      ["Tasks", "/p/firm/tasks", false], // O-06-T08
      ["Migrations", "/p/firm/migrations", false], // T-01-T52, in the navigation since the test run
      ["Payments and payouts", "/p/firm/settings/payments", false],
    ]);
    expect(practiceNav(fm, "firm", "/p/firm").find((l) => l.current)?.label).toBe("Dashboard");
  });
});

describe("sidebar navigation (Z-02-T02)", () => {
  const fm = testFormatMessage();

  it("groups the modules in the agreed order", () => {
    expect(SIDEBAR.map((section) => section.id)).toEqual([
      "home",
      "sales",
      "purchases",
      "banking",
      "contacts",
      "accounting",
      "tax",
      "inventory",
      "payroll",
      "people",
      "me",
      "projects",
      "finance",
      "reports",
      "documents",
      "settings",
    ]);
  });

  it("has unique item ids and one link per page", () => {
    const items = SIDEBAR.flatMap((section) => section.items);
    expect(new Set(items.map((item) => item.id)).size).toBe(items.length);
    expect(new Set(items.map((item) => item.modulePath)).size).toBe(items.length);
  });

  it("keeps every registry module that the flat navigation opened", () => {
    const paths = new Set(SIDEBAR.flatMap((section) => section.items.map((i) => i.modulePath)));
    for (const entry of PRIMARY_NAV) expect(paths.has(entry.modulePath), entry.id).toBe(true);
  });

  it("marks the most specific page, including record pages below it", () => {
    expect(sidebarItemFor("sales/invoices/42")?.id).toBe("sales-invoices");
    expect(sidebarItemFor("sales")?.id).toBe("sales-overview");
    expect(sidebarItemFor("accounting/fixed-assets/depreciation-runs/7")?.id).toBe(
      "accounting-depreciation",
    );
    expect(sidebarItemFor("accounting/fixed-assets/12")?.id).toBe("accounting-assets");
    expect(sidebarItemFor("settings/lock-dates")?.id).toBe("settings");
    expect(sidebarItemFor("nowhere")).toBeUndefined();

    const sections = sidebarNav(fm, "acme", "sales/invoices/42");
    const current = sections.flatMap((s) => s.items).filter((item) => item.current);
    expect(current.map((item) => item.id)).toEqual(["sales-invoices"]);
    expect(current[0]?.href).toBe("/o/acme/sales/invoices");
  });

  it("locks a gated module's pages without hiding them (U-03-T11, gap-14)", () => {
    const sections = sidebarNav(fm, "acme", "home", (feature) =>
      feature.startsWith("payroll.")
        ? { feature, state: "gated", product: "payroll", productName: "Payroll" }
        : { feature, state: "allowed" },
    );
    const payroll = sections.find((s) => s.id === "payroll");
    expect(payroll?.items.length).toBeGreaterThan(0);
    for (const item of payroll?.items ?? []) {
      expect(item.locked?.label, item.id).toBe("Payroll isn't in this organisation's package");
      expect(item.href).toMatch(/^\/o\/acme\/payroll\//);
    }
    expect(sections.find((s) => s.id === "home")?.items.every((i) => !i.locked)).toBe(true);
  });

  it("shows a badge on the item it belongs to, hidden at zero", () => {
    const badge = { count: 3, label: "3 findings" };
    const sections = sidebarNav(fm, "acme", "home", undefined, {
      "accounting-assurance": badge,
      "sales-invoices": { count: 0, label: "none" },
    });
    const items = sections.flatMap((s) => s.items);
    expect(items.find((i) => i.id === "accounting-assurance")?.badge).toEqual(badge);
    expect(items.find((i) => i.id === "sales-invoices")?.badge).toBeUndefined();
  });
});
