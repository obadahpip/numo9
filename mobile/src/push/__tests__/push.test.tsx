// Y-01-T27: client push — permission only after a meaningful moment, token registration through
// POST /api/v1/mobile/devices, Android channel, foreground banner, tap → deep link (expo-notifications
// mocked: src/test/setup/40-push.ts). Real delivery to a device is a device test.
import { fireEvent, screen, waitFor } from "@testing-library/react-native";

import { deviceStore } from "@/config";
import {
  ANDROID_CHANNEL_ID,
  PUSH_STORE_ID,
  openNotification,
  pushData,
  requestPushPermissionAfter,
  syncPushToken,
} from "@/push";
import { usePendingLink } from "@/links";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { createTestApiClient } from "@/test/api";
import { devicesEndpoint } from "@/test/auth";
import { memoryStorage } from "@/auth";
import { approvalsEndpoints } from "@/test/approvals";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { notificationsMock, receivePush, tapPush } from "@/test/push";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const BILL = "7c1d9a52-aaaa-4aaa-8aaa-000000000042";

// Y-02-T25: the bill screen these links open loads its record (MSW answers, no real network).
beforeEach(() => server.use(...approvalsEndpoints().handlers));

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
});

function deps(platform = "ios") {
  return {
    api: createTestApiClient(),
    storage: memoryStorage({ "numo9.auth.installationId": "install-1" }),
    platform,
  };
}

describe("permission and token registration", () => {
  test("asks once, after the first approval, then registers the Expo token", async () => {
    const bodies: unknown[] = [];
    server.use(devicesEndpoint((body) => bodies.push(body)));
    const n = notificationsMock();

    expect(await requestPushPermissionAfter("approval", deps())).toBe("granted");
    expect(n.requestPermissionsAsync).toHaveBeenCalledTimes(1);
    expect(bodies).toEqual([
      expect.objectContaining({
        device_id: "install-1",
        push_token: "ExponentPushToken[test-token]",
      }),
    ]);

    // A second moment: no second prompt, no second registration of the same token.
    expect(await requestPushPermissionAfter("capture", deps())).toBe("granted");
    expect(n.requestPermissionsAsync).toHaveBeenCalledTimes(1);
    expect(bodies).toHaveLength(1);
  });

  test("declined → never asked again", async () => {
    const n = notificationsMock();
    n.__setPermission({}, { granted: false, status: "denied", canAskAgain: false });
    expect(await requestPushPermissionAfter("capture", deps())).toBe("denied");
    n.__setPermission({ granted: false, status: "denied", canAskAgain: false });
    expect(await requestPushPermissionAfter("approval", deps())).toBe("skipped");
    expect(n.requestPermissionsAsync).toHaveBeenCalledTimes(1);
    expect(deviceStore(PUSH_STORE_ID).getString("permission-asked")).toBe("capture");
  });

  test("Android: the 'default' channel is created before the token", async () => {
    server.use(devicesEndpoint());
    const n = notificationsMock();
    n.__setPermission({ granted: true, status: "granted" });
    expect(await syncPushToken({ ...deps("android"), channelName: "Numo9 notifications" })).toBe(
      "ExponentPushToken[test-token]",
    );
    expect(n.setNotificationChannelAsync).toHaveBeenCalledWith(
      ANDROID_CHANNEL_ID,
      expect.objectContaining({ name: "Numo9 notifications" }),
    );
  });

  test("no permission → no token request; a server error never throws", async () => {
    const n = notificationsMock();
    expect(await syncPushToken(deps())).toBeNull();
    expect(n.getExpoPushTokenAsync).not.toHaveBeenCalled();
    n.__setPermission({ granted: true, status: "granted" });
    server.use(http.post(apiUrl("/api/v1/mobile/devices"), () => HttpResponse.error()));
    expect(await syncPushToken(deps())).toBeNull();
    // Not recorded as registered: the next start tries again.
    expect(deviceStore(PUSH_STORE_ID).getString("registered-token")).toBeUndefined();
  });

  test("the app never asks at launch", async () => {
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expect(notificationsMock().requestPermissionsAsync).not.toHaveBeenCalled();
    expect(notificationsMock().setNotificationHandler).toHaveBeenCalled();
  });
});

describe("open from a notification", () => {
  test("payload parsing", () => {
    expect(
      pushData({ link: "/x", tag: "t", event: "bill.approval", organisation: "o", n: 1 }),
    ).toEqual({ link: "/x", tag: "t", event: "bill.approval", organisation: "o" });
    expect(pushData(null)).toEqual({});
  });

  test("not ready → remembered for after sign-in / unlock", () => {
    const router = { push: jest.fn(), replace: jest.fn() };
    openNotification({ link: `/o/${ORG_IDS.birch}/purchases/bills/${BILL}` }, router, false);
    expect(usePendingLink.getState().path).toBe(`/org/${ORG_IDS.birch}/bills/${BILL}`);
    expect(router.replace).toHaveBeenCalledWith("/");
    openNotification({ link: "/o/x/contacts" }, router, true);
    expect(router.push).not.toHaveBeenCalled();
  });

  test('tap "Bill awaiting approval" opens the bill', async () => {
    useOrgStore.getState().setActiveOrg(ORG_IDS.birch, "owner");
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    await tapPush({
      title: "Bill awaiting your approval",
      data: {
        link: `/o/${ORG_IDS.birch}/purchases/bills/${BILL}`,
        event: "bill.approval_requested",
        organisation: ORG_IDS.birch,
      },
    });
    await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
    // Y-02-T25: the bill detail screen (placeholder until then).
    expect(await screen.findByTestId(/^bill-(loading|error|detail)$/)).toBeTruthy();
  });

  test("cold start from a notification opens its record", async () => {
    useOrgStore.getState().setActiveOrg(ORG_IDS.birch, "owner");
    notificationsMock().__setLastResponse({
      data: { link: `/org/${ORG_IDS.birch}/invoices/${BILL}` },
    });
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${BILL}`));
  });

  test("in the foreground: an in-app banner with Open", async () => {
    useOrgStore.getState().setActiveOrg(ORG_IDS.birch, "owner");
    server.use(...shellEndpoints({ organisations: [organisation()] }));
    const { session } = await signedInSession();
    const app = await renderApp({ session });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));

    await receivePush({
      title: "Bill awaiting your approval",
      body: "Maple Supplies",
      data: { link: `/org/${ORG_IDS.birch}/bills/${BILL}` },
    });
    const banner = await screen.findByTestId("snackbar");
    expect(screen.getByText("Bill awaiting your approval — Maple Supplies")).toBeTruthy();
    await fireEvent.press(screen.getByText("Open"));
    await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
    expect(banner).toBeTruthy();
  });

  test("signed in with permission → the token is registered at start", async () => {
    const bodies: unknown[] = [];
    notificationsMock().__setPermission({ granted: true, status: "granted" });
    server.use(
      ...shellEndpoints({ organisations: [organisation()] }),
      devicesEndpoint((body) => bodies.push(body)),
    );
    const { session } = await signedInSession();
    await renderApp({ session });
    await waitFor(() =>
      expect(bodies).toEqual([
        expect.objectContaining({ push_token: "ExponentPushToken[test-token]" }),
      ]),
    );
    expect(notificationsMock().requestPermissionsAsync).not.toHaveBeenCalled();
  });
});
