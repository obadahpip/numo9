// Y-02-T46: the member's permissions in the active organisation (A-03 catalogue keys), for the
// limited roles' tabs (tabsForRole) and action visibility on screens:
//
//   const can = useCan();
//   {can("purchases.bills.approve") && <Button label={t("approve")} … />}
//
// GET /api/v1/o/{org}/my-permissions (key orgKey(org, "my-permissions"), profile stale time).
// Unknown (loading / failed) → allowed: the server still refuses with 403; a network hiccup never
// hides what a person may do (same rule as the entitlements).
import { useQuery } from "@tanstack/react-query";
import { useCallback, useMemo } from "react";

import { unwrap } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";
import { useActiveOrgId } from "@/state";

export const myPermissionsKey = (orgId: string) => orgKey(orgId, "my-permissions");

/** The member's permission keys in `orgId` (null while unknown). */
export function useMyPermissions(orgId: string | null, enabled = true): ReadonlySet<string> | null {
  const api = useApi();
  const query = useQuery({
    queryKey: orgId ? myPermissionsKey(orgId) : userKey("my-permissions", "none"),
    queryFn: async () =>
      (
        await unwrap(
          api.GET("/api/v1/o/{org}/my-permissions", { params: { path: { org: orgId as string } } }),
        )
      ).permissions,
    enabled: enabled && !!orgId,
    staleTime: STALE_TIMES.profile,
  });
  return useMemo(() => (query.data ? new Set(query.data) : null), [query.data]);
}

/** `can(key)`: may the person do this in the active organisation (true while unknown)? */
export function useCan(orgId?: string | null): (permission: string) => boolean {
  const active = useActiveOrgId();
  const permissions = useMyPermissions(orgId === undefined ? active : orgId);
  return useCallback(
    (permission: string) => (permissions ? permissions.has(permission) : true),
    [permissions],
  );
}
