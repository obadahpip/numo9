"use client";

/**
 * What the signed-in person may do in an organisation (`GET /api/v1/o/<org>/my-permissions`):
 * their permission keys and whether they have an employee record there. One answer per
 * organisation is shared by the sidebar, the route guard, the create menu and every action button
 * (`useAccess(org).can("sales.invoices.write")`), so a screen shows only what works.
 *
 * Until the answer arrives, and when the call fails, `can` answers **true**: the API still
 * refuses, and a network hiccup never hides screens people may use.
 */
import { useEffect, useState } from "react";

import { apiRequest } from "@/auth/client";

export interface MyAccess {
  permissions: ReadonlySet<string>;
  /** Whether the person has an employee record here (My workspace); undefined when not told. */
  employee: boolean | undefined;
}

const FRESH_MS = 60_000;
const cache = new Map<string, { at: number; value: Promise<MyAccess | null> }>();

export const myPermissionsUrl = (org: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/my-permissions`;

export function loadMyAccess(org: string): Promise<MyAccess | null> {
  const hit = cache.get(org);
  if (hit && Date.now() - hit.at < FRESH_MS) return hit.value;
  const value = apiRequest<{ permissions?: unknown; employee?: unknown }>(myPermissionsUrl(org))
    .then((result): MyAccess | null => {
      const keys = result.body?.permissions;
      if (result.status !== 200 || !Array.isArray(keys)) {
        cache.delete(org); // not kept: the next screen asks again
        return null;
      }
      return {
        permissions: new Set(keys.filter((key): key is string => typeof key === "string")),
        employee: typeof result.body.employee === "boolean" ? result.body.employee : undefined,
      };
    })
    .catch(() => {
      cache.delete(org);
      return null;
    });
  cache.set(org, { at: Date.now(), value });
  return value;
}

/** Forget the cached answers (tests; after a role change). */
export function resetMyAccess(): void {
  cache.clear();
}

export interface Access {
  /** The answer arrived (false while loading or after a failed call). */
  ready: boolean;
  /** The person holds `key` — true while unknown (module docstring). */
  can: (key: string) => boolean;
  /** The person holds at least one of `keys` (an empty list is allowed). */
  canAny: (keys: readonly string[]) => boolean;
  /** False only when the API said the person has no employee record here. */
  employee: boolean;
}

const OPEN: Access = { ready: false, can: () => true, canAny: () => true, employee: true };

export function accessOf(mine: MyAccess | null | undefined): Access {
  if (!mine) return OPEN;
  const can = (key: string) => mine.permissions.has(key);
  return {
    ready: true,
    can,
    canAny: (keys) => keys.length === 0 || keys.some(can),
    employee: mine.employee !== false,
  };
}

/** The person's access in `org` (see the module docstring); open outside an organisation. */
export function useAccess(org: string | undefined): Access {
  const [state, setState] = useState<{ org: string; mine: MyAccess | null } | null>(null);
  useEffect(() => {
    if (!org) return;
    let live = true;
    void loadMyAccess(org).then((mine) => {
      if (live) setState({ org, mine });
    });
    return () => {
      live = false;
    };
  }, [org]);
  return accessOf(org && state?.org === org ? state.mine : null);
}
