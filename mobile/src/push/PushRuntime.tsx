// Y-01-T27: mounted once under the providers (app/_layout.tsx via RootNavigator):
// - foreground notification → an in-app banner (Snackbar) with "Open";
// - tap on a notification (warm or cold start) → its record through the link router;
// - signed in → the push token is (re)registered when the permission is already granted.
// - Y-02-T51: pushes about changed records refresh the matching queries (usePushCacheSync,
//   invalidate.ts) — foreground, tap, and the tray when the app returns to the foreground.
// It never asks for the permission: requestPushPermissionAfter() does, after a first approval or
// capture.
import * as Notifications from "expo-notifications";
import { useRouter } from "expo-router";
import { useEffect, useRef } from "react";

import { useSession } from "@/auth";
import { useT } from "@/i18n";
import { useApi } from "@/shell/api";
import { useSnackbar } from "@/ui";

import { usePushCacheSync } from "./invalidate";
import {
  configureForegroundHandling,
  forgetPushToken,
  openNotification,
  pushData,
  syncPushToken,
} from "./push";

export function PushRuntime() {
  const router = useRouter();
  const api = useApi();
  const snackbar = useSnackbar();
  const t = useT("mobileShell.push");
  const status = useSession((s) => s.status);
  const ready = status === "signedIn";
  const readyRef = useRef(ready);
  useEffect(() => {
    readyRef.current = ready;
  }, [ready]);

  useEffect(() => configureForegroundHandling(), []);
  usePushCacheSync(ready);

  // Taps: the listener and the notification that started the app.
  useEffect(() => {
    const open = (response: Notifications.NotificationResponse) =>
      openNotification(
        pushData(response.notification.request.content.data),
        router,
        readyRef.current,
      );
    const subscription = Notifications.addNotificationResponseReceivedListener(open);
    const initial = Notifications.getLastNotificationResponse?.();
    if (initial) {
      open(initial);
      Notifications.clearLastNotificationResponse?.();
    }
    return () => subscription.remove();
  }, [router]);

  // Foreground: the in-app banner.
  useEffect(() => {
    const subscription = Notifications.addNotificationReceivedListener((notification) => {
      const { title, body } = notification.request.content;
      const message = [title, body].filter(Boolean).join(" — ") || t("fallback");
      const data = pushData(notification.request.content.data);
      snackbar.show({
        message,
        actionLabel: data.link ? t("open") : undefined,
        onUndo: data.link ? () => openNotification(data, router, readyRef.current) : undefined,
      });
    });
    return () => subscription.remove();
  }, [router, snackbar, t]);

  // Signed in: keep the token registered; signed out: forget it (the next sign-in registers).
  useEffect(() => {
    if (status === "signedIn") void syncPushToken({ api, channelName: t("channel") });
    else if (status === "signedOut") forgetPushToken();
  }, [status, t, api]);

  return null;
}
