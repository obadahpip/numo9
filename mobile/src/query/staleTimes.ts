// Y-01-T22: how long data of each kind is fresh before a screen refetches it. The persisted cache
// only speeds up start (ADR-0024): stale data is shown with "Updated 10:42" while refreshing.
import { queryOptions, type QueryFunction, type QueryKey } from "@tanstack/react-query";

import { orgKey } from "./keys";

export type ResourceKind =
  /** Balances, dashboard tiles, approvals waiting: change all day. */
  | "live"
  /** Lists (invoices, bills, claims, leave requests, timesheets). */
  | "list"
  /** One record (invoice, bill, claim) — revisions and status change server-side. */
  | "detail"
  /** Chart of accounts, tax codes, items, projects: pickers. */
  | "reference"
  /** Me, organisations, permissions, subscription, feature matrix. */
  | "profile"
  /** Issued documents that never change (pay stubs, T4 slips, PDFs of a revision). */
  | "document";

const SECOND = 1_000;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;

export const STALE_TIMES: Readonly<Record<ResourceKind, number>> = {
  live: 30 * SECOND,
  list: MINUTE,
  detail: 30 * SECOND,
  reference: 15 * MINUTE,
  profile: 5 * MINUTE,
  document: HOUR,
};

/** How long the persisted cache is kept (and the minimum gcTime of persisted queries). */
export const CACHE_MAX_AGE_MS = 24 * HOUR;

export function staleTimeFor(kind: ResourceKind): number {
  return STALE_TIMES[kind];
}

/**
 * Query options for organisation data: key scoped by user + organisation, stale time by kind.
 *
 *   useQuery(orgQueryOptions({ orgId, kind: "list", key: ["invoices", filters],
 *     queryFn: () => unwrap(api.GET("/api/v1/o/{org}/invoices", …)) }));
 */
export function orgQueryOptions<TData>({
  orgId,
  kind,
  key,
  queryFn,
}: {
  orgId: string;
  kind: ResourceKind;
  key: readonly unknown[];
  queryFn: QueryFunction<TData, QueryKey>;
}) {
  return queryOptions<TData, Error, TData, QueryKey>({
    queryKey: orgKey(orgId, ...key),
    queryFn,
    staleTime: staleTimeFor(kind),
  });
}
