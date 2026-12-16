// Y-03-T10…T13 — leave through the real routes (RNTL + MSW): balances by type with the accrual
// explanation, statutory holiday info and the year selector; the request form's working-days
// preview ("Uses 3 of 10 days"); the server's verdicts (not enough balance, overlap — blocked,
// past dates — warned); a request sent while the connection drops is kept in the send queue and
// sent ONCE when it comes back (same Idempotency-Key); the requests list with statuses and
// "Cancel request" with a 5 s Undo before the cancel is sent; the Requests tab's sections.
import { act, configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { onlineManager } from "@tanstack/react-query";

import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  APPROVED_ID,
  PENDING_ID,
  SICK,
  STAT,
  VACATION,
  employeeEndpoints,
  leaveBody,
  leaveRequest,
  renderEmployeeApp,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";

import { REQUESTS_SECTIONS, setAttachmentDevice, type AttachmentDevice } from "..";

// The whole app renders per test (real routes): give the shared CI cores time.
configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(60_000);

function preview(overrides: object = {}) {
  return {
    worker: { id: "w-1", name: "Ada Birch" },
    policy: {
      id: VACATION,
      name: "Vacation",
      leave_type: "vacation",
      has_balance: true,
      hours_per_day: "7.5",
      allow_negative: false,
      negative_limit_days: null,
    },
    start_date: "2027-02-01",
    end_date: "2027-02-03",
    calendar_days: 3,
    weekend_days: 0,
    holidays: [],
    working_dates: ["2027-02-01", "2027-02-02", "2027-02-03"],
    requested: "3",
    requested_hours: "22.5",
    balance: "13",
    pending: "3",
    available: "10",
    after: "7",
    verdict: "ok",
    code: "",
    approver: { kind: "manager", name: "Omar Haddad" },
    checks: [],
    ...overrides,
  };
}

let previews: URLSearchParams[];
let created: { body: Record<string, unknown>; key: string | null }[];

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  previews = [];
  created = [];
  server.use(
    ...employeeEndpoints(),
    http.get(apiUrl("/api/v1/me/employee/leave/preview"), ({ request }) => {
      previews.push(new URL(request.url).searchParams);
      return HttpResponse.json(preview());
    }),
    http.post(apiUrl("/api/v1/me/employee/leave/requests"), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      created.push({ body, key: request.headers.get("Idempotency-Key") });
      return HttpResponse.json(leaveRequest("9d000000-0000-4000-8000-0000000000aa", "submitted"), {
        status: 201,
      });
    }),
    http.get(apiUrl("/api/v1/me/employee/leave/requests/:id"), ({ params }) =>
      HttpResponse.json(
        leaveRequest(String(params.id), params.id === APPROVED_ID ? "approved" : "submitted", {
          holidays: [
            { date: "2027-01-12", name: "Test Day", name_fr: "Jour test", observed: false },
          ],
        }),
      ),
    ),
  );
});

afterEach(async () => {
  await goOnline(true);
  onlineManager.setOnline(true); // the next test's app starts online
  jest.useRealTimers();
});

/** Fill the form: Vacation, Feb 1 → Feb 3, 2027 (the date picker's day buttons). */
async function fillForm() {
  await fireEvent.press(await screen.findByTestId("leave-type"));
  const sheet = await screen.findByTestId("leave-type-sheet");
  await fireEvent.press(within(sheet).getAllByText("Vacation")[0]!);
  await fireEvent.press(screen.getByTestId("leave-start"));
  await pickDate("leave-start-picker", "2027-02-01");
  await fireEvent.press(screen.getByTestId("leave-end"));
  await pickDate("leave-end-picker", "2027-02-03");
}

async function pickDate(picker: string, iso: string) {
  const sheet = await screen.findByTestId(picker);
  // move to the month, then press the day
  for (let i = 0; i < 24 && !within(sheet).queryByTestId(`${picker}-day-${iso}`); i += 1) {
    await fireEvent.press(within(sheet).getByLabelText("Next month"));
  }
  await fireEvent.press(within(sheet).getByTestId(`${picker}-day-${iso}`));
}

