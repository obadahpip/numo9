// Y-01-T20 (wiring): the root stack. "/" (ShellGate) and the sign-in routes are always reachable;
// every signed-in route is behind <Stack.Protected guard={session}> — without a session (or while
// it is restored at start-up) Expo Router sends them back to "/", which routes to sign-in.
// The splash screen stays up until the keychain has been read.
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect } from "react";

import { useSession } from "@/auth";
import { useT } from "@/i18n";

import { SessionRouter } from "./SessionRouter";

export function RootNavigator() {
  const status = useSession((s) => s.status);
  const t = useT("mobileShell.screens");
  const hasSession = status === "signedIn" || status === "locked";

  useEffect(() => {
    if (status !== "restoring") void SplashScreen.hideAsync().catch(() => undefined);
  }, [status]);

  return (
    <>
      <SessionRouter />
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="(auth)" />
        <Stack.Protected guard={hasSession}>
          <Stack.Screen name="(owner)" />
          <Stack.Screen name="(employee)" />
          <Stack.Screen name="queue" />
          <Stack.Screen name="search" options={{ headerShown: true, title: t("search") }} />
          <Stack.Screen
            name="notifications"
            options={{ headerShown: true, title: t("notifications") }}
          />
        </Stack.Protected>
      </Stack>
    </>
  );
}
