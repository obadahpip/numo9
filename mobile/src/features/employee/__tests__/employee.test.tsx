// Y-03-T24 / T25 — organisations, roles and the terminated state through the real routes:
// - T24 an employee of two organisations switches between them; a dual-role person switches
//   owner ↔ employee without signing in again;
// - T25 a terminated employee: banner, stubs and slips still readable, no request / claim / time
//   actions (and a 403 `self_service.ended` is recognised).
import { configure, fireEvent, screen, waitFor } from "@testing-library/react-native";

import { PermissionError } from "@/api";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { EMPLOYEE_ORG, STUB_ID, employeeEndpoints, renderEmployeeApp } from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import {
  ORG_IDS,
  employeeBody,
  organisation,
  renderApp,
  shellEndpoints,
  signedInSession,
} from "@/test/shell";

import { isSelfServiceEnded } from "../access";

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

describe("organisations and roles (Y-03-T24)", () => {
  const alder = organisation({
    id: ORG_IDS.alder,
    name: "Alder Bakery",
    membership: { role: "employee" },
  });

  test("an employee of two organisations switches between them without signing in again", async () => {
    const seen: string[] = [];
    server.use(
      ...shellEndpoints({
        organisations: [EMPLOYEE_ORG, alder],
        employees: { [EMPLOYEE_ORG.id]: true, [alder.id]: true },
      }),
    );
    // first match wins: this one before the shell's own /me/employee
    server.use(
      http.get(apiUrl("/api/v1/me/employee"), ({ request }) => {
        const org = request.headers.get("X-Numo9-Org") ?? "";
        seen.push(org);
        return HttpResponse.json({
          ...employeeBody(org),
          worker: { id: "w-1", name: org === alder.id ? "Ada at Alder" : "Ada Birch" },
        });
      }),
    );
    const app = await renderEmployeeApp("/me");
    expect(await screen.findByText("Hi Ada Birch")).toBeTruthy();
    await fireEvent.press(screen.getByTestId("org-switcher-button"));
    await fireEvent.press(await screen.findByTestId(`org-row-${alder.id}`));
    await waitFor(() => expect(useOrgStore.getState().activeOrgId).toBe(alder.id));
    await waitFor(() => expect(app.getPathname()).toBe("/me"));
    expect(await screen.findByText("Hi Ada at Alder")).toBeTruthy();
    expect(seen).toContain(alder.id);
  });

  test("dual role: owner ↔ employee from the header, no sign-in in between", async () => {
    const both = organisation({ membership: { role: "owner" } });
    server.use(...shellEndpoints({ organisations: [both], employees: { [both.id]: true } }));
    useOrgStore.getState().setActiveOrg(both.id, "owner");
    const { session } = await signedInSession("ada@birch.ca");
    const app = await renderApp({ session, initialUrl: "/" });
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    await fireEvent.press(await screen.findByTestId("role-switcher"));
    await waitFor(() => expect(app.getPathname()).toBe("/me"));
    expect(await screen.findByTestId("employee-home")).toBeTruthy();
    // the employee tabs work: Time
    await fireEvent.press(screen.getByTestId("tab-time"));
    await waitFor(() => expect(app.getPathname()).toBe("/time"));
    await fireEvent.press(screen.getByTestId("role-switcher"));
    await waitFor(() => expect(app.getPathname()).toBe("/home"));
    expect(session.store.getState().status).toBe("signedIn"); // never signed out / in again
  });
});

describe("terminated employee (Y-03-T25)", () => {
  const ended = () =>
    http.get(apiUrl("/api/v1/me/employee"), () =>
      HttpResponse.json({
        ...employeeBody(ORG),
        worker: {
          id: "w-1",
          name: "Ada Birch",
          status: "terminated",
          termination_date: "2026-11-30",
        },
        access: "read_only",
        access_until: "2027-11-30",
        sections: { pay: true, leave: false, claims: false, timesheets: false, profile: false },
      }),
    );

  test("Requests: banner, no new request or claim", async () => {
    server.use(ended());
    await renderEmployeeApp("/requests");
    expect(await screen.findByTestId("requests-ended")).toHaveTextContent(
      /^Your employment ended on November 30, 2026\. Your pay stubs and tax slips stay available until November 30, 2027\./,
    );
    expect(screen.queryByTestId("leave-new")).toBeNull();
    expect(screen.queryByTestId("claim-new")).toBeNull();
    expect(screen.queryByTestId("claims-section")).toBeNull();
  });

  test("Time: banner, no timer and no time actions; Home has no timer card", async () => {
    server.use(ended());
    const app = await renderEmployeeApp("/time");
    expect(await screen.findByTestId("time-ended")).toBeTruthy();
    expect(screen.queryByTestId("timer-card")).toBeNull();
    expect(screen.queryByTestId("time-add")).toBeNull();
    await fireEvent.press(screen.getByTestId("tab-me"));
    await waitFor(() => expect(app.getPathname()).toBe("/me"));
    expect(await screen.findByTestId("latest-net")).toBeTruthy(); // the pay stub still reads
    expect(screen.queryByTestId("home-timer")).toBeNull();
  });

  test("pay stubs and slips stay readable", async () => {
    server.use(ended());
    await renderEmployeeApp(`/pay-stubs/${STUB_ID}`);
    expect(await screen.findAllByText("$2,047.38")).toBeTruthy();
  });

  test("a 403 self_service.ended is recognised", () => {
    const error = new PermissionError(
      {
        status: 403,
        code: "self_service.ended",
        message: "Your access ended.",
        reference: "mob-1",
        body: {},
      },
      {},
    );
    expect(isSelfServiceEnded(error)).toBe(true);
  });
});