describe("leave balances (Y-03-T10)", () => {
  test("by type, with the accrual explanation, statutory info and the year selector", async () => {
    await renderEmployeeApp("/leave/balances");
    const vacation = await screen.findByTestId(`balance-${VACATION}`);
    expect(
      within(screen.getByTestId(`balance-${VACATION}-days`)).getByText("13 days"),
    ).toBeTruthy();
    expect(
      within(screen.getByTestId(`balance-${VACATION}-pending`)).getByText("3 days"),
    ).toBeTruthy();
    expect(
      within(screen.getByTestId(`balance-${VACATION}-available`)).getByText("10 days"),
    ).toBeTruthy();
    expect(screen.getByTestId(`balance-${VACATION}-amount`)).toHaveTextContent("$1,356.00");
    expect(
      within(vacation).getByText("You earn vacation pay of 4 % of your earnings each pay period."),
    ).toBeTruthy();
    expect(
      within(vacation).getByText("2 weeks of vacation a year after 3 years of service"),
    ).toBeTruthy();
    expect(within(vacation).getByText("From March 1, 2028: 3 weeks a year")).toBeTruthy();
    const sick = screen.getByTestId(`balance-${SICK}`);
    expect(within(sick).getByText("You get 3 days at the start of each year.")).toBeTruthy();
    expect(
      within(screen.getByTestId(`no-balance-${STAT}`)).getByText(/Statutory holidays are paid/),
    ).toBeTruthy();
    expect(screen.getByText("Balances on December 16, 2026")).toBeTruthy();

    await fireEvent.press(screen.getByText("2025"));
    expect(await screen.findByText("Balances on December 31, 2025")).toBeTruthy();
    expect(within(screen.getByTestId(`balance-${VACATION}-days`)).getByText("6 days")).toBeTruthy();
  });
});

