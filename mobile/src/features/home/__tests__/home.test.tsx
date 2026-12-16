// Y-01-T34: the minimal dashboards — owner bank balances (GET /api/v1/mobile/home), employee next
// pay date (GET /api/v1/me/employee); acceptance "login → org switch → dashboard shows balances",
// driven through the real sign-in screen and routes (RNTL + MSW).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { HOME_SECTIONS } from "@/features/home";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  createTestSession,
  devicesEndpoint,
  fakeBiometrics,
  tokenEndpoint,
  tokenResponse,
} from "@/test/auth";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import {
  ORG_IDS,
  employeeBody,
  organisation,
  renderApp,
  shellEndpoints,
  signedInSession,
} from "@/test/shell";

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
});

function account(id: string, name: string, balance: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    name,
    code: "1000",
    type: "chequing",
    currency: "CAD",
    balance,
    statement_balance: null,
    statement_date: null,
    in_cash: true,
    negative: balance.startsWith("-"),
    href: "/o/x/banking",
    exception_href: null,
    ...extra,
  };
}

function homeBody(orgId: string, name: string, bank: Record<string, unknown>) {
  const meta = { widget: "w", as_of: "2026-12-16", computed_at: "2026-12-16T15:42:00Z", href: "/" };
  const absent = { state: "error", data: null, gated: null, forbidden: null, error: null };
  return {
    organisation: { id: orgId, name },
    as_of: "2026-12-16",
    computed_at: "2026-12-16T15:42:00Z",
    sections: {
      bank_accounts: { state: "ok", gated: null, forbidden: null, error: null, ...bank },
      money_in_out: absent,
      invoices_owed: absent,
      bills_to_pay: absent,
      tax_due: absent,
      loans: absent,
      sku_highlights: absent,
      needs_you: absent,
    },
    ...{ _meta: meta },
  };
}

function bankData(accounts: ReturnType<typeof account>[], total: string) {
  return {
    data: {
      accounts,
      total,
      cash_definition: ["chequing", "savings", "cash"],
      negative: accounts.filter((a) => a.negative).length,
      widget: "bank_accounts",
      as_of: "2026-12-16",
      computed_at: "2026-12-16T15:42:00Z",
      href: "/o/x/banking",
    },
  };
}

const HOMES: Record<string, ReturnType<typeof homeBody>> = {
  [ORG_IDS.birch]: homeBody(
    ORG_IDS.birch,
    "Birch Garage",
    bankData(
      [
        account("a1", "RBC Chequing", "12500.00"),
        account("a2", "Petty Cash", "-994.17", { type: "cash", code: "1010" }),
      ],
      "11505.83",
    ),
  ),
  [ORG_IDS.alder]: homeBody(
    ORG_IDS.alder,
    "Alder Bakery",
    bankData([account("b1", "Desjardins", "1017.00")], "1017.00"),
  ),
};

function homeEndpoint(requests: string[] = []) {
  return http.get(apiUrl("/api/v1/mobile/home"), ({ request }) => {
    const org = request.headers.get("X-Numo9-Org") ?? "";
    requests.push(`${org} ${new URL(request.url).searchParams.get("sections")}`);
    const body = HOMES[org];
    return body
      ? HttpResponse.json(body)
      : HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });
  });
}

const birch = organisation();
const alder = organisation({ id: ORG_IDS.alder, name: "Alder Bakery" });

test("login → choose organisation → dashboard balances → switch → the other organisation's", async () => {
  const requests: string[] = [];
  server.use(
    ...shellEndpoints({ organisations: [alder, birch] }),
    homeEndpoint(requests),
    tokenEndpoint(() => HttpResponse.json(tokenResponse())),
    devicesEndpoint(),
  );
  const { session } = createTestSession({
    biometrics: fakeBiometrics({ hasHardware: false, isEnrolled: false }),
  });
  await session.store.getState().restore();
  const app = await renderApp({ session });
  await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));

  await fireEvent.changeText(screen.getByLabelText("Email"), "owner@birch.ca");
  await fireEvent.changeText(screen.getByLabelText("Password"), "correct horse battery");
  await fireEvent.press(screen.getByTestId("sign-in-submit"));

  const chooser = await screen.findByTestId("org-chooser", {}, { timeout: 5000 });
  await fireEvent.press(within(chooser).getByTestId(`org-row-${birch.id}`));
  await waitFor(() => expect(app.getPathname()).toBe("/home"), { timeout: 5000 });

  const card = await screen.findByTestId("bank-card");
  expect(within(card).getByText("RBC Chequing")).toBeTruthy();
  expect(within(card).getByText("$11,505.83")).toBeTruthy();
  expect(within(card).getByText("-$994.17")).toBeTruthy();
  expect(within(card).getByTestId("bank-negative-a2")).toBeTruthy();
  expect(within(card).getByText("1 account below zero")).toBeTruthy();
  expect(screen.getByTestId("home-updated").props.children).toMatch(/^Updated \d/);
  // Y-02-T05: one request for every card (bank balances first).
  expect(requests).toEqual([`${birch.id} ${HOME_SECTIONS}`]);

  // Switch organisation: Birch's balances go, Alder's load.
  await fireEvent.press(screen.getByTestId("org-switcher-button"));
  const sheet = await screen.findByTestId("org-switcher");
  await fireEvent.press(within(sheet).getByTestId(`org-row-${alder.id}`));
  await waitFor(() => expect(screen.queryByText("RBC Chequing")).toBeNull());
  expect(await screen.findByText("Desjardins")).toBeTruthy();
  expect(screen.getAllByText("$1,017.00").length).toBeGreaterThan(0);
  expect(requests).toEqual([`${birch.id} ${HOME_SECTIONS}`, `${alder.id} ${HOME_SECTIONS}`]);
}, 20_000);

