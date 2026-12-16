// Y-03-T04 — the employee Home (fixture through the real routes, RNTL + MSW): next pay date with
// its pay period (cards.next_pay from the pay schedule), the latest pay stub's take-home pay (and
// hidden by Privacy mode), leave available per type, requests waiting for approval (and leave
// requests waiting to send), the running-timer slot; terminated / no-leave package states.
import { configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { deviceStore } from "@/config/storage";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  EMPLOYEE_ORG,
  SICK,
  STUB_ID,
  VACATION,
  employeeEndpoints,
  renderEmployeeApp,
  stubRow,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { employeeBody } from "@/test/shell";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  server.use(...employeeEndpoints());
});

test("next pay date, latest stub, leave balances and pending requests", async () => {
  const app = await renderEmployeeApp("/me");
  expect(await screen.findByTestId("next-pay-date")).toHaveTextContent("January 1, 2027");
  expect(screen.getByTestId("next-pay-period")).toHaveTextContent(
    "Pay period 14 Dec 2026 – 27 Dec 2026",
  );
  expect(screen.getByTestId("latest-net")).toHaveTextContent("$2,047.38");
  expect(screen.getByText("Last pay: December 18, 2026")).toBeTruthy();
  const leave = await screen.findByTestId("leave-card");
  expect(
    within(screen.getByTestId(`home-leave-${VACATION}`)).getByText("10 days available"),
  ).toBeTruthy();
  expect(
    within(screen.getByTestId(`home-leave-${SICK}`)).getByText("3 days available"),
  ).toBeTruthy();
  expect(leave).toBeTruthy();
  expect(screen.getByTestId("pending-count")).toHaveTextContent("1 request waiting for approval");
  await fireEvent.press(screen.getByTestId("latest-stub-card"));
  await waitFor(() => expect(app.getPathname()).toBe(`/pay-stubs/${STUB_ID}`));
});

test("Privacy mode hides the take-home pay", async () => {
  deviceStore("numo9.privacy").set("privacy-mode", "1");
  await renderEmployeeApp("/me");
  const net = await screen.findByTestId("latest-net");
  expect(net).toHaveTextContent("••••••");
  expect(screen.queryByText("$2,047.38")).toBeNull();
});

test("a leave request waiting in the send queue is counted on Home", async () => {
  await getSendQueue().enqueue({
    type: "leave-draft",
    orgId: EMPLOYEE_ORG.id,
    payload: { policy: VACATION, start_date: "2027-02-01", end_date: "2027-02-01" },
    description: "Vacation",
  });
  await renderEmployeeApp("/me");
  expect(await screen.findByTestId("pending-waiting")).toHaveTextContent(
    "1 request is waiting to send",
  );
});

test("no pay schedule and no leave in the package: not scheduled, no leave cards", async () => {
  server.use(
    http.get(apiUrl("/api/v1/me/employee"), () =>
      HttpResponse.json({
        ...employeeBody(EMPLOYEE_ORG.id, {
          latest_pay: stubRow(STUB_ID, "2026-12-18", "2047.38"),
          next_pay: null,
        }),
        sections: { pay: true, leave: false, claims: false, timesheets: false, profile: true },
      }),
    ),
  );
  await renderEmployeeApp("/me");
  expect(await screen.findByText("Not scheduled yet")).toBeTruthy();
  expect(screen.queryByTestId("leave-card")).toBeNull();
  expect(screen.queryByTestId("pending-card")).toBeNull();
});

test("before the first payday: an explanation instead of the stub", async () => {
  server.use(
    http.get(apiUrl("/api/v1/me/employee"), () =>
      HttpResponse.json(employeeBody(EMPLOYEE_ORG.id, { latest_pay: null, next_pay: null })),
    ),
  );
  await renderEmployeeApp("/me");
  expect(await screen.findByTestId("latest-stub-none")).toHaveTextContent(
    "Your first pay stub appears here after your first payday.",
  );
});

test("fr-CA", async () => {
  await renderEmployeeApp("/me", "fr-CA");
  expect(await screen.findByTestId("latest-net")).toHaveTextContent("2 047,38 $");
  expect(screen.getByText("Dernier talon de paie")).toBeTruthy();
  expect(await screen.findByText("1 demande en attente d’approbation")).toBeTruthy();
});
