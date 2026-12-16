// Y-02-T46 — limited roles (Sales, Purchasing…) from the permission catalogue (A-03).
// Acceptance: "Sales clerk sees Sales + Capture only; no approvals tab" (Detox matrix → the real
// routes with RNTL). The permission sets are the backend's system roles
// (numo9.rbac.system_roles: `system_role("organisation", key).permission_keys()`), as
// GET /api/v1/o/{org}/my-permissions answers them.
import { fireEvent, screen, waitFor } from "expo-router/testing-library";

import { OWNER_TABS, tabsForRole, TAB_PERMISSIONS, type OwnerTab } from "@/features/shell";
import { useCan } from "@/features/shell/permissions";
import { ApiProvider, useShellPrefs } from "@/shell";
import { useOrgStore, type OrgRole } from "@/state";
import { createTestApiClient } from "@/test/api";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, delay, http, HttpResponse, server } from "@/test/msw";
import { renderWithProviders } from "@/test/render";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";
import { Text } from "@/ui";

jest.setTimeout(30_000);

/** The organisation-level keys of the backend's system roles that decide tabs and actions. */
const ROLE_PERMISSIONS: Record<"sales" | "purchasing" | "payroll" | "owner", string[]> = {
  sales: [
    "accounting.time.own",
    "documents.capture.view",
    "purchases.expenses.own",
    "sales.document.regenerate",
    "sales.document.view",
    "sales.invoices.approve",
    "sales.invoices.send",
    "sales.invoices.view",
    "sales.invoices.write",
    "sales.payments.delete",
    "sales.payments.view",
    "sales.payments.write",
    "sales.quotes.manage",
    "sales.quotes.view",
    "contacts.contacts.view",
    "contacts.contacts.manage",
  ],
  purchasing: [
    "accounting.time.own",
    "contacts.contacts.view",
    "documents.capture.view",
    "purchases.bills.approve",
    "purchases.bills.view",
    "purchases.bills.write",
    "purchases.expenses.approve",
    "purchases.expenses.own",
    "purchases.expenses.view",
    "purchases.expenses.write",
    "purchases.orders.approve",
    "purchases.orders.view",
    "purchases.orders.write",
  ],
  payroll: [
    "purchases.expenses.own",
    "accounting.time.own",
    "payroll.runs.view",
    "payroll.runs.approve",
  ],
  owner: [
    "accounting.journals.approve",
    "documents.capture.view",
    "purchases.bills.approve",
    "purchases.expenses.own",
    "sales.invoices.view",
  ],
};

const names = (role: OrgRole | null, permissions?: string[]) =>
  tabsForRole("owner", role, permissions ? new Set(permissions) : null).map((t) => t.name);

describe("tabsForRole matrix", () => {
  test.each<[OrgRole, OwnerTab[]]>([
    ["owner", ["home", "sales", "capture", "approvals", "more"]],
    ["sales", ["home", "sales", "capture", "more"]],
    ["purchasing", ["home", "capture", "approvals", "more"]],
    ["payroll", ["home", "capture", "approvals", "more"]],
  ])("%s from its permissions → %j", (role, tabs) => {
    expect(names(role, ROLE_PERMISSIONS[role as keyof typeof ROLE_PERMISSIONS])).toEqual(tabs);
  });

  test("while the permissions are unknown: the system role's defaults", () => {
    expect(names("owner")).toEqual(OWNER_TABS.map((t) => t.name));
    expect(names("admin")).toEqual(OWNER_TABS.map((t) => t.name));
    expect(names("sales")).toEqual(["home", "sales", "capture", "more"]);
    expect(names("purchasing")).toEqual(["home", "capture", "approvals", "more"]);
    expect(names(null)).toEqual(OWNER_TABS.map((t) => t.name)); // via a practice
  });

  test("a custom role: only what its permissions open; Home and More always", () => {
    expect(names("admin", [])).toEqual(["home", "more"]);
    expect(names("admin", ["hr.leave.approve"])).toEqual(["home", "approvals", "more"]);
    // Approving one's own invoices is not the approvals inbox.
    expect(names("sales", ["sales.invoices.approve"])).toEqual(["home", "more"]);
    for (const keys of Object.values(TAB_PERMISSIONS)) expect(keys.length).toBeGreaterThan(0);
  });

  test("employees keep their four tabs", () => {
    expect(tabsForRole("employee", "employee", new Set()).map((t) => t.name)).toEqual([
      "me",
      "pay",
      "requests",
      "time",
    ]);
  });
});

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
});

