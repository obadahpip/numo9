// Y-01-T25: is the phone online? One NetInfo subscription for the whole app.
//
// Online unless NetInfo says otherwise: `isConnected === false` or `isInternetReachable === false`
// is offline; unknown (null, the first moments after start) counts as online so the app does
// not flash the offline screen at launch (ADR-0024).
import NetInfo, { type NetInfoState } from "@react-native-community/netinfo";
import { onlineManager } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

type Listener = (online: boolean) => void;

let online = true;
let unsubscribeNetInfo: (() => void) | null = null;
const listeners = new Set<Listener>();
const reconnectListeners = new Set<() => void>();

/** NetInfo state → online (see the rule above). */
export function isOnlineState(state: Pick<NetInfoState, "isConnected" | "isInternetReachable">) {
  return state.isConnected !== false && state.isInternetReachable !== false;
}

function update(next: boolean): void {
  if (next === online) return;
  online = next;
  listeners.forEach((listener) => listener(online));
  if (online) reconnectListeners.forEach((listener) => listener());
}

/** Start listening to NetInfo (idempotent; done lazily by every reader). */
export function startConnectivity(): void {
  if (unsubscribeNetInfo) return;
  unsubscribeNetInfo = NetInfo.addEventListener((state) => update(isOnlineState(state)));
  // TanStack Query pauses fetches offline and refetches on reconnect from the same source.
  onlineManager.setEventListener((setOnline) => subscribeOnline(setOnline));
}

/** Test-only: stop listening and assume online again. */
export function resetConnectivityForTests(): void {
  unsubscribeNetInfo?.();
  unsubscribeNetInfo = null;
  online = true;
  listeners.clear();
  reconnectListeners.clear();
}

/** Online right now (synchronous). */
export function isOnline(): boolean {
  startConnectivity();
  return online;
}

/** Called with every change of the online state. Returns the unsubscribe function. */
export function subscribeOnline(listener: Listener): () => void {
  startConnectivity();
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Called each time the connection comes back (offline → online). */
export function onReconnect(listener: () => void): () => void {
  startConnectivity();
  reconnectListeners.add(listener);
  return () => {
    reconnectListeners.delete(listener);
  };
}

/** Ask NetInfo again (the Retry button, or after a request failed with a network error). */
export async function checkConnection(): Promise<boolean> {
  startConnectivity();
  try {
    update(isOnlineState(await NetInfo.refresh()));
  } catch {
    // NetInfo unavailable: keep the last known state.
  }
  return online;
}

/** Online state for components (re-renders on change). */
export function useOnline(): boolean {
  return useSyncExternalStore(subscribeOnline, isOnline, isOnline);
}
