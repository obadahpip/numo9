// Y-01-T27: the app's side of push notifications (the backend sends them: numo9.notifications.push,
// data payload `{ link, tag, event, organisation }`, amount-free on the lock screen by default).
//
//   requestPushPermissionAfter("approval" | "capture")   — the ONLY place the app asks; call it
//       after the person's first approval or capture (a meaningful moment), never at launch.
//   syncPushToken()                                       — on every signed-in start: when the
//       permission is granted, register the Expo push token (POST /api/v1/mobile/devices).
//   openNotification(data)                                 — tap → the deep-link router (T28).
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { Platform } from "react-native";

import type { ApiClient } from "@/api";
import { expoSecureStorage, type SecureStorage } from "@/auth";
import { deviceRegistration } from "@/auth/device";
import { deviceStore, type KeyValueStore } from "@/config";
import { linkRoute, parseRecordLink, rememberLink } from "@/links";
import { appApiClient } from "@/shell/api";

export type PushMoment = "approval" | "capture";

export const PUSH_STORE_ID = "numo9.push";
const ASKED_KEY = "permission-asked";
const TOKEN_KEY = "registered-token";
export const ANDROID_CHANNEL_ID = "default";

export interface PushDeps {
  api?: ApiClient;
  store?: KeyValueStore;
  storage?: SecureStorage;
  platform?: string;
  /** Android channel name (translated by the caller). */
  channelName?: string;
}

function resolve(deps: PushDeps) {
  return {
    api: deps.api ?? appApiClient(),
    store: deps.store ?? deviceStore(PUSH_STORE_ID),
    storage: deps.storage ?? expoSecureStorage,
    platform: deps.platform ?? Platform.OS,
    channelName: deps.channelName ?? "Numo9",
  };
}

/** Foreground: no system banner (the app shows its own in-app banner), keep it in the list. */
export function configureForegroundHandling(): void {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: false,
      shouldShowList: true,
      shouldPlaySound: false,
      shouldSetBadge: true,
    }),
  });
}

/** Android 8+: notifications need a channel; "default" is the one the backend targets. */
export async function ensureAndroidChannel(deps: PushDeps = {}): Promise<void> {
  const { platform, channelName } = resolve(deps);
  if (platform !== "android") return;
  // The enums come through `export *` of a types module, which eslint-plugin-import can't follow.
  /* eslint-disable import/namespace */
  await Notifications.setNotificationChannelAsync(ANDROID_CHANNEL_ID, {
    name: channelName,
    importance: Notifications.AndroidImportance.DEFAULT,
    lockscreenVisibility: Notifications.AndroidNotificationVisibility.PRIVATE,
  });
  /* eslint-enable import/namespace */
}

function projectId(): string | undefined {
  const extra = Constants.expoConfig?.extra as { eas?: { projectId?: unknown } } | undefined;
  const id = extra?.eas?.projectId ?? Constants.easConfig?.projectId;
  return typeof id === "string" ? id : undefined;
}

/**
 * Register this installation's Expo push token with the backend (when permission is granted).
 * Returns the token, or null (no permission, no token — e.g. a simulator). Never throws: push is
 * optional, the app works without it.
 */
export async function syncPushToken(deps: PushDeps = {}): Promise<string | null> {
  const { api, store, storage } = resolve(deps);
  try {
    const permission = await Notifications.getPermissionsAsync();
    if (!permission.granted) return null;
    await ensureAndroidChannel(deps);
    const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId: projectId() });
    if (!token) return null;
    if (store.getString(TOKEN_KEY) === token) return token;
    const body = { ...(await deviceRegistration(storage)), push_token: token };
    const { response } = await api.POST("/api/v1/mobile/devices", { body });
    if (response.ok) store.set(TOKEN_KEY, token);
    return token;
  } catch {
    return null;
  }
}

/** Forget the registered token (sign-out: the next person registers again). */
export function forgetPushToken(deps: PushDeps = {}): void {
  resolve(deps).store.set(TOKEN_KEY, "");
}

/**
 * Ask for the notification permission after a meaningful moment — once per installation (the OS
 * shows its prompt only once anyway; asking again would only show nothing). Already granted →
 * just registers the token.
 */
export async function requestPushPermissionAfter(
  event: PushMoment,
  deps: PushDeps = {},
): Promise<"granted" | "denied" | "skipped"> {
  const { store } = resolve(deps);
  try {
    const current = await Notifications.getPermissionsAsync();
    if (current.granted) {
      await syncPushToken(deps);
      return "granted";
    }
    if (store.getString(ASKED_KEY) || !current.canAskAgain) return "skipped";
    store.set(ASKED_KEY, event);
    await ensureAndroidChannel(deps);
    const answer = await Notifications.requestPermissionsAsync();
    if (!answer.granted) return "denied";
    await syncPushToken(deps);
    return "granted";
  } catch {
    return "skipped";
  }
}

/** The push data payload the backend sends (numo9.notifications.push.expo_message). */
export interface PushData {
  link?: string;
  tag?: string;
  event?: string;
  organisation?: string;
}

export function pushData(value: unknown): PushData {
  if (typeof value !== "object" || value === null) return {};
  const v = value as Record<string, unknown>;
  const str = (key: string) => (typeof v[key] === "string" ? (v[key] as string) : undefined);
  return {
    link: str("link"),
    tag: str("tag"),
    event: str("event"),
    organisation: str("organisation"),
  };
}

export interface LinkNavigator {
  push(href: string): void;
  replace(href: string): void;
}

/**
 * Tap on a notification → its record through the link router (T28: organisation check, "Switch to
 * <Org>?"). Signed out / locked / starting → remembered and opened by "/" once ready. A link that
 * is not a record (or none) opens Home.
 */
export function openNotification(data: PushData, router: LinkNavigator, ready: boolean): void {
  const record = parseRecordLink(data.link);
  if (!record) {
    router.replace("/");
    return;
  }
  const route = linkRoute(record);
  if (ready) {
    router.push(route);
  } else {
    rememberLink(route);
    router.replace("/");
  }
}
