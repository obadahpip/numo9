/**
 * Y-01-T29: Privacy mode — hide every amount in the app (AmountText reads it, so screens need
 * nothing extra). Persisted on the device (plain store: a preference, not a secret).
 *
 *   <PrivacyModeProvider>…</PrivacyModeProvider>
 *   const { privacyMode, setPrivacyMode, togglePrivacyMode } = usePrivacyMode();
 */
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";

import { deviceStore, type KeyValueStore } from "@/config/storage";

export const PRIVACY_STORE_ID = "numo9.privacy";
export const PRIVACY_MODE_KEY = "privacy-mode";

export interface PrivacyModeContextValue {
  privacyMode: boolean;
  setPrivacyMode: (on: boolean) => void;
  togglePrivacyMode: () => void;
}

const PrivacyModeContext = createContext<PrivacyModeContextValue | null>(null);

export interface PrivacyModeProviderProps {
  children: ReactNode;
  /** Start value when nothing is stored yet (default off). */
  initial?: boolean;
  storage?: KeyValueStore;
}

export function PrivacyModeProvider({
  children,
  initial = false,
  storage,
}: PrivacyModeProviderProps) {
  const store = useMemo(() => storage ?? deviceStore(PRIVACY_STORE_ID), [storage]);
  const [privacyMode, setState] = useState(() => {
    const stored = store.getString(PRIVACY_MODE_KEY);
    return stored === undefined ? initial : stored === "1";
  });
  const setPrivacyMode = useCallback(
    (on: boolean) => {
      setState(on);
      store.set(PRIVACY_MODE_KEY, on ? "1" : "0");
    },
    [store],
  );
  const togglePrivacyMode = useCallback(
    () =>
      setState((on) => {
        store.set(PRIVACY_MODE_KEY, on ? "0" : "1");
        return !on;
      }),
    [store],
  );
  const value = useMemo(
    () => ({ privacyMode, setPrivacyMode, togglePrivacyMode }),
    [privacyMode, setPrivacyMode, togglePrivacyMode],
  );
  return <PrivacyModeContext.Provider value={value}>{children}</PrivacyModeContext.Provider>;
}

const OFF: PrivacyModeContextValue = {
  privacyMode: false,
  setPrivacyMode: () => undefined,
  togglePrivacyMode: () => undefined,
};

/** Privacy mode; outside a provider it is off. */
export function usePrivacyMode(): PrivacyModeContextValue {
  return useContext(PrivacyModeContext) ?? OFF;
}
