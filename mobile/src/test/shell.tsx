// Y-01-T20…T34: render the whole app — the real routes of app/ with the real providers
// (src/shell/AppProviders.tsx) — on a test session, the MSW API and an in-memory query cache.
//
//   server.use(...shellEndpoints({ organisations: [ownerOrg] }));
//   const app = await renderApp({ session: await signedInSession() });
//   expect(app.getPathname()).toBe("/home");
import type { QueryClient } from "@tanstack/react-query";
import { ExpoRoot } from "expo-router/build/ExpoRoot";
import { getRouteInfoFromState } from "expo-router/build/global-state/getRouteInfoFromState";
import { navigationRef } from "expo-router/build/global-state/navigationRef";
import { render } from "@testing-library/react-native";
import { getMockContext } from "expo-router/testing-library";
import path from "node:path";

import type { ApiClient } from "@/api";
import type { Session } from "@/auth";
import { DEFAULT_REMOTE_CONFIG, type RemoteConfig } from "@/config";
import type { MyOrganisation } from "@/features/shell";
import { AppProviders, RootNavigator } from "@/shell";
import { getActiveOrgId } from "@/state";

import { createTestApiClient } from "./api";
import { createTestSession } from "./auth";
import { apiUrl, http, HttpResponse } from "./msw";
import { createTestQueryClient } from "./query";

export const ORG_IDS = {
  birch: "0b8f1c3e-1111-4111-8111-000000000001",
  alder: "0b8f1c3e-2222-4222-8222-000000000002",
  cedar: "0b8f1c3e-3333-4333-8333-000000000003",
} as const;

export function organisation(overrides: Partial<MyOrganisation> = {}): MyOrganisation {
  return {
    id: ORG_IDS.birch,
    name: "Birch Garage",
    status: "active",
    time_zone: "America/Toronto",
    locale: "en-ca",
    membership: { role: "owner" },
    via_practices: [],
    founding: false,
    ...overrides,
  };
}

export interface ShellEndpointsOptions {
  organisations: readonly MyOrganisation[] | (() => readonly MyOrganisation[]);
  /** Organisation id → is an employee there (GET /api/v1/me/employee 200, else 404). */
  employees?: Record<string, boolean>;
  /** Unread notifications: one count, or per organisation id. */
  unread?: number | Record<string, number>;
  me?: { email: string; name: string; locale?: "en-ca" | "fr-ca" };
}

/** MSW handlers of the endpoints the shell itself calls. */
export function shellEndpoints({
  organisations,
  employees = {},
  unread = 0,
  me = { email: "owner@birch.ca", name: "Ada Birch", locale: "en-ca" },
}: ShellEndpointsOptions) {
  return [
    http.get(apiUrl("/api/v1/me"), () => HttpResponse.json({ time_format: "12h", ...me })),
    http.get(apiUrl("/api/v1/me/organisations"), () =>
      HttpResponse.json(typeof organisations === "function" ? organisations() : organisations),
    ),
    http.get(apiUrl("/api/v1/me/employee"), ({ request }) => {
      const org = request.headers.get("X-Numo9-Org") ?? "";
      if (employees[org]) return HttpResponse.json(employeeBody(org));
      return HttpResponse.json(
        { detail: "You aren't linked to an employee here.", code: "self_service.not_linked" },
        { status: 404 },
      );
    }),
    http.get(apiUrl("/api/v1/o/:org/notifications/unread-count"), ({ params }) =>
      HttpResponse.json({
        unread_count: typeof unread === "number" ? unread : (unread[String(params.org)] ?? 0),
      }),
    ),
  ];
}

/** A /api/v1/me/employee body (M-06 shape). */
export function employeeBody(orgId: string, cards: Record<string, unknown> = {}) {
  return {
    organisation: { id: orgId, name: "Birch Garage" },
    worker: { id: "w-1", name: "Ada Birch", status: "active" },
    access: "full",
    access_until: null,
    tour_completed: true,
    sections: { pay: true, leave: true, claims: true, timesheets: true, profile: true },
    cards: {
      latest_pay: {
        id: "s-1",
        pay_date: "2026-11-27",
        net: "1520.40",
      },
      ...cards,
    },
  };
}

/** A session restored from the keychain as signed in (no app lock). */
export async function signedInSession(email = "owner@birch.ca") {
  const ctx = createTestSession({
    initial: {
      "numo9.auth.refreshToken": "refresh-0",
      "numo9.auth.deviceId": "device-0",
      "numo9.auth.email": email,
    },
  });
  await ctx.session.store.getState().restore();
  return ctx;
}

export const NO_REMOTE_CONFIG = async (): Promise<RemoteConfig> => DEFAULT_REMOTE_CONFIG;

export interface RenderAppOptions {
  session: Session;
  initialUrl?: string;
  api?: ApiClient;
  queryClient?: QueryClient;
  /** Default: the built-in config (no minimum version, every feature on). */
  fetchConfig?: () => Promise<RemoteConfig>;
  /** The app's language (default en-CA). */
  locale?: "en-CA" | "fr-CA";
}

export type RenderedApp = Awaited<ReturnType<typeof render>> & {
  queryClient: QueryClient;
  api: ApiClient;
  getPathname(): string;
};

const APP_DIR = path.join(__dirname, "..", "..", "app");

export async function renderApp({
  session,
  initialUrl = "/",
  api = createTestApiClient({ activeOrg: getActiveOrgId }),
  queryClient = createTestQueryClient(),
  fetchConfig = NO_REMOTE_CONFIG,
  locale = "en-CA",
}: RenderAppOptions): Promise<RenderedApp> {
  function TestRootLayout() {
    return (
      <AppProviders
        session={session}
        apiClient={api}
        queryClient={queryClient}
        persist={false}
        locale={locale}
        queueRuntime={false}
        remoteConfig={{ fetchConfig, appVersion: "1.0.0", platform: "ios" }}
      >
        <RootNavigator />
      </AppProviders>
    );
  }
  // Like expo-router's renderRouter, without its fake timers: the MSW responses, TanStack Query
  // and the session run on real timers (fake ones captured by a module in one test leave the
  // requests of the next test waiting on a clock nobody advances).
  process.env.EXPO_ROUTER_IMPORT_MODE = "sync";
  const full = getMockContext({ appDir: APP_DIR, overrides: { _layout: TestRootLayout } });
  // app/+native-intent.tsx is not a route (Metro's router context leaves it out; Expo Router
  // calls it for system URLs — tests pass the rewritten URL, redirectLink(), as initialUrl).
  const context = Object.assign((id: string) => full(id), {
    ...full,
    keys: () => full.keys().filter((key) => !key.includes("+native-intent")),
  });
  const result = await render(<ExpoRoot context={context} location={initialUrl} />);
  return Object.assign(result, {
    queryClient,
    api,
    getPathname: () => getRouteInfoFromState(navigationRef.getRootState()).pathname,
  });
}