describe("leave request form (Y-03-T11, T12)", () => {
  test("a 3-day request shows “Uses 3 of 10 days” from the server's preview", async () => {
    await renderEmployeeApp("/leave/new");
    await fillForm();
    expect(await screen.findByText("Uses 3 of 10 days")).toBeTruthy();
    expect(screen.getByText("7 days left after this request")).toBeTruthy();
    expect(screen.getByText("Goes to Omar Haddad for approval")).toBeTruthy();
    const last = previews[previews.length - 1]!;
    expect(last.get("policy")).toBe(VACATION);
    expect(last.get("start_date")).toBe("2027-02-01");
    expect(last.get("end_date")).toBe("2027-02-03");
    // half day: the flag goes to the server, which counts again
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/preview"), ({ request }) => {
        previews.push(new URL(request.url).searchParams);
        return HttpResponse.json(preview({ requested: "2.5", after: "7.5" }));
      }),
    );
    await fireEvent.press(screen.getByTestId("leave-afternoon"));
    expect(await screen.findByText("Uses 2.5 of 10 days")).toBeTruthy();
    expect(previews[previews.length - 1]!.get("starts_afternoon")).toBe("true");
  });

  test("holidays and weekends are named as not counted", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/preview"), () =>
        HttpResponse.json(
          preview({
            weekend_days: 2,
            requested: "2",
            holidays: [
              {
                date: "2027-02-15",
                name: "Family Day",
                name_fr: "Jour de la famille",
                observed: false,
              },
            ],
          }),
        ),
      ),
    );
    await renderEmployeeApp("/leave/new");
    await fillForm();
    expect(await screen.findByText("Family Day (15 Feb 2027) not counted")).toBeTruthy();
    expect(screen.getByText("2 weekend days not counted")).toBeTruthy();
  });

  test("not enough balance: the server's verdict blocks sending", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/preview"), () =>
        HttpResponse.json(
          preview({ requested: "12", after: "-2", verdict: "fix", code: "leave.request.balance" }),
        ),
      ),
    );
    await renderEmployeeApp("/leave/new");
    await fillForm();
    expect(
      await screen.findByText(
        "You have 10 days available. Shorten the request or choose another type of leave.",
      ),
    ).toBeTruthy();
    expect(screen.getByTestId("leave-send")).toBeDisabled();
  });

  test("an overlapping request is blocked with a message; past dates only warn", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/preview"), () =>
        HttpResponse.json(
          preview({
            checks: [
              {
                code: "leave.request.overlap",
                verdict: "fix",
                requests: [
                  {
                    id: PENDING_ID,
                    start_date: "2027-01-11",
                    end_date: "2027-01-13",
                    status: "submitted",
                    policy: "Vacation",
                  },
                ],
              },
              { code: "leave.request.past_dated", verdict: "check" },
            ],
          }),
        ),
      ),
    );
    await renderEmployeeApp("/leave/new");
    await fillForm();
    expect(
      await screen.findByText(
        "These dates overlap your Vacation request for 11 Jan 2027 – 13 Jan 2027 (Pending). Change the dates or cancel that request first.",
      ),
    ).toBeTruthy();
    expect(screen.getByTestId("leave-verdict-leave.request.past_dated")).toBeTruthy();
    expect(screen.getByTestId("leave-send")).toBeDisabled();
  });

  test("past-dated alone is a warning: the request can be sent", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave/preview"), () =>
        HttpResponse.json(
          preview({ checks: [{ code: "leave.request.past_dated", verdict: "check" }] }),
        ),
      ),
    );
    await renderEmployeeApp("/leave/new");
    await fillForm();
    expect(
      await screen.findByText(
        "This leave starts in the past. You can still send it; your approver will see the dates.",
      ),
    ).toBeTruthy();
    expect(screen.getByTestId("leave-send")).not.toBeDisabled();
  });

  test("sent online: one POST with an Idempotency-Key, note and attachment", async () => {
    const device: AttachmentDevice = {
      pick: async () => ({
        uri: "file:///note.pdf",
        name: "doctor-note.pdf",
        size: 1200,
        mimeType: "application/pdf",
      }),
      send: jest.fn(async () => undefined),
    };
    const previous = setAttachmentDevice(device);
    server.use(
      http.post(apiUrl("/api/v1/o/:org/me/uploads"), () =>
        HttpResponse.json(
          {
            document: { id: "d0c00000-0000-4000-8000-000000000001", name: "doctor-note.pdf" },
            upload: { url: "https://storage.numo9.test/up", fields: { key: "k" } },
            max_size: 26214400,
          },
          { status: 201 },
        ),
      ),
      http.post(apiUrl("/api/v1/o/:org/me/uploads/:id/finalize"), () =>
        HttpResponse.json({ id: "d0c00000-0000-4000-8000-000000000001", name: "doctor-note.pdf" }),
      ),
    );
    try {
      const app = await renderEmployeeApp("/leave/new");
      await fillForm();
      await screen.findByText("Uses 3 of 10 days");
      await fireEvent.changeText(screen.getByTestId("leave-note"), "Family visit");
      await fireEvent.press(screen.getByTestId("leave-attach"));
      expect(await screen.findByTestId("leave-attachment-name")).toHaveTextContent(
        "doctor-note.pdf",
      );
      await fireEvent.press(screen.getByTestId("leave-send"));
      await waitFor(() => expect(created).toHaveLength(1));
      expect(created[0]!.key).toBeTruthy();
      expect(created[0]!.body).toMatchObject({
        policy: VACATION,
        start_date: "2027-02-01",
        end_date: "2027-02-03",
        note: "Family visit",
        attachments: ["d0c00000-0000-4000-8000-000000000001"],
        submit: true,
      });
      expect(await screen.findByText("Your request was sent for approval.")).toBeTruthy();
      await waitFor(() => expect(app.getPathname()).not.toBe("/leave/new"));
      expect(device.send).toHaveBeenCalledWith(
        "https://storage.numo9.test/up",
        { key: "k" },
        expect.objectContaining({ name: "doctor-note.pdf" }),
      );
    } finally {
      setAttachmentDevice(previous);
    }
  });

  test("the server refuses (overlap at send time): the draft stays in the form with the message", async () => {
    server.use(
      http.post(apiUrl("/api/v1/me/employee/leave/requests"), () =>
        HttpResponse.json(
          {
            detail: "This leave overlaps another request of the same employee.",
            code: "leave.request.overlap",
          },
          { status: 400 },
        ),
      ),
    );
    await renderEmployeeApp("/leave/new");
    await fillForm();
    await screen.findByText("Uses 3 of 10 days");
    await fireEvent.press(screen.getByTestId("leave-send"));
    expect(await screen.findByTestId("leave-form-error")).toHaveTextContent(
      "This leave overlaps another request of the same employee.",
    );
    expect(screen.getByTestId("leave-form")).toBeTruthy(); // still on the form
    expect(getSendQueue().getJobs()).toHaveLength(0); // not left in the queue
  });

  test("connection drops while sending: kept in the queue, sent once when back online", async () => {
    let attempts = 0;
    const keys: (string | null)[] = [];
    server.use(
      http.post(apiUrl("/api/v1/me/employee/leave/requests"), async ({ request }) => {
        attempts += 1;
        keys.push(request.headers.get("Idempotency-Key"));
        if (attempts === 1) return HttpResponse.error(); // the connection drops
        return HttpResponse.json(
          leaveRequest("9d000000-0000-4000-8000-0000000000bb", "submitted"),
          {
            status: 201,
          },
        );
      }),
    );
    const app = await renderEmployeeApp("/leave/new");
    await fillForm();
    await screen.findByText("Uses 3 of 10 days");
    await fireEvent.press(screen.getByTestId("leave-send"));
    expect(
      await screen.findByText(
        "No connection: your request is saved on this phone and sends when you’re back online.",
      ),
    ).toBeTruthy();
    await waitFor(() => expect(app.getPathname()).not.toBe("/leave/new"));
    const [job] = getSendQueue().getJobs();
    expect(job).toMatchObject({ type: "leave-draft", status: "pending" });
    expect(job!.payload).toMatchObject({ policy: VACATION, start_date: "2027-02-01" });

    // back online: the queue sends it — once, with the same key
    setNetworkOnline(true);
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    expect(attempts).toBe(2);
    expect(keys[1]).toBe(keys[0]);
    expect(getSendQueue().getJobs()[0]).toMatchObject({ status: "done" });
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    expect(attempts).toBe(2); // never sent twice
  });
});

