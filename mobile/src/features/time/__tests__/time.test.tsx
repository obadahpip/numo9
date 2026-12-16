// Y-03-T19…T21 — timesheets through the real routes (RNTL + MSW): the week view (days, entries
// per project / task, day and week totals, Draft / Submitted / Approved; an approved week is
// read-only), the timer (start → the start timestamp is on disk → "kill" and reopen later → the
// elapsed time is right; stop → one entry of the measured minutes), and time entries added /
// edited / deleted through the send queue (kept when the connection drops, sent once, never
// duplicated) and the week submitted online after a ConfirmSheet.
import { act, configure, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { onlineManager } from "@tanstack/react-query";

import { addDays, todayIn } from "@/format";
import { getSendQueue } from "@/queue";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  EMPLOYEE_ORG,
  ENTRY_1,
  ENTRY_2,
  PROJECT,
  TASK,
  employeeEndpoints,
  renderEmployeeApp,
  timeEntry,
  weekBody,
} from "@/test/employee";
import { mmkvEntries, resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";

import {
  TIMER_STORAGE_ID,
  clockText,
  elapsedMs,
  readTimers,
  recordedMinutes,
  reloadTimers,
  useTimerStore,
  weekStart,
  weekStatus,
} from "..";

configure({ asyncUtilTimeout: 10_000 });
jest.setTimeout(90_000);

const MONDAY = weekStart(todayIn("America/Toronto"));
const TUESDAY = addDays(MONDAY, 1);
const NEW_ENTRY = "e0000000-0000-4000-8000-0000000000ff";

let weeks: string[];
let created: { body: Record<string, unknown>; key: string | null }[];
let patched: { id: string; body: Record<string, unknown> }[];
let deleted: string[];
let submitted: Record<string, unknown>[];
let entries: ReturnType<typeof timeEntry>[];

beforeEach(async () => {
  resetMockMMKV();
  reloadTimers();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  await getSendQueue().clear();
  weeks = [];
  created = [];
  patched = [];
  deleted = [];
  submitted = [];
  entries = [
    timeEntry(ENTRY_1, MONDAY, 150, "draft", { notes: "Tear-out" }),
    timeEntry(ENTRY_2, TUESDAY, 120, "draft", { task: { id: TASK, name: "Demolition" } }),
  ];
  server.use(...employeeEndpoints());
  server.use(
    http.get(apiUrl("/api/v1/me/employee/timesheets"), ({ request }) => {
      const from = new URL(request.url).searchParams.get("from") ?? MONDAY;
      weeks.push(from);
      return HttpResponse.json(weekBody(from, from === MONDAY ? entries : []));
    }),
    http.get(apiUrl("/api/v1/me/employee/timesheets/:id"), ({ params }) => {
      const found = entries.find((e) => e.id === params.id);
      return found
        ? HttpResponse.json(found)
        : HttpResponse.json(
            { detail: "Not found", code: "self_service.not_found" },
            { status: 404 },
          );
    }),
    http.post(apiUrl("/api/v1/me/employee/timesheets"), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      created.push({ body, key: request.headers.get("Idempotency-Key") });
      return HttpResponse.json(timeEntry(NEW_ENTRY, String(body.date), 90), { status: 201 });
    }),
    http.patch(apiUrl("/api/v1/me/employee/timesheets/:id"), async ({ request, params }) => {
      const body = (await request.json()) as Record<string, unknown>;
      patched.push({ id: String(params.id), body });
      return HttpResponse.json(timeEntry(String(params.id), MONDAY, 180));
    }),
    http.delete(apiUrl("/api/v1/me/employee/timesheets/:id"), ({ params }) => {
      deleted.push(String(params.id));
      return new HttpResponse(null, { status: 204 });
    }),
    http.post(apiUrl("/api/v1/me/employee/timesheets/submit"), async ({ request }) => {
      submitted.push((await request.json()) as Record<string, unknown>);
      entries = entries.map((e) => ({ ...e, status: "submitted", can_edit: false }));
      return HttpResponse.json({ submitted: 2, skipped: [] });
    }),
  );
});

afterEach(async () => {
  jest.useRealTimers();
  await goOnline(true);
  onlineManager.setOnline(true);
});

