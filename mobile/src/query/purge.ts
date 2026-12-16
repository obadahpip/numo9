// Y-01-T22: forget data when the user signs out or loses access to an organisation.
//
//   await purgeAll();         // sign out: query cache (memory + disk), active org
//   await purgeOrg(orgId);    // organisation removed: its cached data
import type { QueryClient } from "@tanstack/react-query";

import { useOrgStore } from "@/state/org";

import { getQueryClient } from "./client";
import { orgIdOfKey } from "./keys";
import { getActivePersister, openQueryCacheStorage } from "./persister";

export async function purgeAll(client: QueryClient = getQueryClient()): Promise<void> {
  await client.cancelQueries();
  client.clear();
  getActivePersister()?.removeClient();
  try {
    (await openQueryCacheStorage()).clearAll();
  } catch {
    // The secure store is unavailable: nothing could have been persisted with its key.
  }
  useOrgStore.getState().clear();
}

export async function purgeOrg(
  orgId: string,
  client: QueryClient = getQueryClient(),
): Promise<void> {
  const predicate = (query: { queryKey: readonly unknown[] }) =>
    orgIdOfKey(query.queryKey) === orgId;
  await client.cancelQueries({ predicate });
  client.removeQueries({ predicate });
  getActivePersister()?.flush();
  if (useOrgStore.getState().activeOrgId === orgId) useOrgStore.getState().clear();
}