test("no bank account: $0.00, never a dash", async () => {
  HOMES[ORG_IDS.cedar] = homeBody(ORG_IDS.cedar, "Cedar", bankData([], "0.00"));
  const cedar = organisation({ id: ORG_IDS.cedar, name: "Cedar" });
  useOrgStore.getState().setActiveOrg(cedar.id, "owner");
  server.use(...shellEndpoints({ organisations: [cedar] }), homeEndpoint());
  const { session } = await signedInSession();
  await renderApp({ session });
  const card = await screen.findByTestId("bank-card");
  expect(within(card).getByText("$0.00")).toBeTruthy();
  expect(within(card).getByTestId("bank-empty")).toBeTruthy();
  expect(within(card).getByText("No bank account yet")).toBeTruthy();
});

test("a gated bank section shows the product card", async () => {
  HOMES[ORG_IDS.cedar] = homeBody(ORG_IDS.cedar, "Cedar", {
    state: "gated",
    data: null,
    gated: {
      feature: "banking.read",
      product: "banking",
      product_name: "Banking",
      packages: [],
      detail: "Banking isn't in your package.",
    },
  });
  const cedar = organisation({ id: ORG_IDS.cedar, name: "Cedar" });
  useOrgStore.getState().setActiveOrg(cedar.id, "owner");
  server.use(...shellEndpoints({ organisations: [cedar] }), homeEndpoint());
  const { session } = await signedInSession();
  await renderApp({ session });
  expect(await screen.findByTestId("bank-card-gated")).toBeTruthy();
  expect(screen.queryByTestId("bank-card")).toBeNull();
});

test("the employee Home shows the next pay date (or the last pay)", async () => {
  const employeeOrg = organisation({ membership: { role: "employee" } });
  useOrgStore.getState().setActiveOrg(employeeOrg.id, "employee");
  server.use(...shellEndpoints({ organisations: [employeeOrg] }));
  server.use(
    http.get(apiUrl("/api/v1/me/employee"), () =>
      HttpResponse.json(employeeBody(employeeOrg.id, { next_pay: { pay_date: "2026-12-24" } })),
    ),
  );
  const { session } = await signedInSession("ada@birch.ca");
  const app = await renderApp({ session });
  await waitFor(() => expect(app.getPathname()).toBe("/me"));
  expect(await screen.findByText("December 24, 2026")).toBeTruthy();
  expect(screen.getByText("Last pay: November 27, 2026")).toBeTruthy();
  expect(screen.getByText("Hi Ada Birch")).toBeTruthy();
});

test("the employee Home without a next pay date", async () => {
  const employeeOrg = organisation({ membership: { role: "employee" } });
  useOrgStore.getState().setActiveOrg(employeeOrg.id, "employee");
  server.use(
    ...shellEndpoints({ organisations: [employeeOrg], employees: { [employeeOrg.id]: true } }),
  );
  const { session } = await signedInSession("ada@birch.ca");
  await renderApp({ session });
  expect(await screen.findByText("Not scheduled yet")).toBeTruthy();
});

test("an employee not linked to their record yet sees why", async () => {
  const employeeOrg = organisation({ membership: { role: "employee" } });
  useOrgStore.getState().setActiveOrg(employeeOrg.id, "employee");
  server.use(...shellEndpoints({ organisations: [employeeOrg] })); // /me/employee → 404 not_linked
  const { session } = await signedInSession("ada@birch.ca");
  await renderApp({ session });
  expect(await screen.findByTestId("employee-not-linked")).toBeTruthy();
  expect(screen.getByText("Your employee profile isn’t linked yet")).toBeTruthy();
});
