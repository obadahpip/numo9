// Y-03-T28 — accessibility pass of every employee screen (Phase 7 §3.1 principle 9, §3.6).
//
// Same audit as the owner screens (src/__tests__/a11y-owner.test.tsx, rules in src/test/a11y.ts):
// each employee route in the real app with the employee fixtures (src/test/employee.ts), en-CA and
// fr-CA, at 100 % and 200 % text — roles, labels, ≥ 44 pt targets, no truncated heading or amount,
// no text that opts out of scaling or sits in a fixed-height box, decorative-or-labelled images,
// a heading per screen. The lint gate and token contrast run once, in the owner file. The
// VoiceOver / TalkBack walkthrough needs a device: docs/mobile/a11y-walkthrough.md.
import { fireEvent, screen } from "@testing-library/react-native";

import { setPdfDevice, type PdfDevice } from "@/features/pay";
import { createSendQueue, setSendQueueForTests } from "@/queue";
import { auditScreen, type Locale, type Opener, type ScreenCase } from "@/test/a11yHarness";
import {
  APPROVED_ID,
  CLAIM_DRAFT,
  CLAIM_REJECTED,
  EMPLOYEE_ORG,
  PENDING_ID,
  SLIP_ID,
  STUB_ID,
  employeeEndpoints,
  leaveRequest,
} from "@/test/employee";
import { notificationEndpoints } from "@/test/a11yFixtures";
import { homeEndpoint, needsYouEndpoint, SECTIONS } from "@/test/fixtures/home";
import { resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { setNetworkOnline } from "@/test/net";
import { renderApp, shellEndpoints, signedInSession } from "@/test/shell";
import { useOrgStore } from "@/state";

jest.setTimeout(120_000);

const openEmployee: Opener = async (url, handlers, locale) => {
  useOrgStore.getState().setActiveOrg(EMPLOYEE_ORG.id, "employee");
  server.use(...employeeEndpoints(), ...handlers);
  const { session } = await signedInSession("ada@birch.ca");
  return renderApp({ session, initialUrl: url, locale });
};

/** A person who is both owner and employee: the header's role switcher. */
const openBoth: Opener = async (url, handlers, locale) => {
  const both = { ...EMPLOYEE_ORG, membership: { role: "owner" as const } };
  useOrgStore.getState().setActiveOrg(both.id, "owner");
  // The owner membership first: MSW answers with the first matching handler.
  server.use(
    ...shellEndpoints({ organisations: [both], employees: { [both.id]: true } }),
    ...employeeEndpoints(),
    ...handlers,
  );
  const { session } = await signedInSession("ada@birch.ca");
  return renderApp({ session, initialUrl: url, locale });
};

const press = async (testID: string) =>
  fireEvent.press(await screen.findByTestId(testID, {}, { timeout: 10_000 }));

const leaveRequestEndpoint = () => [
  http.get(apiUrl("/api/v1/me/employee/leave/requests/:id"), ({ params }) =>
    HttpResponse.json(
      leaveRequest(String(params.id), params.id === APPROVED_ID ? "approved" : "submitted", {
        holidays: [{ date: "2027-01-12", name: "Test Day", name_fr: "Jour test", observed: false }],
      }),
    ),
  ),
];

const noDevice: PdfDevice = {
  savedUri: () => null,
  download: async (_url, org, name) => `file:///documents/${org}/${name}`,
  share: async () => undefined,
  open: async () => undefined,
};

export const EMPLOYEE_SCREENS: (ScreenCase & { opener?: Opener })[] = [
  { name: "Employee home", url: "/me", ready: "employee-home" },
  { name: "Pay — pay stubs", url: "/pay", ready: "stubs-list" },
  {
    name: "Pay — T4 / T4A slips",
    url: "/pay",
    ready: "stubs-list",
    then: async () => {
      await press("pay-segments-slips");
      await screen.findByTestId("slips-list", {}, { timeout: 10_000 });
    },
  },
  { name: "Pay stub", url: `/pay-stubs/${STUB_ID}`, ready: "stub-detail" },
  { name: "Tax slip", url: `/slips/${SLIP_ID}` },
  { name: "Requests — leave and expense claims", url: "/requests", ready: "requests-tab" },
  {
    name: "Leave request (pending)",
    url: `/leave/${PENDING_ID}`,
    ready: "leave-detail-status",
    handlers: leaveRequestEndpoint,
  },
  {
    name: "Leave request (approved)",
    url: `/leave/${APPROVED_ID}`,
    ready: "leave-detail-status",
    handlers: leaveRequestEndpoint,
  },
  { name: "New leave request", url: "/leave/new" },
  { name: "Leave balances", url: "/leave/balances" },
  { name: "New expense claim", url: "/claims/new" },
  { name: "New mileage claim", url: "/claims/new?kind=mileage", pathname: "/claims/new" },
  { name: "Expense claim (draft)", url: `/claims/${CLAIM_DRAFT}`, ready: "claim-detail-status" },
  {
    name: "Expense claim (rejected)",
    url: `/claims/${CLAIM_REJECTED}`,
    ready: "claim-detail-status",
  },
  { name: "Timesheet week", url: "/time", ready: "week-status" },
  { name: "Time entry", url: "/time-entry?date=2026-12-16", pathname: "/time-entry" },
  { name: "Profile", url: "/profile", ready: "profile-name" },
  { name: "Notifications", url: "/notifications", handlers: notificationEndpoints },
  {
    name: "Role switcher (owner and employee)",
    url: "/home",
    pathname: "/home",
    opener: openBoth,
    handlers: () => [homeEndpoint(EMPLOYEE_ORG.id, SECTIONS), needsYouEndpoint()],
    then: async () => {
      await press("role-switcher");
      await screen.findByTestId("employee-home", {}, { timeout: 10_000 });
    },
  },
];

const LOCALES: Locale[] = ["en-CA", "fr-CA"];

let previousDevice: PdfDevice;
beforeEach(() => {
  resetMoreState();
  setNetworkOnline(true);
  previousDevice = setPdfDevice(noDevice);
  setSendQueueForTests(createSendQueue({ baseDelayMs: 5, maxDelayMs: 20, random: () => 0 }));
});
afterEach(() => {
  setPdfDevice(previousDevice);
  setSendQueueForTests(null);
});

describe.each(EMPLOYEE_SCREENS.map((c) => [c.name, c] as const))("%s", (_name, c) => {
  test.each(LOCALES)("%s at 100 %% and 200 %% text", async (locale) => {
    const result = await auditScreen(c, { locale, open: c.opener ?? openEmployee });
    expect(result.unhandled).toEqual([]);
    expect(result.findings).toEqual([]);
    expect(result.headings.length).toBeGreaterThan(0);
  });
});
