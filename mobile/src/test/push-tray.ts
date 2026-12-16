// Y-02-T51: the notifications in the tray (delivered while the app was in the background) —
// what expo-notifications' getPresentedNotificationsAsync answers (src/test/setup/60-shell-defaults.ts).
export function setPresentedNotifications(datas: readonly Record<string, unknown>[]): void {
  const mock = jest.requireMock<{ __setPresented(list: readonly unknown[]): void }>(
    "expo-notifications",
  );
  mock.__setPresented(
    datas.map((data, i) => ({
      date: Date.now(),
      request: { identifier: `tray-${i}`, content: { title: null, body: null, data } },
    })),
  );
}
