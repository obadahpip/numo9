// Y-01-T18: the session for the React tree.
//
//   <SessionProvider>            (inside I18nProvider; the shell mounts it — Y-01 navigation)
//     const status = useSession((s) => s.status);
//     const { signIn } = useSession();
//
// It restores the session from the keychain on mount, follows the app's language for the
// backend's error texts, and applies the background timeout (AppState) of the app lock.
import { createContext, useContext, useEffect, type ReactNode } from "react";
import { AppState } from "react-native";
import { useStore } from "zustand";

import { useLocale } from "@/i18n";

import {
  appSession,
  type Session,
  type SessionActions,
  type SessionState,
  type SessionStore,
} from "./session";

const SessionContext = createContext<Session | null>(null);

export interface SessionProviderProps {
  children: ReactNode;
  /** Defaults to the app's session (appSession()); tests pass createSession({ … }). */
  session?: Session;
  /** Read the keychain on mount (default true). */
  restore?: boolean;
}

export function SessionProvider({ children, session, restore = true }: SessionProviderProps) {
  const value = session ?? appSession();
  const locale = useLocale();

  useEffect(() => value.setLocale(locale), [value, locale]);

  useEffect(() => {
    if (restore) void value.store.getState().restore();
  }, [value, restore]);

  useEffect(() => {
    const subscription = AppState.addEventListener("change", (next) => {
      const state = value.store.getState();
      if (next === "background") state.appBackgrounded();
      else if (next === "active") state.appForegrounded();
    });
    return () => subscription.remove();
  }, [value]);

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

/** The Session object (store, TokenProvider) of the nearest SessionProvider. */
export function useSessionContext(): Session {
  const session = useContext(SessionContext);
  if (session === null) throw new Error("useSession() needs a <SessionProvider> above it");
  return session;
}

type SessionValue = SessionState & SessionActions;

const identity = (state: SessionValue): SessionValue => state;

/** The session state and actions, or a slice of them (`useSession((s) => s.status)`). */
export function useSession(): SessionValue;
export function useSession<T>(selector: (state: SessionValue) => T): T;
export function useSession<T>(selector?: (state: SessionValue) => T): T | SessionValue {
  const { store } = useSessionContext();
  return useStore<SessionStore, T | SessionValue>(store, selector ?? identity);
}
