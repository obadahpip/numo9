// Y-01-T20 (wiring): the app's API client for screens.
//
//   const api = useApi();
//   const home = await unwrap(api.GET("/api/v1/mobile/home", { params: { header: … } }));
//
// The default is one client for the app: the session's TokenProvider (refresh, sign-out on a
// refused refresh token) and the active organisation (`X-Numo9-Org`, @/state). Tests (and
// previews) pass their own client with <ApiProvider client={createTestApiClient()}>.
import { createContext, useContext, type ReactNode } from "react";

import { createApiClient, type ApiClient } from "@/api";
import { tokenProvider } from "@/auth";
import { getActiveOrgId } from "@/state";

let appClient: ApiClient | null = null;

/** The app-wide client (created on first use). */
export function appApiClient(): ApiClient {
  appClient ??= createApiClient({ tokens: tokenProvider, activeOrg: getActiveOrgId });
  return appClient;
}

const ApiContext = createContext<ApiClient | null>(null);

export function ApiProvider({ client, children }: { client?: ApiClient; children: ReactNode }) {
  return <ApiContext.Provider value={client ?? appApiClient()}>{children}</ApiContext.Provider>;
}

/** The client of the nearest <ApiProvider>, else the app-wide one. */
export function useApi(): ApiClient {
  return useContext(ApiContext) ?? appApiClient();
}
