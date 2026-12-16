// Y-01-T37: feature gating on screens — hide or disable write buttons of a product the
// organisation's package doesn't include, including right after a downgrade mid-session.
//
//   <EntitlementsProvider api={api}>…</EntitlementsProvider>            // once, in the app shell
//   const leave = useEntitlement("payroll.hr_leave.write");
//   {leave.state !== "gated" && <Button label={t("request")} … />}
//   const reportGated = useReportGated();
//   useMutation({ …, onError: (error) => reportGated(error) });            // a 402 hides them
//
// The decision combines the bootstrap `GET /api/v1/o/{org}/entitlements` (query key
// orgKey(org, "entitlements")) and the 402s of the session (store.ts); see decide.ts.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useMemo, type ReactNode } from "react";

import { unwrap, type ApiClient } from "@/api";
import { orgKey, staleTimeFor } from "@/query";
import { useActiveOrgId } from "@/state";

import { decideEntitlement, type EntitlementDecision, type Entitlements } from "./decide";
import { recordGatedError, useGatedState } from "./store";

const ApiContext = createContext<ApiClient | null>(null);

/** Gives useEntitlement() the API client for the bootstrap call. */
export function EntitlementsProvider({ api, children }: { api: ApiClient; children: ReactNode }) {
  return <ApiContext.Provider value={api}>{children}</ApiContext.Provider>;
}

export const ENTITLEMENTS_KEY = "entitlements";

/** Query key of the active organisation's entitlements (invalidate it after a 402). */
export function entitlementsKey(orgId: string) {
  return orgKey(orgId, ENTITLEMENTS_KEY);
}

export function fetchEntitlements(api: ApiClient, orgId: string): Promise<Entitlements> {
  return unwrap(api.GET("/api/v1/o/{org}/entitlements", { params: { path: { org: orgId } } }));
}

/**
 * The organisation's entitlements (bootstrap); disabled without an organisation or provider.
 * `passive` (Y-02-T45, the read-only banner): never retries a failed bootstrap on mount — the
 * screen's own error state and its "Try again" stay in charge.
 */
export function useEntitlements(orgId?: string | null, options: { passive?: boolean } = {}) {
  const api = useContext(ApiContext);
  const active = useActiveOrgId();
  const org = orgId === undefined ? active : orgId;
  return useQuery({
    queryKey: org ? entitlementsKey(org) : ["entitlements", "none"],
    queryFn: () => fetchEntitlements(api as ApiClient, org as string),
    enabled: Boolean(api && org),
    staleTime: staleTimeFor("profile"),
    ...(options.passive ? { retryOnMount: false } : {}),
  });
}

/** May the organisation use `feature` now? (`state: "gated"` → hide/disable, show GatedCard.) */
export function useEntitlement(
  feature: string,
  options: { orgId?: string | null } = {},
): EntitlementDecision {
  const active = useActiveOrgId();
  const org = options.orgId === undefined ? active : options.orgId;
  const query = useEntitlements(org);
  const refused = useGatedState((s) => (org ? s.refused[org] : undefined));
  const readOnly = useGatedState((s) => (org ? s.readOnly[org] : undefined));
  return useMemo(
    () =>
      decideEntitlement({
        feature,
        data: query.data,
        dataUpdatedAt: query.dataUpdatedAt,
        loading: query.isPending && query.fetchStatus === "fetching",
        refused,
        readOnly: readOnly ?? null,
      }),
    [
      feature,
      query.data,
      query.dataUpdatedAt,
      query.isPending,
      query.fetchStatus,
      refused,
      readOnly,
    ],
  );
}

/**
 * A callback for onError handlers: remembers a 402 for the organisation (write buttons of the
 * product disappear at once) and refetches the entitlements. Returns true for a 402.
 */
export function useReportGated(orgId?: string | null): (error: unknown) => boolean {
  const client = useQueryClient();
  const active = useActiveOrgId();
  const org = orgId === undefined ? active : orgId;
  return useCallback(
    (error: unknown) => {
      if (!recordGatedError(org, error)) return false;
      if (org) void client.invalidateQueries({ queryKey: entitlementsKey(org) });
      return true;
    },
    [client, org],
  );
}
