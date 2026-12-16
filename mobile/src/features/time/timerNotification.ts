// Y-03-T20 (optional part): on Android, a running timer shows an ongoing (sticky) local
// notification — "Timer running · RENO-24 since 9:05" — removed when it stops. Only when the
// person already allowed notifications (the app never asks for this); iOS shows nothing (a Live
// Activity is out of scope). Best effort: a failure here never affects the timer itself.
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

export const TIMER_NOTIFICATION_ID = "numo9.timer";

export async function showTimerNotification(title: string, body: string): Promise<boolean> {
  if (Platform.OS !== "android") return false;
  try {
    const permission = await Notifications.getPermissionsAsync();
    if (!permission.granted) return false;
    await Notifications.scheduleNotificationAsync({
      identifier: TIMER_NOTIFICATION_ID,
      content: { title, body, sticky: true, autoDismiss: false, data: { link: "/time" } },
      trigger: null,
    });
    return true;
  } catch {
    return false;
  }
}

export async function hideTimerNotification(): Promise<void> {
  if (Platform.OS !== "android") return;
  try {
    await Notifications.dismissNotificationAsync(TIMER_NOTIFICATION_ID);
  } catch {
    // nothing shown, or the module is unavailable
  }
}
