// Y-01-T27: expo-notifications for every Jest file — permission state, Expo push token and the
// listeners are scriptable (src/test/push.ts): __setPermission, __receive (foreground), __tap
// (tap on a notification), __setLastResponse (the notification that started the app).
interface MockPermission {
  granted: boolean;
  canAskAgain: boolean;
  status: "granted" | "denied" | "undetermined";
}
type Listener = (value: unknown) => void;

jest.mock("expo-notifications", () => {
  let permission: MockPermission = { granted: false, canAskAgain: true, status: "undetermined" };
  let answer: MockPermission = { granted: true, canAskAgain: true, status: "granted" };
  let token = "ExponentPushToken[test-token]";
  let lastResponse: unknown = null;
  const received = new Set<Listener>();
  const responses = new Set<Listener>();
  const subscribe = (set: Set<Listener>) => (listener: Listener) => {
    set.add(listener);
    return { remove: () => set.delete(listener) };
  };
  const notification = (content: Record<string, unknown>) => ({
    date: Date.now(),
    request: { identifier: "n-1", content: { title: null, body: null, data: {}, ...content } },
  });
  const api = {
    AndroidImportance: { DEFAULT: 3, HIGH: 4 },
    AndroidNotificationVisibility: { PRIVATE: 0, PUBLIC: 1, SECRET: -1 },
    setNotificationHandler: jest.fn(),
    setNotificationChannelAsync: jest.fn(async () => null),
    getPermissionsAsync: jest.fn(async () => permission),
    requestPermissionsAsync: jest.fn(async () => {
      permission = answer;
      return answer;
    }),
    getExpoPushTokenAsync: jest.fn(async () => ({ type: "expo", data: token })),
    addNotificationReceivedListener: jest.fn(subscribe(received)),
    addNotificationResponseReceivedListener: jest.fn(subscribe(responses)),
    getLastNotificationResponse: jest.fn(() => lastResponse),
    clearLastNotificationResponse: jest.fn(() => {
      lastResponse = null;
    }),
    __reset() {
      for (const value of Object.values(api)) {
        if (jest.isMockFunction(value)) value.mockClear();
      }
      permission = { granted: false, canAskAgain: true, status: "undetermined" };
      answer = { granted: true, canAskAgain: true, status: "granted" };
      token = "ExponentPushToken[test-token]";
      lastResponse = null;
      received.clear();
      responses.clear();
    },
    __setPermission(next: Partial<MockPermission>, nextAnswer?: Partial<MockPermission>) {
      permission = { ...permission, ...next };
      if (nextAnswer) answer = { ...answer, ...nextAnswer };
    },
    __setToken(next: string) {
      token = next;
    },
    __receive(content: Record<string, unknown>) {
      received.forEach((l) => l(notification(content)));
    },
    __tap(content: Record<string, unknown>) {
      const response = { actionIdentifier: "default", notification: notification(content) };
      responses.forEach((l) => l(response));
    },
    __setLastResponse(content: Record<string, unknown> | null) {
      lastResponse = content
        ? { actionIdentifier: "default", notification: notification(content) }
        : null;
    },
  };
  return api;
});

beforeEach(() => {
  jest.requireMock<{ __reset(): void }>("expo-notifications").__reset();
});
