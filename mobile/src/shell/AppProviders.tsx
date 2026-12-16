// Y-01-T20 (wiring): every app-wide provider, in the order README "Mounting the platform layers"
// documents. app/_layout.tsx renders <AppProviders><RootNavigator /></AppProviders>.
//
//   I18nProvider (profile language)            — outside the boundary: the crash screen is
//   ThemeProvider                                 translated and themed
//   AppErrorBoundary (reset → query cache)
//   RemoteConfigProvider → ForcedUpdateGate     — before sign-in: the config needs no auth
//   PrivacyModeProvider → PrivacyShield         — the shield covers everything below
//   SessionProvider (keychain restore, app lock on AppState)
//   QueryProvider (encrypted speed cache)       — QueueRuntime (send queue) + SessionBridge
//   ApiProvider → EntitlementsProvider          — once for every screen (useEntitlement,
//                                                  useWriteGuard; Y-02-T45)
//   SnackbarProvider (+ UpdateRuntime, Y-04-T18) → ShellProvider (organisations, experience)
//
// Tests pass their own session / API client / query client and switch off persistence.
import type { QueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

import type { ApiClient } from "@/api";
import { SessionProvider, type Session } from "@/auth";
import { ForcedUpdateGate, RemoteConfigProvider, type RemoteConfigProviderProps } from "@/config";
import { EntitlementsProvider } from "@/entitlements";
import { AppErrorBoundary } from "@/errors";
import { ShellProvider } from "@/features/shell/ShellProvider";
import { I18nProvider, type MobileLocale } from "@/i18n";
import { PrivacyModeProvider, PrivacyShield } from "@/privacy";
import { getQueryClient, QueryProvider } from "@/query";
import { QueueRuntime } from "@/queue";
import { beginReviewSession } from "@/review";
import { ThemeProvider } from "@/theme";
import { SnackbarProvider } from "@/ui";
import { UpdateRuntime } from "@/updates";

import { ApiProvider, useApi } from "./api";
import { useShellPrefs } from "./prefs";
import { installSessionLayers, SessionBridge } from "./SessionBridge";

export interface AppProvidersProps {
  children: ReactNode;
  session?: Session;
  apiClient?: ApiClient;
  queryClient?: QueryClient;
  /** Persist the query cache (default true). */
  persist?: boolean;
  /** Force a language (tests). */
  locale?: MobileLocale;
  remoteConfig?: Omit<RemoteConfigProviderProps, "children">;
  /** The send queue runtime (default on). */
  queueRuntime?: boolean;
  /** The foreground OTA update check (default on; a no-op when updates are off). */
  updateRuntime?: boolean;
}

export function AppProviders({
  children,
  session,
  apiClient,
  queryClient,
  persist = true,
  locale,
  remoteConfig,
  queueRuntime = true,
  updateRuntime = true,
}: AppProvidersProps) {
  // Idempotent (app/_layout.tsx already did it at module scope): query-key user, sign-out purge.
  useState(installSessionLayers);
  // Y-04-T25: count this launch (the review prompt never shows in the first session).
  useState(() => beginReviewSession());
  const profileLocale = useShellPrefs((s) => s.profileLocale);
  const client = queryClient ?? getQueryClient();
  return (
    <I18nProvider profileLocale={profileLocale} locale={locale}>
      <ThemeProvider>
        <AppErrorBoundary onReset={() => void client.resetQueries()}>
          <RemoteConfigProvider {...remoteConfig}>
            <ForcedUpdateGate>
              <PrivacyModeProvider>
                <PrivacyShield>
                  <SessionProvider session={session}>
                    <QueryProvider client={client} persist={persist}>
                      {queueRuntime ? <QueueRuntime /> : null}
                      <ApiProvider client={apiClient}>
                        <SessionBridge />
                        <ShellEntitlements>
                          <SnackbarProvider>
                            {updateRuntime ? <UpdateRuntime /> : null}
                            <ShellProvider>{children}</ShellProvider>
                          </SnackbarProvider>
                        </ShellEntitlements>
                      </ApiProvider>
                    </QueryProvider>
                  </SessionProvider>
                </PrivacyShield>
              </PrivacyModeProvider>
            </ForcedUpdateGate>
          </RemoteConfigProvider>
        </AppErrorBoundary>
      </ThemeProvider>
    </I18nProvider>
  );
}

/** The entitlements bootstrap for every screen, with the app's API client (Y-02-T45). */
function ShellEntitlements({ children }: { children: ReactNode }) {
  const api = useApi();
  return <EntitlementsProvider api={api}>{children}</EntitlementsProvider>;
}