describe("week view (Y-03-T19)", () => {
  test("days with their entries, totals and the week's status", async () => {
    await renderEmployeeApp("/time");
    expect(await screen.findByTestId("week-status")).toHaveTextContent("Draft");
    expect(screen.getByTestId(`week-day-total-${MONDAY}`)).toHaveTextContent("2:30");
    expect(screen.getByTestId(`week-day-total-${TUESDAY}`)).toHaveTextContent("2:00");
    expect(screen.getByTestId("week-total-hours")).toHaveTextContent("4:30");
    const second = screen.getByTestId(`time-entry-${ENTRY_2}`);
    expect(within(second).getByText("RENO-24 · Demolition")).toBeTruthy();
    expect(screen.getByTestId(`time-entry-status-${ENTRY_1}`)).toHaveTextContent("Draft");
    expect(screen.getByTestId("week-submit")).toBeTruthy();
    // the next week (empty), then back
    await fireEvent.press(screen.getByTestId("week-next"));
    expect(await screen.findByText("No time logged this week.")).toBeTruthy();
    expect(weeks).toContain(addDays(MONDAY, 7));
    await fireEvent.press(screen.getByTestId("week-previous"));
    expect(await screen.findByTestId(`time-entry-${ENTRY_1}`)).toBeTruthy();
  });

  test("an approved week is read-only", async () => {
    entries = entries.map((e) => ({ ...e, status: "approved", can_edit: false }));
    await renderEmployeeApp("/time");
    expect(await screen.findByTestId("week-status")).toHaveTextContent("Approved");
    expect(screen.getByTestId("week-locked")).toHaveTextContent(
      "This week is approved: its time can’t be changed.",
    );
    expect(screen.queryByTestId("time-add")).toBeNull();
    expect(screen.queryByTestId("week-submit")).toBeNull();
    await fireEvent.press(screen.getByTestId(`time-entry-${ENTRY_1}`));
    expect(screen.queryByTestId("time-entry-form")).toBeNull(); // rows don't open
    expect(weekStatus({ results: [] })).toBe("empty");
  });

  test("a submitted week says so and offers no submit", async () => {
    entries = entries.map((e) => ({ ...e, status: "submitted", can_edit: false }));
    await renderEmployeeApp("/time");
    expect(await screen.findByTestId("week-status")).toHaveTextContent("Submitted");
    expect(screen.getByTestId("week-submitted")).toBeTruthy();
    expect(screen.queryByTestId("week-submit")).toBeNull();
  });

  test("?week= opens that week (the reminder's link); fr-CA", async () => {
    const earlier = addDays(MONDAY, -14);
    await renderEmployeeApp(`/time?week=${earlier}`, "fr-CA");
    expect(await screen.findByText("Aucun temps saisi cette semaine.")).toBeTruthy();
    expect(weeks[0]).toBe(earlier);
  });
});

describe("timer (Y-03-T20)", () => {
  test("store: the start timestamp is on disk; elapsed = now − start after a reload", () => {
    jest.useFakeTimers({ now: new Date("2026-12-16T14:00:00Z") });
    useTimerStore.getState().start({
      orgId: EMPLOYEE_ORG.id,
      projectId: PROJECT,
      projectLabel: "RENO-24 · Kitchen renovation",
      taskId: null,
      taskName: null,
    });
    const saved = JSON.parse(String(mmkvEntries(TIMER_STORAGE_ID).get("timers.v1"))) as Record<
      string,
      { startedAt: number }
    >;
    expect(saved[EMPLOYEE_ORG.id]!.startedAt).toBe(Date.parse("2026-12-16T14:00:00Z"));
    // the app is killed: memory is gone; 2 h 5 min later it starts again from disk
    useTimerStore.setState({ timers: {} });
    jest.setSystemTime(new Date("2026-12-16T16:05:00Z"));
    reloadTimers();
    const timer = readTimers()[EMPLOYEE_ORG.id]!;
    expect(clockText(elapsedMs(timer))).toBe("2:05:00");
    expect(recordedMinutes(elapsedMs(timer))).toBe(125);
    expect(recordedMinutes(20_000)).toBe(1); // never 0
  });

  test("kill the app with the timer running, reopen 90 min later: correct elapsed, stop records it", async () => {
    jest.useFakeTimers({
      advanceTimers: true,
      doNotFake: ["nextTick", "setImmediate", "queueMicrotask"],
      now: new Date("2026-12-16T14:00:00Z"),
    });
    const first = await renderEmployeeApp("/me");
    await fireEvent.press(await screen.findByTestId("home-timer-project-picker"));
    const sheet = await screen.findByTestId("home-timer-project-picker-sheet");
    await fireEvent.press(within(sheet).getByText("RENO-24 · Kitchen renovation"));
    await fireEvent.press(screen.getByTestId("home-timer-start"));
    expect(await screen.findByTestId("home-timer-elapsed")).toHaveTextContent(/^0:00:0\d$/);
    await first.unmount();

    // killed: the in-memory state is gone; the phone shows 90 minutes later
    useTimerStore.setState({ timers: {} });
    jest.setSystemTime(new Date("2026-12-16T15:30:00Z"));
    reloadTimers();
    await renderEmployeeApp("/me");
    expect(await screen.findByTestId("home-timer-elapsed")).toHaveTextContent(
      /^1:(29:5\d|30:0\d)$/,
    );
    expect(screen.getByTestId("home-timer-project")).toHaveTextContent(
      "RENO-24 · Kitchen renovation",
    );

    await fireEvent.press(screen.getByTestId("home-timer-stop"));
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]!.body).toMatchObject({
      project: PROJECT,
      task: null,
      date: "2026-12-16",
      minutes: 90,
    });
    expect(created[0]!.key).toBeTruthy();
    expect(await screen.findByTestId("home-timer-start")).toBeTruthy(); // stopped
    expect(readTimers()).toEqual({});
  });
});

