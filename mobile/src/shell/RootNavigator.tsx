// Y-01-T20 (wiring): the root stack. "/" (ShellGate) and the sign-in routes are always reachable;
// every signed-in route is behind <Stack.Protected guard={session}> — without a session (or while
// it is restored at start-up) Expo Router sends them back to "/", which routes to sign-in.
// The splash screen stays up until the keychain has been read.
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { useEffect } from "react";

import { useSession } from "@/auth";
import { useT } from "@/i18n";
import { PushRuntime } from "@/push";
import { useReducedMotion } from "@/ui";

import { SessionRouter } from "./SessionRouter";

/**
 * Record screens opened by links (app/<name>.tsx) and their header titles: a key of
 * mobileShell.placeholder.titles, or a full key (with a dot) of the feature's own namespace.
 */
const RECORD_SCREENS: readonly [string, string][] = [
  ["bills/[id]", "bill"],
  ["expense-claims/[id]", "expenseClaim"],
  ["tax-payments/[id]", "mobileMore.titles.taxPayment"],
  // Y-02-T35…T41: More ▸ tax payments, subscription, loans, inventory insights.
  ["tax-payments/index", "mobileMore.titles.taxPayments"],
  ["subscription/index", "mobileMore.titles.subscription"],
  ["subscription/features", "mobileMore.titles.package"],
  ["loans/index", "mobileMore.titles.loans"],
  ["loans/[id]", "mobileMore.titles.loan"],
  ["inventory/insights", "mobileMore.titles.insights"],
  ["inventory/reorder", "mobileMore.titles.reorder"],
  // Y-02-T42, Y-02-T44: Settings, notification preferences, account deletion.
  ["settings/index", "mobileSettings.titles.settings"],
  ["settings/notifications", "mobileSettings.titles.notifications"],
  ["settings/delete-account", "mobileSettings.titles.deleteAccount"],
  ["invoices/[id]", "invoice"],
  // Y-02-T13: the invoice screens' targets (create / edit / send: Y-02-T16…T18)
  ["invoices/new", "invoice"],
  ["invoices/[id]/edit", "invoice"],
  ["invoices/[id]/send", "invoice"],
  ["invoices/[id]/revisions/[revision]", "invoice"], // Y-02-T14: a superseded revision
  ["invoices/[id]/pdf", "invoice"], // Y-02-T19: the PDF, saved on the phone
  ["captures/[id]", "captureReview"],
  ["pay-stubs/[id]", "payStub"],
  ["slips/[id]", "slip"],
  ["leave/[id]", "leaveRequest"],
  // Y-03: the leave form and balances set their own titles (<Stack.Screen options>).
  ["leave/new", "leaveRequest"],
  ["leave/balances", "leaveRequest"],
  // Y-03-T14…T22: your expense claims, a time entry, your profile (titles set by the screens).
  ["claims/new", "mobileEmployee.claims.title"],
  ["claims/[id]", "mobileEmployee.claims.title"],
  ["time-entry", "mobileEmployee.time.title"],
  ["profile", "mobileEmployee.profile.title"],
];

/** Y-02 owner screens with their own title namespace: [route, namespace.key]. */
const OWNER_SCREENS: readonly [string, string][] = [
  ["needs-you", "mobileHome.titles.needsYou"],
  ["banking/index", "mobileBanking.titles.accounts"],
  ["banking/[id]", "mobileBanking.titles.transactions"],
  ["bank-transactions/[id]", "mobileBanking.titles.transaction"],
  ["spend-money", "mobileBanking.titles.spend"],
  ["receive-money", "mobileBanking.titles.receive"],
  // Y-02-T22/T23: a quote (read-only) and a customer's contact card (titles set by the screens).
  ["quotes/[id]", "mobileInvoices.titles.quote"],
  ["customers/[id]", "mobileInvoices.titles.customer"],
];

export function RootNavigator() {
  const status = useSession((s) => s.status);
  const t = useT("mobileShell.screens");
  const tTitles = useT("mobileShell.placeholder.titles");
  const tAll = useT();
  const title = (key: string) => (key.includes(".") ? tAll(key) : tTitles(key));

  const tCapture = useT("mobileCapture.share");

  const tScreens = useT();
  const hasSession = status === "signedIn" || status === "locked";
  // Y-02-T48: Reduce motion → the camera appears without sliding up (Android; iOS fades by itself).
  const reduceMotion = useReducedMotion();

  useEffect(() => {
    if (status !== "restoring") void SplashScreen.hideAsync().catch(() => undefined);
  }, [status]);

  return (
    <>
      <SessionRouter />
      <PushRuntime />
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
          {/* Y-02-T29 / T31: the receipt camera (full screen) and files handed over by other apps. */}
          <Stack.Screen
            name="capture-camera"
            options={{
              presentation: "fullScreenModal",
              animation: reduceMotion ? "none" : "slide_from_bottom",
            }}
          />
          <Stack.Screen
            name="capture-import"
            options={{ headerShown: true, title: tCapture("title") }}
          />
          {/* Y-01-T28: record links, then the record screens they open. */}
          <Stack.Screen name="org/[orgId]/[kind]/[id]" />
          {RECORD_SCREENS.map(([name, titleKey]) => (
            <Stack.Screen
              key={name}
              name={name}
              options={{ headerShown: true, title: title(titleKey) }}
            />
          ))}
          {OWNER_SCREENS.map(([name, titleKey]) => (
            <Stack.Screen
              key={name}
              name={name}
              options={{ headerShown: true, title: tScreens(titleKey) }}
            />
          ))}
        </Stack.Protected>
      </Stack>
    </>
  );
}
