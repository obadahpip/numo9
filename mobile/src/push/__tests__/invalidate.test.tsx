// Y-02-T51 — push-triggered cache invalidation. Acceptance: "Revision appears without manual
// refresh when app foregrounds" — `invoice.revised`, `payment.received`, `bill.approved` (and the
// employee's leave decisions) invalidate the matching organisation-scoped queries: a push
// received in the foreground, tapped, or delivered while the app was in the background (found in
// the tray when the app returns to the foreground). Shown on an invoice view keyed like the sales
// screens (revision 101-1 → 101-2 with no refresh) and in the app on the notifications centre.
import { useQuery } from "@tanstack/react-query";
import { act, screen } from "@testing-library/react-native";
import { AppState, Text, type AppStateStatus } from "react-native";

import { unwrap } from "@/api";
import { prefixesFor, pushQueryKeys, resetHandledPushes, usePushCacheSync } from "@/push";
import { orgKey } from "@/query";
import { ApiProvider, useApi } from "@/shell";
import { useOrgStore } from "@/state";
import { createTestApiClient } from "@/test/api";
import { BIRCH, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { receivePush, tapPush } from "@/test/push";
import { setPresentedNotifications } from "@/test/push-tray";
import { renderWithProviders } from "@/test/render";

jest.setTimeout(30_000);

const ORG = BIRCH.id;
const INVOICE = "5b0f0c7e-2222-4aaa-8bbb-000000000002";

describe("which queries a push makes stale", () => {
  test("the three record events, namespaced forms, the employee's leave", () => {
    expect(prefixesFor("invoice.revised")).toContainEqual(["invoices"]);
    expect(prefixesFor("sales.invoice.revised")).toContainEqual(["invoices"]);
    expect(prefixesFor("payment.received")).toEqual(
      expect.arrayContaining([["invoices"], ["payments"], ["mobile", "home"]]),
    );
    expect(prefixesFor("bill.approved")).toEqual(
      expect.arrayContaining([["bills"], ["approvals"], ["mobile", "needs-you"]]),
    );
    expect(prefixesFor("leave.request_approved")).toContainEqual(["me", "employee", "leave"]);
    expect(prefixesFor("jobs.finished")).toEqual([]);
    expect(prefixesFor(undefined)).toEqual([]);
  });

  test("keys are organisation-scoped: the payload's organisation, else the active one", () => {
    const keys = pushQueryKeys({ event: "bill.approved", organisation: "org-2" }, ORG);
    expect(keys).toContainEqual(orgKey("org-2", "bills"));
    expect(keys).toContainEqual(orgKey("org-2", "notifications"));
    expect(keys.every((k) => k[3] === "org-2")).toBe(true);
    expect(pushQueryKeys({ event: "bill.approved" }, ORG)).toContainEqual(orgKey(ORG, "bills"));
    expect(pushQueryKeys({ event: "bill.approved" }, null)).toEqual([]);
  });
});

// ---- the invoice screen's data follows the pushes ------------------------------------------------

let revision = "101-1";

/** An invoice screen's query as the Y-02 sales screens key it: orgKey(org, "invoices", id). */
function InvoiceRevision() {
  const api = useApi();
  const invoice = useQuery({
    queryKey: orgKey(ORG, "invoices", INVOICE),
    queryFn: async () => {
      await unwrap(
        api.GET("/api/v1/o/{org}/invoices/{public_id}", {
          params: { path: { org: ORG, public_id: INVOICE } },
        }),
      );
      return { number: revision };
    },
    staleTime: Infinity, // only a push may refresh it here: no polling, no pull to refresh
  });
  return <Text testID="invoice-revision">{invoice.data?.number ?? "…"}</Text>;
}

function SyncedInvoice() {
  usePushCacheSync(true);
  return <InvoiceRevision />;
}

let appStateListeners: ((state: AppStateStatus) => void)[] = [];

async function renderInvoice() {
  useOrgStore.getState().setActiveOrg(ORG, "owner");
  server.use(
    http.get(apiUrl(`/api/v1/o/:org/invoices/${INVOICE}`), () =>
      HttpResponse.json({ id: INVOICE }),
    ),
    http.get(apiUrl("/api/v1/o/:org/notifications/unread-count"), () =>
      HttpResponse.json({ unread_count: 1 }),
    ),
  );
  await renderWithProviders(
    <ApiProvider client={createTestApiClient({ activeOrg: () => ORG })}>
      <SyncedInvoice />
    </ApiProvider>,
  );
  expect(await screen.findByText("101-1")).toBeTruthy();
}

beforeEach(() => {
  setNetworkOnline(true);
  resetMoreState();
  resetHandledPushes();
  revision = "101-1";
  appStateListeners = [];
  jest.spyOn(AppState, "addEventListener").mockImplementation((_type, listener) => {
    appStateListeners.push(listener as (state: AppStateStatus) => void);
    return { remove: () => undefined } as ReturnType<typeof AppState.addEventListener>;
  });
});

afterEach(() => jest.restoreAllMocks());

const foreground = async (state: AppStateStatus) =>
  act(async () => appStateListeners.forEach((listener) => listener(state)));

test.each(["invoice.revised", "payment.received", "sales.invoice.revised"])(
  "%s received in the foreground: the new revision shows, no manual refresh",
  async (event) => {
    await renderInvoice();
    revision = "101-2";
    await receivePush({ title: "Invoice 101", data: { event, organisation: ORG, tag: event } });
    expect(await screen.findByText("101-2")).toBeTruthy();
  },
);

test("delivered while in the background: applied when the app returns to the foreground", async () => {
  await renderInvoice();
  revision = "101-2";
  setPresentedNotifications([{ event: "invoice.revised", organisation: ORG, tag: "bg-1" }]);
  await foreground("background");
  expect(screen.getByText("101-1")).toBeTruthy();
  await foreground("active");
  expect(await screen.findByText("101-2")).toBeTruthy();

  // The same push found again later is not applied twice.
  revision = "101-3";
  await foreground("active");
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(screen.getByText("101-2")).toBeTruthy();
});

test("a tap refreshes too; an unrelated event or another organisation doesn't", async () => {
  await renderInvoice();
  revision = "101-2";
  await receivePush({ data: { event: "bill.approved", organisation: ORG, tag: "a" } });
  await receivePush({ data: { event: "invoice.revised", organisation: "other-org", tag: "b" } });
  await new Promise((resolve) => setTimeout(resolve, 50));
  expect(screen.getByText("101-1")).toBeTruthy();
  await tapPush({ data: { event: "invoice.revised", organisation: ORG, tag: "c" } });
  expect(await screen.findByText("101-2")).toBeTruthy();
});

test("in the app (PushRuntime): the notifications centre refetches on a push", async () => {
  let titles = ["Bill approved"];
  const list = () =>
    HttpResponse.json({
      results: titles.map((title, i) => ({
        id: `n-${i}`,
        category: "approvals",
        category_label: "Approvals",
        title,
        body: "",
        title_key: "x",
        params: {},
        link: "",
        read: false,
        read_at: null,
        created_at: new Date().toISOString(),
      })),
      unread_count: titles.length,
      next: null,
    });
  await openMore("/notifications", [
    http.get(apiUrl("/api/v1/o/:org/notifications"), list),
    http.get(apiUrl("/api/v1/o/:org/notifications/unread-count"), () =>
      HttpResponse.json({ unread_count: titles.length }),
    ),
  ]);
  expect(await screen.findByText("Bill approved")).toBeTruthy();
  titles = ["Payment received for invoice 101", ...titles];
  await receivePush({
    title: "Payment received",
    data: { event: "payment.received", organisation: ORG, tag: "app-1" },
  });
  expect(await screen.findByText("Payment received for invoice 101")).toBeTruthy();
});
