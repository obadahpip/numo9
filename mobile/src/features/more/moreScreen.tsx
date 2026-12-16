// Y-02-T35…T41: every More screen (stack routes, outside the tabs) gets
//   - <ConnectivityGate> — ADR-0024: offline → the full-screen "You're offline" state, like the
//     tabs' content;
//   - <EntitlementsProvider> — the screens read the entitlements bootstrap (useEntitlement /
//     useEntitlements) and the app shell does not mount the provider yet (harmless once it does:
//     same API client, same query key).
import type { ComponentType } from "react";

import { EntitlementsProvider } from "@/entitlements";
import { ConnectivityGate } from "@/net";
import { useApi } from "@/shell/api";

export function moreScreen<P extends object>(Screen: ComponentType<P>): ComponentType<P> {
  function MoreScreen(props: P) {
    const api = useApi();
    return (
      <ConnectivityGate>
        <EntitlementsProvider api={api}>
          <Screen {...props} />
        </EntitlementsProvider>
      </ConnectivityGate>
    );
  }
  MoreScreen.displayName = `moreScreen(${Screen.displayName ?? Screen.name})`;
  return MoreScreen;
}
