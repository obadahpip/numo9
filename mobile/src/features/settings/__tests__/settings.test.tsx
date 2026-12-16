// Y-02-T44 / Y-04-T08 / Y-04-T25 — Settings and the account-deletion request, through the real
// routes (RNTL + MSW). Acceptance: "Account deletion request creates ticket + email" (the app
// sends POST /api/v1/support/account-deletion; the pytest proves ticket + email) and "sign out
// purges cache". Also: language (switches at once + PATCH /api/v1/me), lock-screen amounts,
// Privacy mode, app lock, notification types link, support link, sign out of all devices
// (every other device DELETEd, then this one), an open deletion request shown, offline, fr-CA.
import { act, fireEvent, screen, waitFor } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";
import type { RequestHandler } from "msw";

import { getQueryClient } from "@/query";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { tokenEndpoint, tokenResponse } from "@/test/auth";
import { BIRCH, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";
import { renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));

jest.setTimeout(30_000);

interface Calls {
  me: unknown[];
  amounts: unknown[];
  deleted: string[];
  deletion: unknown[];
}

const fresh = (): Calls => ({ me: [], amounts: [], deleted: [], deletion: [] });

const DEVICES = [
  { id: "dev-this", is_current: true, name: "iPhone 15 · Numo9 1.0.0" },
  { id: "dev-ipad", is_current: false, name: "iPad · Numo9 1.0.0" },
  { id: "dev-pixel", is_current: false, name: "Pixel 9 · Numo9 1.0.0" },
].map((d) => ({
  ...d,
  device_id: d.id,
  platform: "ios",
  model: "x",
  os_version: "18",
  app_version: "1.0.0",
  push_enabled: true,
  last_seen_at: "2026-12-16T10:00:00Z",
  created_at: "2026-12-01T10:00:00Z",
}));

function handlers(calls: Calls, { openRequest = false, failDelete = false } = {}) {
  let request = openRequest
    ? {
        id: "r-1",
        number: 1201,
        status: "received",
        reported_at: "2026-12-10T15:00:00Z",
        email: "owner@birch.ca",
      }
    : null;
  return [
    http.patch(apiUrl("/api/v1/me"), async ({ request: req }) => {
      const body = (await req.json()) as { locale: string };
      calls.me.push(body);
      return HttpResponse.json({
        email: "owner@birch.ca",
        name: "Ada Birch",
        locale: body.locale,
        time_format: "12h",
      });
    }),
    http.get(apiUrl("/api/v1/mobile/preferences"), () =>
      HttpResponse.json({ show_amounts: false }),
    ),
    http.patch(apiUrl("/api/v1/mobile/preferences"), async ({ request: req }) => {
      const body = await req.json();
      calls.amounts.push(body);
      return HttpResponse.json(body);
    }),
    http.get(apiUrl("/api/v1/mobile/devices"), () => HttpResponse.json({ results: DEVICES })),
    http.delete(apiUrl("/api/v1/mobile/devices/:id"), ({ params }) => {
      calls.deleted.push(String(params.id));
      if (failDelete && params.id === "dev-pixel") {
        return HttpResponse.json({ detail: "Down", code: "server" }, { status: 503 });
      }
      return new HttpResponse(null, { status: 204 });
    }),
    tokenEndpoint(() => HttpResponse.json(tokenResponse())),
    http.get(apiUrl("/api/v1/support/account-deletion"), () =>
      request
        ? HttpResponse.json(request)
        : HttpResponse.json(
            {
              detail: "You haven't asked to delete your account.",
              code: "support.account_deletion.none",
            },
            { status: 404 },
          ),
    ),
    http.post(apiUrl("/api/v1/support/account-deletion"), async ({ request: req }) => {
      calls.deletion.push(await req.json());
      request = {
        id: "r-2",
        number: 1202,
        status: "received",
        reported_at: "2026-12-16T15:00:00Z",
        email: "owner@birch.ca",
      };
      return HttpResponse.json(request, { status: 201 });
    }),
  ];
}

async function open(
  url: string,
  extra: readonly RequestHandler[],
  locale: "en-CA" | "fr-CA" = "en-CA",
) {
  useOrgStore.getState().setActiveOrg(BIRCH.id, "owner");
  server.use(...extra, ...shellEndpoints({ organisations: [BIRCH] }));
  const ctx = await signedInSession();
  const queryClient = getQueryClient();
  const app = await renderApp({ session: ctx.session, initialUrl: url, locale, queryClient });
  await waitFor(() => expect(app.getPathname()).toBe(url));
  return { app, ...ctx };
}

async function confirmLast(name: string) {
  await waitFor(() => expect(screen.getAllByRole("button", { name }).length).toBeGreaterThan(1));
  const confirm = screen.getAllByRole("button", { name }).at(-1);
  if (!confirm) throw new Error(`no ${name}`);
  await fireEvent.press(confirm);
}

