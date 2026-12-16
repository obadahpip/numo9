// Y-02-T42 — notifications centre (header bell) and notification preferences, through the real
// routes (RNTL + MSW). Acceptance: "Each push type opens the right screen" — the push / centre
// links of every record kind the app has open its screen; other pages open on the web. Also:
// unread dots, mark one / all read (the bell's count follows), "Show older", preferences per type
// (push on / off, security locked), lock-screen amounts, empty / error + retry / offline / fr-CA.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";
import type { RequestHandler } from "msw";

import { useOrgStore } from "@/state";
import { BIRCH, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";
import { tapPush } from "@/test/push";
import { renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));

jest.setTimeout(30_000);

const ORG = BIRCH.id;
const BILL = "5b0f0c7e-1111-4aaa-8bbb-000000000001";
const INVOICE = "5b0f0c7e-2222-4aaa-8bbb-000000000002";

function notification(id: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    category: "approvals",
    category_label: "Approvals",
    title: `Notification ${id}`,
    body: "",
    title_key: "notifications.test",
    params: {},
    link: "",
    read: false,
    read_at: null,
    created_at: new Date(Date.now() - 60_000).toISOString(),
    ...overrides,
  };
}

const FIRST_PAGE = [
  notification("n-bill", {
    title: "Bill from Maple Supplies awaits your approval",
    link: `/o/${ORG}/purchases/bills/${BILL}`,
  }),
  notification("n-invoice", {
    category: "reminders",
    category_label: "Reminders",
    title: "Invoice 101 was revised (101-2)",
    link: `/o/${ORG}/sales/invoices/${INVOICE}`,
    read: true,
    read_at: new Date().toISOString(),
  }),
  notification("n-contacts", {
    category: "system",
    category_label: "System",
    title: "3 contacts were merged",
    link: `/o/${ORG}/contacts`,
  }),
];

interface Calls {
  read: string[];
  readAll: number;
  prefs: unknown[];
  amounts: unknown[];
}

function handlers(calls: Calls, { pages = [FIRST_PAGE], unread = 2 } = {}) {
  let unreadCount = unread;
  return [
    http.get(apiUrl("/api/v1/o/:org/notifications"), ({ request }) => {
      const before = new URL(request.url).searchParams.get("before");
      const index = before ? Number(before.replace("page-", "")) : 0;
      const results = pages[index] ?? [];
      return HttpResponse.json({
        results,
        unread_count: unreadCount,
        next: index + 1 < pages.length ? `page-${index + 1}` : null,
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/notifications/unread-count"), () =>
      HttpResponse.json({ unread_count: unreadCount }),
    ),
    http.post(apiUrl("/api/v1/o/:org/notifications/:id/read"), ({ params }) => {
      calls.read.push(String(params.id));
      unreadCount = Math.max(0, unreadCount - 1);
      return HttpResponse.json(notification(String(params.id), { read: true }));
    }),
    http.post(apiUrl("/api/v1/o/:org/notifications/read-all"), () => {
      calls.readAll += 1;
      const marked = unreadCount;
      unreadCount = 0;
      return HttpResponse.json({ marked, unread_count: 0 });
    }),
    http.get(apiUrl("/api/v1/o/:org/notifications/preferences"), () =>
      HttpResponse.json({
        results: [
          ["security", "Security", true],
          ["approvals", "Approvals", false],
          ["reminders", "Reminders", false],
        ].map(([category, label, locked]) => ({
          category,
          category_label: label,
          in_app: true,
          email: true,
          push: true,
          locked,
          is_default: true,
        })),
      }),
    ),
    http.patch(apiUrl("/api/v1/o/:org/notifications/preferences"), async ({ request }) => {
      const body = (await request.json()) as { category: string; push: boolean };
      calls.prefs.push(body);
      return HttpResponse.json({
        category: body.category,
        category_label: "Approvals",
        in_app: true,
        email: true,
        push: body.push,
        locked: false,
        is_default: false,
      });
    }),
    http.get(apiUrl("/api/v1/mobile/preferences"), () =>
      HttpResponse.json({ show_amounts: false }),
    ),
    http.patch(apiUrl("/api/v1/mobile/preferences"), async ({ request }) => {
      const body = await request.json();
      calls.amounts.push(body);
      return HttpResponse.json(body);
    }),
  ];
}

/** Like openMore, with these handlers before the shell's (the bell's count is ours). */
async function openMore(
  url: string,
  handlers: readonly RequestHandler[],
  locale: "en-CA" | "fr-CA" = "en-CA",
) {
  useOrgStore.getState().setActiveOrg(BIRCH.id, "owner");
  server.use(...handlers, ...shellEndpoints({ organisations: [BIRCH] }));
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: url, locale });
  await waitFor(() => expect(app.getPathname()).toBe(url.split("?")[0]));
  return app;
}

const fresh = (): Calls => ({ read: [], readAll: 0, prefs: [], amounts: [] });

beforeEach(() => {
  setNetworkOnline(true);
  resetMoreState();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

test("the bell opens the centre: unread dots; a tap marks read and opens the bill's screen", async () => {
  const calls = fresh();
  const app = await openMore("/more", handlers(calls));
  await fireEvent.press(await screen.findByTestId("header-notifications"));
  await waitFor(() => expect(app.getPathname()).toBe("/notifications"));
  expect(await screen.findByTestId("notification-n-bill")).toBeTruthy();
  expect(screen.getByTestId("notification-unread-n-bill")).toBeTruthy();
  expect(screen.queryByTestId("notification-unread-n-invoice")).toBeNull();
  expect(screen.getByTestId("notifications-unread")).toHaveTextContent("2 unread");
  expect(screen.getByTestId("notification-n-bill").props.accessibilityLabel).toMatch(
    /^Unread\. Bill from Maple Supplies awaits your approval\. Approvals · /,
  );

  await fireEvent.press(screen.getByTestId("notification-n-bill"));
  await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
  expect(calls.read).toEqual(["n-bill"]);
});

test("a page the app has no screen for opens on the web (in-app browser)", async () => {
  const calls = fresh();
  await openMore("/notifications", handlers(calls));
  await fireEvent.press(await screen.findByTestId("notification-n-contacts"));
  await waitFor(() =>
    expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
      expect.stringMatching(new RegExp(`^https://[^/]+/o/${ORG}/contacts$`)),
    ),
  );
  expect(calls.read).toEqual(["n-contacts"]);
});

test("mark all as read: dots and the count go", async () => {
  const calls = fresh();
  await openMore("/notifications", handlers(calls));
  await fireEvent.press(await screen.findByTestId("notifications-mark-all"));
  await waitFor(() => expect(calls.readAll).toBe(1));
  await waitFor(() => expect(screen.queryByTestId("notification-unread-n-bill")).toBeNull());
  expect(screen.getByTestId("notifications-unread")).toHaveTextContent("No unread notifications");
  expect(screen.queryByTestId("notifications-mark-all")).toBeNull();
});

test("Show older loads the next page", async () => {
  const calls = fresh();
  await openMore(
    "/notifications",
    handlers(calls, { pages: [FIRST_PAGE, [notification("n-old", { title: "Older one" })]] }),
  );
  await fireEvent.press(await screen.findByTestId("notifications-more"));
  expect(await screen.findByText("Older one")).toBeTruthy();
  expect(screen.queryByTestId("notifications-more")).toBeNull();
});

test.each<[string, string, string]>([
  ["bill", `/o/${ORG}/purchases/bills/${BILL}`, `/bills/${BILL}`],
  ["expense claim", `/o/${ORG}/purchases/expense-claims/${BILL}`, `/expense-claims/${BILL}`],
  ["invoice", `/o/${ORG}/sales/invoices/${INVOICE}`, `/invoices/${INVOICE}`],
  ["tax payment", `/o/${ORG}/tax/payments/${BILL}`, `/tax-payments/${BILL}`],
  ["capture", `/o/${ORG}/purchases/capture/${BILL}`, `/captures/${BILL}`],
  ["app link", `numo9://org/${ORG}/invoices/${INVOICE}`, `/invoices/${INVOICE}`],
])("each push type opens the right screen: %s", async (_kind, link, route) => {
  const calls = fresh();
  const app = await openMore("/notifications", [
    ...handlers(calls),
    // The record screens' own calls (their features' tests cover them).
    http.get(apiUrl("/api/v1/o/:org/tax-payments/*"), () =>
      HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 }),
    ),
  ]);
  await screen.findByTestId("notification-n-bill");
  await tapPush({ title: "Numo9", data: { link, event: "test", organisation: ORG } });
  await waitFor(() => expect(app.getPathname()).toBe(route));
});

