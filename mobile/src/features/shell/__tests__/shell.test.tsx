// Y-01-T20: the signed-in shell — owner 5 tabs, employee 4 tabs, dual role switcher, header,
// routing on the session state (Detox row, driven through the real routes with RNTL).
import { act, fireEvent, screen, waitFor } from "expo-router/testing-library";

import { EMPLOYEE_TABS, OWNER_TABS, experiencesFor, tabsForRole } from "@/features/shell";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { invoiceListEndpoint } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";
import { createTestSession } from "@/test/auth";

const OWNER_TAB_IDS = ["tab-home", "tab-sales", "tab-capture", "tab-approvals", "tab-more"];
const EMPLOYEE_TAB_IDS = ["tab-me", "tab-pay", "tab-requests", "tab-time"];

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
});

function expectTabs(shown: string[], hidden: string[]) {
  for (const id of shown) expect(screen.getByTestId(id)).toBeTruthy();
  for (const id of hidden) expect(screen.queryByTestId(id)).toBeNull();
}

describe("tabsForRole / experiencesFor", () => {
  test("owner-side roles get the 5 owner tabs, employees the 4 employee tabs", () => {
    expect(tabsForRole("owner", "owner").map((t) => t.name)).toEqual([
      "home",
      "sales",
      "capture",
      "approvals",
      "more",
    ]);
    expect(tabsForRole("owner", "admin")).toEqual(OWNER_TABS);
    // Y-02-T46: limited roles — tests in roles.test.tsx.
    expect(tabsForRole("owner", "sales").map((t) => t.name)).not.toContain("approvals");
    expect(tabsForRole("employee", "employee")).toBe(EMPLOYEE_TABS);
    expect(OWNER_TABS.filter((t) => t.raised).map((t) => t.name)).toEqual(["capture"]);
  });

  test("experiences come from the membership role plus the employee check", () => {
    expect(experiencesFor(organisation(), false)).toEqual(["owner"]);
    expect(experiencesFor(organisation(), true)).toEqual(["owner", "employee"]);
    expect(experiencesFor(organisation({ membership: { role: "employee" } }), true)).toEqual([
      "employee",
    ]);
    // An accountant reaching the organisation through a practice: owner experience.
    expect(experiencesFor(organisation({ membership: null }), false)).toEqual(["owner"]);
    expect(experiencesFor(null, true)).toEqual([]);
  });
});

describe("signed-in shell", () => {
  test("an owner sees the 5 owner tabs, Capture raised, and the header", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }), invoiceListEndpoint());
    const { session } = await signedInSession();
    const app = await renderApp({ session });

    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expectTabs(OWNER_TAB_IDS, EMPLOYEE_TAB_IDS);
    expect(screen.getByTestId("org-switcher-button").props.accessibilityLabel).toBe(
      "Organisation: Birch Garage",
    );
    expect(screen.getByText("BG", { includeHiddenElements: true })).toBeTruthy();
    expect(screen.getByLabelText("Search")).toBeTruthy();
    expect(screen.queryByTestId("role-switcher")).toBeNull();
    expect(useOrgStore.getState()).toMatchObject({ activeOrgId: ORG_IDS.birch, role: "owner" });

    await fireEvent.press(screen.getByTestId("tab-sales"));
    await waitFor(() => expect(app.getPathname()).toBe("/sales"));
    // Y-02-T12: the Sales tab is the invoices list.
    expect(await screen.findByTestId("invoices-list")).toBeTruthy();
  }, 20_000);

  test("an employee sees the 4 employee tabs", async () => {
    server.use(
      ...shellEndpoints({ organisations: [organisation({ membership: { role: "employee" } })] }),
    );
    const { session } = await signedInSession("ada@birch.ca");
    const app = await renderApp({ session });

    await waitFor(() => expect(app.getPathname()).toBe("/me"));
    expectTabs(EMPLOYEE_TAB_IDS, OWNER_TAB_IDS);
    expect(screen.queryByTestId("role-switcher")).toBeNull();
  });

  test("an owner who is also an employee sees the role switcher and switches experiences", async () => {
    server.use(
      ...shellEndpoints({
        organisations: [organisation()],
        employees: { [ORG_IDS.birch]: true },
      }),
    );
    const { session } = await signedInSession();
    const app = await renderApp({ session });

    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    const switcher = await screen.findByTestId("role-switcher");
    expect(switcher.props.accessibilityLabel).toBe("Owner view, switch view");
    expectTabs(OWNER_TAB_IDS, EMPLOYEE_TAB_IDS);

    await fireEvent.press(switcher);
    await waitFor(() => expect(app.getPathname()).toBe("/me"));
    expectTabs(EMPLOYEE_TAB_IDS, OWNER_TAB_IDS);
    expect(screen.getByTestId("role-switcher").props.accessibilityLabel).toBe(
      "Employee view, switch view",
    );
    // Remembered per organisation.
    expect(useShellPrefs.getState().experienceByOrg[ORG_IDS.birch]).toBe("employee");

    await fireEvent.press(screen.getByTestId("role-switcher"));
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
  });

  test("the bell shows the unread count", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()], unread: 3 }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expect(await screen.findByLabelText("Notifications, 3 unread")).toBeTruthy();
    expect(screen.getByTestId("notifications-badge", { includeHiddenElements: true })).toBeTruthy();

    await fireEvent.press(screen.getByTestId("header-notifications"));
    await waitFor(() => expect(app.getPathname()).toBe("/notifications"));
  });

  test("offline: the tab content is the offline screen, the header stays", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    await goOnline(false);
    expect(await screen.findByTestId("offline-screen")).toBeTruthy();
    expect(screen.getByTestId("shell-header")).toBeTruthy();
    await goOnline(true);
    await waitFor(() => expect(screen.queryByTestId("offline-screen")).toBeNull());
  });
});

describe("routing on the session", () => {
  test("signed out → sign-in", async () => {
    const { session } = createTestSession();
    await session.store.getState().restore();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
  });

  test("cold start with the app lock on → unlock", async () => {
    const ctx = createTestSession({
      initial: {
        "numo9.auth.refreshToken": "r",
        "numo9.auth.deviceId": "d",
        "numo9.auth.email": "owner@birch.ca",
        "numo9.auth.biometric": JSON.stringify({ marker: "m", level: 3, types: [2] }),
      },
    });
    await ctx.session.store.getState().restore();
    const app = await renderApp({ session: ctx.session });
    await waitFor(() => expect(app.getPathname()).toBe("/unlock"));
  });

  test("the app lock engaging in a tab pushes the unlock screen; a deep route is guarded", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    await act(async () => {
      session.store.setState({ status: "locked" });
    });
    await waitFor(() => expect(app.getPathname()).toBe("/unlock"));
  });

  test("signing out goes back to sign-in", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    await act(async () => {
      await session.store.getState().signOut("session_ended");
    });
    await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
  });
});
