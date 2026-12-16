// Y-01-T20 (wiring): connects the session (@/auth) to the layers that must follow it.
//
// installSessionLayers() — once, at module scope of the root layout:
//   - the query keys' user: setCurrentUserGetter(signedInUserKey) (@/query);
//   - at every sign-out (registerSignOutHook): purgeAll() (query cache in memory and on disk, send
//     queue, active organisation), clearTelemetryUser(), the shell's preferences, the cache user.
//
// <SessionBridge /> — inside SessionProvider and QueryProvider:
//   - sets the cache user from the session's email as soon as a session exists (restored from the
//     keychain at start-up: the persisted cache is readable before any request answers);
//   - loads `GET /api/v1/me` once signed in → setTelemetryUser({ id, name, email }) and the
//     profile language (I18nProvider profileLocale, via useShellPrefs).
import { useQuery } from "@tanstack/react-query";
import { useEffect } from "react";

import { unwrap } from "@/api";
import { registerSignOutHook, useSession } from "@/auth";
import { purgeAll, setCurrentUserGetter, STALE_TIMES, userKey } from "@/query";
import { clearTelemetryUser, setTelemetryUser } from "@/telemetry";

import { useApi } from "./api";
import { setSignedInEmail, signedInUserKey } from "./identity";
import { useShellPrefs } from "./prefs";

let uninstall: (() => void) | null = null;

/** Idempotent; returns the function that removes the sign-out hook (tests). */
export function installSessionLayers(): () => void {
  if (uninstall) return uninstall;
  setCurrentUserGetter(signedInUserKey);
  const unregister = registerSignOutHook(async () => {
    clearTelemetryUser();
    useShellPrefs.getState().clear();
    try {
      await purgeAll();
    } finally {
      setSignedInEmail(null);
    }
  });
  uninstall = () => {
    unregister();
    uninstall = null;
  };
  return uninstall;
}

/** The profile query's key (user-level data). */
export const meQueryKey = () => userKey("me");

export function SessionBridge() {
  const api = useApi();
  const status = useSession((s) => s.status);
  const email = useSession((s) => s.email);
  const hasSession = status === "signedIn" || status === "locked";
  // Before the children's queries build their keys (render order): idempotent.
  if (hasSession && email) setSignedInEmail(email);

  const me = useQuery({
    queryKey: meQueryKey(),
    queryFn: () => unwrap(api.GET("/api/v1/me")),
    enabled: status === "signedIn" && !!email,
    staleTime: STALE_TIMES.profile,
  });

  useEffect(() => {
    if (!me.data) return;
    const id = signedInUserKey();
    if (id) {
      void setTelemetryUser({ id, name: me.data.name, email: me.data.email }).catch(
        () => undefined,
      );
    }
    useShellPrefs.getState().setProfileLocale(me.data.locale ?? null);
  }, [me.data]);

  return null;
}
