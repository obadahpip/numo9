/**
 * Y-01-T31: remote config in React — fetched at start and whenever the app comes back to the
 * foreground (at most every `minIntervalMs`), cached on the device so the last forced-update
 * minimum and kill-switches apply at once on the next start, even before the network answers.
 *
 *   <RemoteConfigProvider>            // inside I18nProvider + ThemeProvider
 *     <ForcedUpdateGate>…app…</ForcedUpdateGate>
 *   </RemoteConfigProvider>
 *
 *   const { config, updateRequired, refresh } = useRemoteConfig();
 *   const payrollOn = useFeature("mobile.payroll");
 *
 * A failed fetch keeps the cached (or default) config: remote config never blocks the app.
 */
import * as Application from "expo-application";
import Constants from "expo-constants";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { AppState, Platform } from "react-native";

import { clientHeaderValue, resolveApiBaseUrl } from "@/api";
import { useLocale } from "@/i18n";

import {
  DEFAULT_REMOTE_CONFIG,
  fetchRemoteConfig,
  isFeatureEnabled,
  isUpdateRequired,
  readCachedConfig,
  writeCachedConfig,
  type RemoteConfig,
  type RemoteConfigStorage,
} from "./remoteConfig";
import { deviceStore } from "./storage";

export type RemoteConfigStatus = "idle" | "loading" | "ready" | "error";

export interface RemoteConfigContextValue {
  config: RemoteConfig;
  status: RemoteConfigStatus;
  /** When the config in use was fetched (ms since epoch); null = defaults. */
  fetchedAt: number | null;
  /** The running app's version (native, else app config). */
  appVersion: string | null;
  platform: string;
  /** The app version is below the platform's minimum: show ForcedUpdateScreen. */
  updateRequired: boolean;
  /** Fetch now (pull to refresh, "Check again" on the forced-update screen). */
  refresh: () => Promise<void>;
}

const RemoteConfigContext = createContext<RemoteConfigContextValue | null>(null);

const FALLBACK: RemoteConfigContextValue = {
  config: DEFAULT_REMOTE_CONFIG,
  status: "idle",
  fetchedAt: null,
  appVersion: null,
  platform: Platform.OS,
  updateRequired: false,
  refresh: async () => undefined,
};

/** The device store for the cached config (plain MMKV: flags and versions are not secret). */
const REMOTE_CONFIG_STORE_ID = "numo9.remote-config";

export function runningAppVersion(): string | null {
  return Application.nativeApplicationVersion ?? Constants.expoConfig?.version ?? null;
}

export interface RemoteConfigProviderProps {
  children: ReactNode;
  /** Replace the fetch (tests); default GET /api/v1/mobile/config on the API base URL. */
  fetchConfig?: (options: { locale: string }) => Promise<RemoteConfig>;
  storage?: RemoteConfigStorage;
  appVersion?: string | null;
  platform?: string;
  /** Foreground refetches are skipped within this interval. Default 5 minutes. */
  minIntervalMs?: number;
  now?: () => number;
}

export function RemoteConfigProvider({
  children,
  fetchConfig,
  storage,
  appVersion = runningAppVersion(),
  platform = Platform.OS,
  minIntervalMs = 5 * 60_000,
  now = Date.now,
}: RemoteConfigProviderProps) {
  const locale = useLocale();
  const store = useMemo(() => storage ?? deviceStore(REMOTE_CONFIG_STORE_ID), [storage]);
  const [state, setState] = useState(() => {
    const cached = readCachedConfig(store);
    return {
      config: cached?.config ?? DEFAULT_REMOTE_CONFIG,
      fetchedAt: cached?.fetchedAt ?? null,
      status: "idle" as RemoteConfigStatus,
    };
  });
  const lastAttempt = useRef(0);
  const inFlight = useRef<Promise<void> | null>(null);

  const load = useCallback(async () => {
    if (inFlight.current) return inFlight.current;
    lastAttempt.current = now();
    setState((s) => ({ ...s, status: "loading" }));
    const run = (async () => {
      try {
        const config = fetchConfig
          ? await fetchConfig({ locale })
          : await fetchRemoteConfig({
              baseUrl: resolveApiBaseUrl(),
              clientHeader: clientHeaderValue(),
              locale,
            });
        const fetchedAt = now();
        writeCachedConfig(store, { config, fetchedAt });
        setState({ config, fetchedAt, status: "ready" });
      } catch {
        setState((s) => ({ ...s, status: "error" }));
      } finally {
        inFlight.current = null;
      }
    })();
    inFlight.current = run;
    return run;
  }, [fetchConfig, locale, now, store]);

  useEffect(() => {
    void load();
    const subscription = AppState.addEventListener("change", (next) => {
      if (next === "active" && now() - lastAttempt.current >= minIntervalMs) void load();
    });
    return () => subscription.remove();
    // Fetch once on mount; `load` identity changes with the locale only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const value = useMemo<RemoteConfigContextValue>(
    () => ({
      ...state,
      appVersion,
      platform,
      updateRequired: isUpdateRequired(state.config, appVersion, platform),
      refresh: load,
    }),
    [state, appVersion, platform, load],
  );
  return <RemoteConfigContext.Provider value={value}>{children}</RemoteConfigContext.Provider>;
}

/** The remote config; outside a provider: defaults (no minimum, every feature on). */
export function useRemoteConfig(): RemoteConfigContextValue {
  return useContext(RemoteConfigContext) ?? FALLBACK;
}

/** Is this feature switched on? Absent flag → on (kill-switch semantics). */
export function useFeature(flag: string): boolean {
  return isFeatureEnabled(useRemoteConfig().config, flag);
}
