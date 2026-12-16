// Y-03-T23 — each employee notification (stub ready, slip issued, leave decision, claim decision /
// reimbursed, timesheet reminder) opens the right screen: the link parser for the web
// self-service links the backend sends, and a push tap through the real routes.
import { configure, screen, waitFor } from "@testing-library/react-native";

import { parseRecordLink, recordRoute } from "@/links";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  APPROVED_ID,
  CLAIM_REJECTED,
  EMPLOYEE_ORG,
  SLIP_ID,
  STUB_ID,
  employeeEndpoints,
  renderEmployeeApp,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { tapPush } from "@/test/push";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

const ORG = EMPLOYEE_ORG.id;

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  server.use(...employeeEndpoints());
});

describe("notifications open the right screen (Y-03-T23)", () => {
  const cases: [string, string][] = [
    [`/o/${ORG}/me/pay?stub=${STUB_ID}`, `/pay-stubs/${STUB_ID}`],
    [`/o/${ORG}/me/slips?slip=${SLIP_ID}`, `/slips/${SLIP_ID}`],
    [`/o/${ORG}/me/leave?request=${APPROVED_ID}`, `/leave/${APPROVED_ID}`],
    [`/o/${ORG}/me/claims?claim=${CLAIM_REJECTED}`, `/claims/${CLAIM_REJECTED}`],
    [`https://app.numo9.ca/o/${ORG}/me/claims/${CLAIM_REJECTED}/edit`, `/claims/${CLAIM_REJECTED}`],
    [`/o/${ORG}/me/timesheets?week=2026-12-14`, "/time"],
  ];

  test.each(cases)("%s → %s (parser)", (link, route) => {
    const parsed = parseRecordLink(link);
    expect(parsed).not.toBeNull();
    expect(recordRoute(parsed!.kind, parsed!.id).split("?")[0]).toBe(route);
  });

  test("refuses a self-service link without a record", () => {
    expect(parseRecordLink(`/o/${ORG}/me/pay`)).toBeNull();
    expect(parseRecordLink(`/o/${ORG}/me/claims?claim=../x`)).toBeNull();
  });

  test.each([
    [
      "stub ready",
      `/o/${ORG}/me/pay?stub=${STUB_ID}`,
      `/pay-stubs/${STUB_ID}`,
      "self_service.pay_stub_ready",
    ],
    [
      "slip issued",
      `/o/${ORG}/me/slips?slip=${SLIP_ID}`,
      `/slips/${SLIP_ID}`,
      "self_service.slip_issued",
    ],
    [
      "leave decision",
      `/o/${ORG}/me/leave?request=${APPROVED_ID}`,
      `/leave/${APPROVED_ID}`,
      "leave.request_approved",
    ],
    [
      "claim rejected",
      `/o/${ORG}/me/claims?claim=${CLAIM_REJECTED}`,
      `/claims/${CLAIM_REJECTED}`,
      "self_service.claim_rejected",
    ],
    [
      "claim reimbursed",
      `/o/${ORG}/me/claims?claim=${CLAIM_REJECTED}`,
      `/claims/${CLAIM_REJECTED}`,
      "self_service.claim_reimbursed",
    ],
    [
      "timesheet reminder",
      `/o/${ORG}/me/timesheets?week=2026-12-14`,
      "/time",
      "self_service.timesheet_reminder",
    ],
  ])("push tap: %s", async (_name, link, route, event) => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/requests/:id"), ({ params }) =>
        HttpResponse.json({ id: params.id }),
      ),
    );
    const app = await renderEmployeeApp("/me");
    await screen.findByTestId("employee-home");
    await tapPush({ data: { link, event, organisation: ORG, tag: "n-1" } });
    await waitFor(() => expect(app.getPathname()).toBe(route));
  });
});