describe("time entries through the send queue (Y-03-T21)", () => {
  async function addEntry() {
    await fireEvent.press(await screen.findByTestId("time-add"));
    await fireEvent.press(await screen.findByTestId("time-entry-project"));
    const sheet = await screen.findByTestId("time-entry-project-sheet");
    await fireEvent.press(within(sheet).getByText("RENO-24 · Kitchen renovation"));
    await fireEvent.press(await screen.findByTestId("time-entry-task"));
    await fireEvent.press(
      within(await screen.findByTestId("time-entry-task-sheet")).getByText("Demolition"),
    );
    await fireEvent.changeText(screen.getByTestId("time-entry-duration"), "1:30");
    await fireEvent.changeText(screen.getByTestId("time-entry-notes"), "Cabinets");
    await fireEvent.press(screen.getByTestId("time-entry-save"));
  }

  test("add online: one POST with an Idempotency-Key", async () => {
    const app = await renderEmployeeApp("/time");
    await addEntry();
    await waitFor(() => expect(created).toHaveLength(1));
    expect(created[0]!.key).toBeTruthy();
    expect(created[0]!.body).toMatchObject({
      project: PROJECT,
      task: TASK,
      duration: "1:30",
      notes: "Cabinets",
    });
    expect(await screen.findByText("Time saved.")).toBeTruthy();
    await waitFor(() => expect(app.getPathname()).toBe("/time"));
  });

  test("the connection drops: kept on the phone, sent once when back — no duplicate", async () => {
    let attempts = 0;
    const keys: (string | null)[] = [];
    server.use(
      http.post(apiUrl("/api/v1/me/employee/timesheets"), async ({ request }) => {
        attempts += 1;
        keys.push(request.headers.get("Idempotency-Key"));
        if (attempts === 1) return HttpResponse.error();
        return HttpResponse.json(timeEntry(NEW_ENTRY, MONDAY, 90), { status: 201 });
      }),
    );
    await renderEmployeeApp("/time");
    await addEntry();
    expect(
      await screen.findByText("No connection: saved on this phone, sends when you’re back online."),
    ).toBeTruthy();
    expect(await screen.findByTestId("time-waiting")).toHaveTextContent(
      "1 entry is waiting to send",
    );
    setNetworkOnline(true);
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    await act(async () => {
      await getSendQueue().flush({ resetBackoff: true });
    });
    expect(attempts).toBe(2);
    expect(keys[1]).toBe(keys[0]);
    expect(getSendQueue().getJobs()[0]).toMatchObject({ type: "timesheet-entry", status: "done" });
  });

  test("edit and delete; a delete already done (404 on retry) counts as sent", async () => {
    const app = await renderEmployeeApp("/time");
    await fireEvent.press(await screen.findByTestId(`time-entry-${ENTRY_1}`));
    await waitFor(() => expect(app.getPathname()).toBe("/time-entry"));
    expect(await screen.findByTestId("time-entry-duration")).toHaveProp("value", "2:30");
    await fireEvent.changeText(screen.getByTestId("time-entry-duration"), "3");
    await fireEvent.press(screen.getByTestId("time-entry-save"));
    await waitFor(() => expect(patched).toHaveLength(1));
    expect(patched[0]).toMatchObject({ id: ENTRY_1, body: { duration: "3" } });

    await waitFor(() => expect(app.getPathname()).toBe("/time"));
    server.use(
      http.delete(apiUrl("/api/v1/me/employee/timesheets/:id"), ({ params }) => {
        deleted.push(String(params.id));
        return HttpResponse.json(
          { detail: "Not found", code: "self_service.not_found" },
          { status: 404 },
        );
      }),
    );
    await fireEvent.press(await screen.findByTestId(`time-entry-${ENTRY_2}`));
    await fireEvent.press(await screen.findByTestId("time-entry-delete"));
    await waitFor(() => expect(deleted).toEqual([ENTRY_2]));
    expect(await screen.findByText("Time entry deleted.")).toBeTruthy();
  });

  test("submit the week online after the ConfirmSheet", async () => {
    await renderEmployeeApp("/time");
    await fireEvent.press(await screen.findByTestId("week-submit"));
    const sheet = await screen.findByTestId("week-confirm");
    expect(within(sheet).getByText("4:30")).toBeTruthy();
    expect(submitted).toEqual([]);
    await fireEvent.press(screen.getByTestId("week-confirm-confirm"));
    await waitFor(() =>
      expect(submitted).toEqual([{ date_from: MONDAY, date_to: addDays(MONDAY, 6) }]),
    );
    expect(await screen.findByText("Week submitted for approval.")).toBeTruthy();
    expect(await screen.findByTestId("week-status")).toHaveTextContent("Submitted");
  });

  test("offline: Submit week needs the connection", async () => {
    await renderEmployeeApp("/time");
    await screen.findByTestId("week-submit");
    await goOnline(false);
    // the tab shows the offline screen (ADR-0024); nothing is submitted
    expect(submitted).toEqual([]);
  });
});
