// Y-01-T27: drive the expo-notifications mock (src/test/setup/40-push.ts).
import { act } from "@testing-library/react-native";

interface Permission {
  granted: boolean;
  canAskAgain: boolean;
  status: "granted" | "denied" | "undetermined";
}

export interface NotificationsMock {
  getPermissionsAsync: jest.Mock;
  requestPermissionsAsync: jest.Mock;
  getExpoPushTokenAsync: jest.Mock;
  setNotificationChannelAsync: jest.Mock;
  setNotificationHandler: jest.Mock;
  __setPermission(next: Partial<Permission>, answer?: Partial<Permission>): void;
  __setToken(token: string): void;
  __receive(content: Record<string, unknown>): void;
  __tap(content: Record<string, unknown>): void;
  __setLastResponse(content: Record<string, unknown> | null): void;
}

export const notificationsMock = () => jest.requireMock<NotificationsMock>("expo-notifications");

export async function receivePush(content: Record<string, unknown>): Promise<void> {
  await act(async () => notificationsMock().__receive(content));
}

export async function tapPush(content: Record<string, unknown>): Promise<void> {
  await act(async () => notificationsMock().__tap(content));
}