test("preferences: push per type (security locked) and amounts on the lock screen", async () => {
  const calls = fresh();
  const app = await openMore("/notifications", handlers(calls));
  await fireEvent.press(await screen.findByTestId("notifications-settings"));
  await waitFor(() => expect(app.getPathname()).toBe("/settings/notifications"));
  const security = await screen.findByTestId("push-pref-security");
  expect(security.props.accessibilityState).toMatchObject({ disabled: true });
  await fireEvent(screen.getByTestId("push-pref-approvals"), "valueChange", false);
  await waitFor(() => expect(calls.prefs).toEqual([{ category: "approvals", push: false }]));
  expect(screen.getByTestId("push-pref-approvals").props.accessibilityState).toMatchObject({
    checked: false,
  });
  expect(await screen.findByText("Saved: Approvals.")).toBeTruthy();

  await fireEvent(screen.getByTestId("settings-show-amounts"), "valueChange", true);
  await waitFor(() => expect(calls.amounts).toEqual([{ show_amounts: true }]));
});

test("empty", async () => {
  const calls = fresh();
  await openMore("/notifications", handlers(calls, { pages: [[]], unread: 0 }));
  expect(await screen.findByTestId("notifications-empty")).toBeTruthy();
  expect(screen.getByText(/You're all caught up/)).toBeTruthy();
});

test("error with retry", async () => {
  let fail = true;
  const calls = fresh();
  await openMore("/notifications", [
    http.get(apiUrl("/api/v1/o/:org/notifications"), () =>
      fail
        ? HttpResponse.json({ detail: "Down", code: "server" }, { status: 500 })
        : HttpResponse.json({ results: FIRST_PAGE, unread_count: 2, next: null }),
    ),
    ...handlers(calls),
  ]);
  const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 15_000 });
  fail = false;
  await fireEvent.press(retry);
  expect(await screen.findByTestId("notification-n-bill")).toBeTruthy();
});

test("offline: You're offline (the centre needs a connection)", async () => {
  const calls = fresh();
  await openMore("/notifications", handlers(calls));
  await screen.findByTestId("notification-n-bill");
  await goOnline(false);
  expect(await screen.findByText("You're offline")).toBeTruthy();
  await goOnline(true);
});

test("fr-CA", async () => {
  const calls = fresh();
  await openMore("/notifications", handlers(calls), "fr-CA");
  expect(await screen.findByTestId("notification-n-bill")).toBeTruthy();
  expect(screen.getByTestId("notifications-unread")).toHaveTextContent("2 non lues");
  expect(
    within(screen.getByTestId("notifications")).getByText("Tout marquer comme lu"),
  ).toBeTruthy();
});
