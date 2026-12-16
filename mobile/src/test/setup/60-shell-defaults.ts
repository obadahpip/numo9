// Y-02-T45 / T46: the shell now reads, on every signed-in screen, the organisation's entitlements
// (read-only / grace / demo banner, write guard) and the member's permissions (limited roles' tabs).
// A test that doesn't care answers them here with 404 — "unknown": no banner, every write allowed,
// tabs from the membership role (exactly what the app does while they load or fail). These
// handlers are added before each test, so any handler a test adds (server.use) wins.
import { apiUrl, http, HttpResponse, server } from "../msw";

const unknown = () =>
  HttpResponse.json({ detail: "Not found.", code: "not_found" }, { status: 404 });

beforeEach(() => {
  server.use(
    http.get(apiUrl("/api/v1/o/:org/entitlements"), unknown),
    http.get(apiUrl("/api/v1/o/:org/my-permissions"), unknown),
  );
});

// Y-02-T51: the notification tray (expo-notifications getPresentedNotificationsAsync) — the pushes
// delivered while the app was in the background; tests fill it with setPresentedNotifications()
// (src/test/push-tray.ts). Added to the shared mock here, before any module imports it.
const notifications = jest.requireMock<Record<string, unknown>>("expo-notifications");
const tray: unknown[] = [];
notifications.getPresentedNotificationsAsync = jest.fn(async () => [...tray]);
notifications.__setPresented = (list: readonly unknown[]) => {
  tray.length = 0;
  tray.push(...list);
};
beforeEach(() => {
  tray.length = 0;
});