beforeEach(() => {
  setNetworkOnline(true);
  resetMoreState();
  getQueryClient().clear();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

test("More ▸ Settings: every section is there", async () => {
  const calls = fresh();
  const { app } = await open("/more", handlers(calls));
  await fireEvent.press(await screen.findByTestId("more-row-settings"));
  await waitFor(() => expect(app.getPathname()).toBe("/settings"));
  for (const id of [
    "settings-language",
    "app-lock-settings",
    "settings-privacy-mode",
    "settings-show-amounts",
    "settings-notifications",
    "settings-support",
    "settings-sign-out",
    "settings-sign-out-all",
    "settings-delete-account",
  ]) {
    expect(await screen.findByTestId(id)).toBeTruthy();
  }
});

test("language: the app switches at once and the profile is saved (PATCH /me)", async () => {
  const calls = fresh();
  await open("/settings", handlers(calls));
  await fireEvent.press(await screen.findByRole("tab", { name: "Français" }));
  expect(await screen.findByText("Verrouillage de l’application")).toBeTruthy();
  await waitFor(() => expect(calls.me).toEqual([{ locale: "fr-ca" }]));
  expect(useShellPrefs.getState().profileLocale).toBe("fr-ca");
});

test("lock-screen amounts, notification types, support link", async () => {
  const calls = fresh();
  const { app } = await open("/settings", handlers(calls));
  const amounts = await screen.findByTestId("settings-show-amounts");
  await waitFor(() =>
    expect(screen.getByTestId("settings-show-amounts").props.accessibilityState).toMatchObject({
      checked: false,
      disabled: false,
    }),
  );
  await fireEvent(amounts, "valueChange", true);
  await waitFor(() => expect(calls.amounts).toEqual([{ show_amounts: true }]));

  await fireEvent.press(screen.getByTestId("settings-support"));
  expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith("https://numo9.ca/support");

  await fireEvent.press(screen.getByTestId("settings-notifications"));
  await waitFor(() => expect(app.getPathname()).toBe("/settings/notifications"));
});

test("sign out (confirmed) purges the cache and the active organisation", async () => {
  const calls = fresh();
  const { app } = await open("/settings", handlers(calls));
  const client = getQueryClient();
  await screen.findByTestId("settings-show-amounts");
  await waitFor(() => expect(client.getQueryCache().getAll().length).toBeGreaterThan(0));

  await fireEvent.press(screen.getByTestId("settings-sign-out"));
  // The ConfirmSheet's own "Sign out" (after the screen's button).
  await waitFor(() =>
    expect(screen.getAllByRole("button", { name: "Sign out" }).length).toBeGreaterThan(1),
  );
  const confirm = screen.getAllByRole("button", { name: "Sign out" }).at(-1);
  if (!confirm) throw new Error("no confirm button");
  await fireEvent.press(confirm);
  await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
  const left = client.getQueryCache().getAll();
  expect(left.filter((q) => q.state.data !== undefined)).toEqual([]);
  expect(useOrgStore.getState().activeOrgId).toBeNull();
  // This device's sign-in was revoked on the server.
  expect(calls.deleted).toEqual(["device-0"]);
});

test("sign out of all devices: every other device, then this one", async () => {
  const calls = fresh();
  const { app } = await open("/settings", handlers(calls));
  await fireEvent.press(await screen.findByTestId("settings-sign-out-all"));
  await confirmLast("Sign out of all devices");
  await waitFor(() => expect(app.getPathname()).toBe("/sign-in"));
  expect(calls.deleted).toEqual(["dev-ipad", "dev-pixel", "device-0"]);
});

test("sign out of all devices: a failure keeps you signed in and says so", async () => {
  const calls = fresh();
  const { app } = await open("/settings", handlers(calls, { failDelete: true }));
  await fireEvent.press(await screen.findByTestId("settings-sign-out-all"));
  await confirmLast("Sign out of all devices");
  expect(await screen.findByTestId("settings-sign-out-error")).toBeTruthy();
  expect(app.getPathname()).toBe("/settings");
});

test("delete my account: explained, confirmed, sent — ticket number and email shown", async () => {
  const calls = fresh();
  const { app } = await open("/settings", handlers(calls));
  await fireEvent.press(await screen.findByTestId("settings-delete-account"));
  await waitFor(() => expect(app.getPathname()).toBe("/settings/delete-account"));
  expect(await screen.findByText(/within 30 days/)).toBeTruthy();
  expect(screen.getByText(/stay with that organisation/)).toBeTruthy();
  await fireEvent.changeText(screen.getByTestId("delete-account-reason"), "Sold the business");
  await fireEvent.press(screen.getByTestId("delete-account-request"));
  await fireEvent.press(await screen.findByRole("button", { name: "Send the request" }));
  expect(await screen.findByText("Request #1202 sent")).toBeTruthy();
  expect(screen.getByText(/We sent a confirmation to owner@birch\.ca/)).toBeTruthy();
  expect(calls.deletion).toEqual([
    {
      reason: "Sold the business",
      context: { org: BIRCH.id, app_version: "1.0.0", locale: "en-CA" },
    },
  ]);
});

test("delete my account: an open request is shown instead of the form (fr-CA)", async () => {
  const calls = fresh();
  await open("/settings/delete-account", handlers(calls, { openRequest: true }), "fr-CA");
  expect(await screen.findByText("La demande no 1201 est en cours de traitement")).toBeTruthy();
  expect(screen.queryByTestId("delete-account-request")).toBeNull();
});

test("delete my account offline: You're offline", async () => {
  const calls = fresh();
  await open("/settings/delete-account", handlers(calls));
  await screen.findByTestId("delete-account-request");
  await goOnline(false);
  expect(await screen.findByText("You're offline")).toBeTruthy();
  await act(async () => goOnline(true));
  expect(calls.deletion).toEqual([]);
});

test("Settings from the organisation sheet (employees have no More tab)", async () => {
  const calls = fresh();
  const { app } = await open("/more", handlers(calls));
  await fireEvent.press(await screen.findByTestId("org-switcher-button"));
  await fireEvent.press(await screen.findByTestId("open-settings"));
  await waitFor(() => expect(app.getPathname()).toBe("/settings"));
});
