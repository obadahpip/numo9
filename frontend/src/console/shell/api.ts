/** Console route guard (U-06-T02): `GET /api/v1/platform/me`. */
import { useEffect, useState } from "react";

import { apiRequest, type ApiResult } from "@/auth/client";

export interface PlatformMe {
  id: string;
  name: string;
  email: string;
  permissions: string[];
}

export const getPlatformMe = (): Promise<ApiResult<PlatformMe>> =>
  apiRequest<PlatformMe>("/api/v1/platform/me");

/**
 * What the guard decided: `ok` — platform staff with two-factor authentication; `two_factor` —
 * platform staff who must set it up first; `missing` — anyone else (the 404 page: the console
 * does not exist for them).
 */
export type ConsoleGuard =
  | { state: "loading" }
  | { state: "ok"; me: PlatformMe }
  | { state: "two_factor" }
  | { state: "missing" };

type Settled = Exclude<ConsoleGuard, { state: "loading" }>;

let pending: Promise<Settled> | undefined;

/** One guard call shared by the application shell and the console frame of a page. */
export function loadConsoleGuard(): Promise<Settled> {
  pending ??= getPlatformMe()
    .then((result): Settled => {
      if (result.status === 200) return { state: "ok", me: result.body };
      if (
        result.status === 403 &&
        (result.body as { code?: string } | null)?.code === "auth.two_factor_required"
      ) {
        pending = undefined; // asked again once they have enrolled
        return { state: "two_factor" };
      }
      pending = undefined;
      return { state: "missing" };
    })
    .catch((): Settled => {
      pending = undefined;
      return { state: "missing" };
    });
  return pending;
}

export function resetConsoleGuard(): void {
  pending = undefined;
}

/** The guard's decision; stays `loading` (and asks nothing) while `enabled` is false. */
export function useConsoleGuard(enabled = true): ConsoleGuard {
  const [guard, setGuard] = useState<ConsoleGuard>({ state: "loading" });
  useEffect(() => {
    if (!enabled) return;
    let live = true;
    void loadConsoleGuard().then((settled) => {
      if (live) setGuard(settled);
    });
    return () => {
      live = false;
    };
  }, [enabled]);
  return guard;
}
