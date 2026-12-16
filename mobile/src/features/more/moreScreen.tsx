// Y-02-T35…T41: every More screen (stack routes, outside the tabs) gets
//   - <ConnectivityGate> — ADR-0024: offline → the full-screen "You're offline" state, like the
//     tabs' content;
//   - <OrgStateBanner> — read-only / grace / demo above the screen (Y-02-T45), like the tabs;
//   - <EntitlementsProvider> — the screens read the entitlements bootstrap (useEntitlement /
//     useEntitlements). The shell mounts one for every screen since Y-02-T45 (AppProviders); this
//     one stays so a More screen rendered alone (tests, previews) still works — same API client,
//     same query key.
import type { ComponentType } from "react";

import { View } from "react-native";

import { EntitlementsProvider } from "@/entitlements";
import { OrgStateBanner } from "@/features/shell/OrgStateBanner";
import { ConnectivityGate } from "@/net";
import { useApi } from "@/shell/api";

export function moreScreen<P extends object>(Screen: ComponentType<P>): ComponentType<P> {
  function MoreScreen(props: P) {
    const api = useApi();
    return (
      <ConnectivityGate>
        <EntitlementsProvider api={api}>
          <View style={{ flex: 1 }}>
            <OrgStateBanner />
            <Screen {...props} />
          </View>
        </EntitlementsProvider>
      </ConnectivityGate>
    );
  }
  MoreScreen.displayName = `moreScreen(${Screen.displayName ?? Screen.name})`;
  return MoreScreen;
}
