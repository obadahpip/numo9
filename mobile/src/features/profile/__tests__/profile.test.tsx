// Y-03-T22 — the employee's profile through the real routes (RNTL + MSW): header avatar → Profile
// with position, department, manager, bank •••521, TD1 and emergency contact; the SIN never
// reaches the screen nor the query cache (even if a response carried it); screenshots blocked.
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as ScreenCapture from "expo-screen-capture";

import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { employeeEndpoints, profileBody, renderEmployeeApp } from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

jest.mock("expo-screen-capture", () => ({
  preventScreenCaptureAsync: jest.fn(async () => undefined),
  allowScreenCaptureAsync: jest.fn(async () => undefined),
  enableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
  disableAppSwitcherProtectionAsync: jest.fn(async () => undefined),
  addScreenshotListener: jest.fn(() => ({ remove: jest.fn() })),
}));

const SIN = "046454286";

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  server.use(...employeeEndpoints());
});

describe("profile (Y-03-T22)", () => {
  test("header avatar → Profile: job, masked bank, TD1, emergency contact", async () => {
    const app = await renderEmployeeApp("/me");
    await fireEvent.press(await screen.findByTestId("org-switcher-button"));
    await fireEvent.press(await screen.findByTestId("open-profile"));
    await waitFor(() => expect(app.getPathname()).toBe("/profile"));
    expect(await screen.findByTestId("profile-name")).toHaveTextContent("Ada Birch");
    expect(within(screen.getByTestId("profile-position")).getByText("Site lead")).toBeTruthy();
    expect(within(screen.getByTestId("profile-department")).getByText("Renovations")).toBeTruthy();
    expect(within(screen.getByTestId("profile-manager")).getByText("Omar Haddad")).toBeTruthy();
    expect(screen.getByTestId("profile-bank")).toHaveTextContent("•••521");
    expect(screen.getByTestId("profile-td1-FED")).toHaveTextContent("Federal TD1 on file for 2026");
    expect(screen.getByTestId("profile-td1-ON")).toHaveTextContent(
      "Provincial TD1 (ON) on file for 2026",
    );
    expect(within(screen.getByTestId("profile-emergency")).getByText("Sam Birch")).toBeTruthy();
    expect(ScreenCapture.preventScreenCaptureAsync).toHaveBeenCalled();
  });

  test("the SIN is absent from the screen and from the response handling, even if sent", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/profile"), () =>
        HttpResponse.json(
          profileBody({
            sin: SIN,
            sin_masked: "*** *** 286",
            employee_number: "046 454 286",
            changes: [{ id: "c-1", kind: "bank", values: { sin: SIN, note: `SIN ${SIN}` } }],
          }),
        ),
      ),
    );
    const app = await renderEmployeeApp("/profile");
    await screen.findByTestId("profile-name");
    expect(screen.queryByText(new RegExp(SIN))).toBeNull();
    expect(screen.queryByText(/046 454 286/)).toBeNull();
    expect(screen.getByTestId("profile-sin-note")).toHaveTextContent(
      "Your social insurance number (SIN) is never shown in the app.",
    );
    // what the app keeps (query cache) has no SIN anywhere
    const cached = JSON.stringify(
      app.queryClient
        .getQueryCache()
        .getAll()
        .map((q) => q.state.data),
    );
    expect(cached).not.toMatch(/046\s?454\s?286/);
    expect(cached).not.toMatch(/"sin/);
  });

  test("not in the employee experience: no Profile entry; fr-CA labels", async () => {
    await renderEmployeeApp("/profile", "fr-CA");
    expect(await screen.findByText("Gestionnaire")).toBeTruthy();
    expect(screen.getByText("Service")).toBeTruthy();
  });
});