describe("requests list and cancel (Y-03-T13)", () => {
  test("statuses (Pending / Approved), filter, and the expense-claims slot", async () => {
    await renderEmployeeApp("/requests");
    const pending = await screen.findByTestId(`leave-status-${PENDING_ID}`);
    expect(pending).toHaveTextContent("Pending");
    expect(screen.getByTestId(`leave-status-${APPROVED_ID}`)).toHaveTextContent("Approved");
    expect(
      within(screen.getByTestId(`leave-row-${PENDING_ID}`)).getByText(/3 working days/),
    ).toBeTruthy();
    await fireEvent.press(within(screen.getByTestId("leave-filter")).getByText("Approved"));
    expect(screen.queryByTestId(`leave-row-${PENDING_ID}`)).toBeNull();
    expect(screen.getByTestId(`leave-row-${APPROVED_ID}`)).toBeTruthy();
    await fireEvent.press(within(screen.getByTestId("leave-filter")).getByText("Cancelled"));
    expect(screen.getByText("No request with this status")).toBeTruthy();
    expect(REQUESTS_SECTIONS.map((s) => s.key)).toEqual(["leave", "expenseClaims"]);
  });

  test("cancel shows Undo for 5 s; Undo sends nothing", async () => {
    let cancels = 0;
    server.use(
      http.post(apiUrl("/api/v1/me/employee/leave/requests/:id/cancel"), ({ params }) => {
        cancels += 1;
        return HttpResponse.json(leaveRequest(String(params.id), "cancelled"));
      }),
    );
    await renderEmployeeApp(`/leave/${PENDING_ID}`);
    expect(await screen.findByTestId("leave-detail-status")).toHaveTextContent("Pending");
    expect(screen.getByText("Test Day (12 Jan 2027) not counted")).toBeTruthy();
    jest.useFakeTimers({ doNotFake: ["nextTick", "setImmediate", "queueMicrotask"] });
    await fireEvent.press(screen.getByTestId("leave-cancel"));
    expect(screen.getByTestId("leave-detail-status")).toHaveTextContent("Cancelled");
    expect(screen.getByText("Request for 11 Jan 2027 – 13 Jan 2027 cancelled")).toBeTruthy();
    await fireEvent.press(screen.getByText("Undo"));
    expect(screen.getByTestId("leave-detail-status")).toHaveTextContent("Pending");
    await act(async () => {
      jest.advanceTimersByTime(6000);
    });
    jest.useRealTimers();
    expect(cancels).toBe(0);
    expect(screen.getByTestId("leave-cancel")).toBeTruthy();
  });

  test("without Undo the cancel is sent once after 5 s", async () => {
    const sent: string[] = [];
    server.use(
      http.post(apiUrl("/api/v1/me/employee/leave/requests/:id/cancel"), ({ params }) => {
        sent.push(String(params.id));
        return HttpResponse.json(leaveRequest(String(params.id), "cancelled"));
      }),
    );
    await renderEmployeeApp(`/leave/${PENDING_ID}`);
    await screen.findByTestId("leave-cancel");
    jest.useFakeTimers({ doNotFake: ["nextTick", "setImmediate", "queueMicrotask"] });
    await fireEvent.press(screen.getByTestId("leave-cancel"));
    await act(async () => {
      jest.advanceTimersByTime(4900);
    });
    expect(sent).toEqual([]); // still within the Undo window
    await act(async () => {
      jest.advanceTimersByTime(200);
    });
    jest.useRealTimers();
    await waitFor(() => expect(sent).toEqual([PENDING_ID]));
  });

  test("an approved request has no Cancel here", async () => {
    await renderEmployeeApp(`/leave/${APPROVED_ID}`);
    expect(await screen.findByTestId("leave-detail-status")).toHaveTextContent("Approved");
    expect(screen.queryByTestId("leave-cancel")).toBeNull();
    expect(screen.getByText(/Approved by Omar Haddad on/)).toBeTruthy();
  });

  test("fr-CA: statuses and the balance line in French", async () => {
    await renderEmployeeApp("/requests", "fr-CA");
    expect(await screen.findByTestId(`leave-status-${PENDING_ID}`)).toHaveTextContent("En attente");
    expect(screen.getByText("Demander un congé")).toBeTruthy();
    expect(screen.getAllByText("10 jours disponibles").length).toBeGreaterThan(0);
  });

  test("no request yet: the empty state", async () => {
    server.use(
      http.get(apiUrl("/api/v1/me/employee/leave"), () =>
        HttpResponse.json(leaveBody(2026, { requests: [] })),
      ),
    );
    await renderEmployeeApp("/requests");
    expect(await screen.findByText("You haven't asked for time off yet.")).toBeTruthy();
  });
});