function permissionsEndpoint(keys: string[], wait = 0) {
  return http.get(apiUrl("/api/v1/o/:org/my-permissions"), async () => {
    if (wait) await delay(wait);
    return HttpResponse.json({ permissions: keys });
  });
}

async function openAs(role: OrgRole, keys: string[]) {
  server.use(
    ...shellEndpoints({ organisations: [organisation({ membership: { role } })] }),
    permissionsEndpoint(keys),
  );
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: "/more" });
  await waitFor(() => expect(app.getPathname()).toBe("/more"));
  return app;
}

function expectTabs(shown: string[], hidden: string[]) {
  for (const id of shown) expect(screen.getByTestId(`tab-${id}`)).toBeTruthy();
  for (const id of hidden) expect(screen.queryByTestId(`tab-${id}`)).toBeNull();
}

describe("the app for each role (Detox matrix)", () => {
  test("Sales clerk: Sales + Capture, no Approvals tab", async () => {
    await openAs("sales", ROLE_PERMISSIONS.sales);
    await waitFor(() => expectTabs(["home", "sales", "capture", "more"], ["approvals"]));
    await fireEvent.press(screen.getByTestId("tab-sales"));
    await waitFor(() => expect(screen.getByTestId("tab-sales")).toBeTruthy());
  });

  test("Purchasing: Capture + Approvals (bills), no Sales tab", async () => {
    await openAs("purchasing", ROLE_PERMISSIONS.purchasing);
    await waitFor(() => expectTabs(["home", "capture", "approvals", "more"], ["sales"]));
  });

  test("Owner: all five tabs", async () => {
    await openAs("owner", ROLE_PERMISSIONS.owner);
    await waitFor(() => expectTabs(["home", "sales", "capture", "approvals", "more"], []));
  });

  test("the permissions decide over the role: a sales member granted bill approval", async () => {
    await openAs("sales", [...ROLE_PERMISSIONS.sales, "purchases.bills.approve"]);
    await waitFor(() => expectTabs(["home", "sales", "capture", "approvals", "more"], []));
  });

  test("a custom role without capture: the raised Capture tab is hidden, the app still opens", async () => {
    // expo-router throws on `href: null` + `tabBarButton` (the raised button) — integration fix.
    await openAs("sales", ["sales.invoices.view"]);
    await waitFor(() => expectTabs(["home", "sales", "more"], ["capture", "approvals"]));
    expect(screen.queryByTestId("app-error")).toBeNull();
    await fireEvent.press(screen.getByTestId("tab-sales"));
    await waitFor(() => expect(screen.getByTestId("tab-sales")).toBeTruthy());
  });

  test("permissions unavailable (404 / offline start): the role's defaults", async () => {
    server.use(
      ...shellEndpoints({ organisations: [organisation({ membership: { role: "sales" } })] }),
    );
    const { session } = await signedInSession();
    const app = await renderApp({ session, initialUrl: "/more" });
    await waitFor(() => expect(app.getPathname()).toBe("/more"));
    await waitFor(() => expectTabs(["home", "sales", "capture", "more"], ["approvals"]));
  });
});

function ApproveAction() {
  const can = useCan();
  return can("purchases.bills.approve") ? <Text>Approve</Text> : <Text>No approve</Text>;
}

test("useCan: action visibility from the permissions (true while unknown)", async () => {
  useOrgStore.getState().setActiveOrg(organisation().id, "sales");
  server.use(permissionsEndpoint(ROLE_PERMISSIONS.sales, 50));
  await renderWithProviders(
    <ApiProvider client={createTestApiClient()}>
      <ApproveAction />
    </ApiProvider>,
  );
  expect(screen.getByText("Approve")).toBeTruthy();
  expect(await screen.findByText("No approve")).toBeTruthy();
});
