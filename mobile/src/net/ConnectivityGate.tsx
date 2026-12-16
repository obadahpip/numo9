// Y-01-T25: ADR-0024 — the app needs a connection. Offline: the full-screen "You're offline"
// state with the number of items waiting to send and Retry (no browsing of cached screens);
// online: the children. Wrap each tab's content (or the whole navigator) with it.
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

import { useQueueCounts } from "@/queue";
import { OfflineScreen } from "@/ui";

import { checkConnection, useOnline } from "./connectivity";

export interface ConnectivityGateProps {
  children: ReactNode;
  testID?: string;
}

export function ConnectivityGate({ children, testID = "offline-screen" }: ConnectivityGateProps) {
  const online = useOnline();
  const { waiting } = useQueueCounts();
  const [retrying, setRetrying] = useState(false);
  const mounted = useRef(true);
  useEffect(
    () => () => {
      mounted.current = false;
    },
    [],
  );
  const retry = useCallback(() => {
    setRetrying(true);
    // Back online → the reconnect listeners flush the queue and TanStack Query refetches.
    void checkConnection().finally(() => {
      if (mounted.current) setRetrying(false);
    });
  }, []);
  if (online) return <>{children}</>;
  return <OfflineScreen queueCount={waiting} onRetry={retry} retrying={retrying} testID={testID} />;
}
