// Y-02-T42: the notifications centre and its preferences.
import { moreScreen } from "@/features/more/moreScreen";

import { NotificationPreferencesScreen as Preferences } from "./NotificationPreferencesScreen";
import { NotificationsScreen as Centre } from "./NotificationsScreen";

export const NotificationsScreen = moreScreen(Centre);
export const NotificationPreferencesScreen = moreScreen(Preferences);
export {
  notificationPrefsKey,
  notificationsKey,
  type AppNotification,
  type NotificationCategory,
} from "./api";
export { openLink, opensInApp } from "./open";
