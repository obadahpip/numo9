// Y-01-T20: the root layout — telemetry first (module scope, before any render), the session
// layers (query-key user, sign-out purge), then every provider in the documented order
// (src/shell/AppProviders.tsx) around the root stack (src/shell/RootNavigator.tsx).
import * as SplashScreen from "expo-splash-screen";

import { AppProviders, installSessionLayers, RootNavigator } from "@/shell";
import { initTelemetry, wrapRoot } from "@/telemetry";

initTelemetry();
installSessionLayers();
void SplashScreen.preventAutoHideAsync().catch(() => undefined);

function RootLayout() {
  return (
    <AppProviders>
      <RootNavigator />
    </AppProviders>
  );
}

export default wrapRoot(RootLayout);
