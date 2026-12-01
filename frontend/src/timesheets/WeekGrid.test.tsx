import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { TimeEntry } from "./api";
import { DANA, FIT, MONDAY, ORG, VISIT, entryPage, options, timeEntry } from "./fixtures";
import { WeekGrid } from "./WeekGrid";

/**
 * J-02-T08 — week grid: typed "1:30" and "1.5" both store 90 minutes; Tab across days, Enter
 * down, Esc restores; refusals stay on the cell; totals; rejected reason; submit week.
 */
interface Sent {
  url: string;
  method: string;
  body: Record<string, unknown> | null;
}

function serve(
  entries: TimeEntry[],
  answer?: (sent: Sent) => { status?: number; body: unknown } | null,
) {
  const sent: Sent[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const call = {
          url,
          method: init?.method ?? "GET",
          body: init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null,
        };
        sent.push(call);
        const custom = answer?.(call);
        if (custom) return custom;
        if (url.includes("/time-entries/options")) return { body: options };
        if (url.includes("/time-entries/cell")) {
          return { body: { minutes: call.body?.minutes, entries: [] } };
        }
        if (url.includes("/time-entries/submit")) {
          return { body: { submitted: 2, minutes: 570, entries: [], skipped: [] } };
        }
        return { body: entryPage(entries) };
      }),
    ),
  );
  return sent;
}

const week = [
  timeEntry({ date: MONDAY, minutes: 450 }),
  timeEntry({ date: "2026-11-24", minutes: 360 }),
  timeEntry({
    project: FIT,
    task: VISIT,
    billable: false,
    minutes: 30,
    status: "rejected",
    status_label: "Rejected",
    rejection_reason: "Site visit was on the 26th — move it.",
    decided_by: DANA,
  }),
  timeEntry({
    project: FIT,
    task: VISIT,
    billable: false,
    date: "2026-11-27",
    minutes: 120,
    status: "submitted",
    status_label: "Submitted",
    can_edit: false,
  }),
];

const cell = (name: RegExp) => screen.getByRole("textbox", { name });

describe("WeekGrid (J-02-T08)", () => {
  it("shows the week's rows, totals and the rejected reason", async () => {
    serve(week);
    const { container } = renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    expect(await screen.findByText("Nov 23 – Nov 29, 2026")).toBeInTheDocument();
    expect(
      await screen.findByRole("textbox", { name: /RENO-24 · Demolition, Monday, Nov 23/ }),
    ).toHaveValue("7:30");
    expect(cell(/RENO-24 · Demolition, Tuesday, Nov 24/)).toHaveValue("6:00");
    expect(cell(/FIT-07 · Site visit \(No\), Friday, Nov 27/)).toHaveAttribute("readonly");
    expect(
      screen.getByText(/Rejected by Dana Lee: “Site visit was on the 26th — move it.”/),
    ).toBeInTheDocument();
    const totals = screen.getByRole("row", { name: /Day total/ });
    expect(within(totals).getByText("8:00")).toBeInTheDocument();
    expect(within(totals).getByText("16:00")).toBeInTheDocument();
    // Draft 13:30 + rejected 0:30 are sent; the submitted 2:00 isn't again.
    expect(screen.getByRole("button", { name: "Submit week (14:00 h)" })).toBeEnabled();
    await expectNoAxeViolations(container);
  });

  it.each(["1:30", "1.5"])("typing %s stores 90 minutes", async (typed) => {
    const sent = serve(week);
    renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    const wed = await screen.findByRole("textbox", {
      name: /RENO-24 · Demolition, Wednesday, Nov 25/,
    });
    await userEvent.click(wed);
    await userEvent.type(wed, typed);
    await userEvent.tab();
    await waitFor(() => expect(sent.some((s) => s.url.endsWith("/time-entries/cell"))).toBe(true));
    const put = sent.find((s) => s.url.endsWith("/time-entries/cell"))!;
    expect(put.method).toBe("PUT");
    expect(put.body).toMatchObject({
      project: week[0]!.project.id,
      task: week[0]!.task!.id,
      date: "2026-11-25",
      billable: true,
      minutes: 90,
    });
    // Tab moved to the next day of the same row.
    expect(cell(/RENO-24 · Demolition, Thursday, Nov 26/)).toHaveFocus();
  });

  it("Enter moves down, Esc restores, a bad duration and a refusal stay on the cell", async () => {
    const sent = serve(week, (call) =>
      call.url.endsWith("/time-entries/cell") && call.body?.minutes === 1500
        ? {
            status: 400,
            body: { minutes: ["Monday, Nov 23 would reach 25:00 — a day has 24 hours."] },
          }
        : null,
    );
    renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    const mon = await screen.findByRole("textbox", {
      name: /RENO-24 · Demolition, Monday, Nov 23/,
    });
    await userEvent.clear(mon);
    await userEvent.type(mon, "9{Escape}");
    expect(mon).toHaveValue("7:30");
    await userEvent.clear(mon);
    await userEvent.type(mon, "soon{Enter}");
    expect(cell(/FIT-07 · Site visit \(No\), Monday, Nov 23/)).toHaveFocus();
    expect(
      await screen.findByText("Enter a time like 1:30 or 1.5 (hours), or 90m."),
    ).toBeInTheDocument();
    await userEvent.clear(mon);
    await userEvent.type(mon, "25{Enter}");
    expect(
      await screen.findByText("Monday, Nov 23 would reach 25:00 — a day has 24 hours."),
    ).toBeInTheDocument();
    expect(mon).toHaveAttribute("aria-invalid", "true");
    expect(sent.filter((s) => s.url.endsWith("/time-entries/cell"))).toHaveLength(1);
  });

  it("submits the week and adds a row", async () => {
    const sent = serve(week);
    renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    await userEvent.click(await screen.findByRole("button", { name: "Submit week (14:00 h)" }));
    expect(await screen.findByText("9:30 h sent for approval.")).toBeInTheDocument();
    const submit = sent.find((s) => s.url.endsWith("/time-entries/submit"))!;
    expect(submit.body).toEqual({ date_from: MONDAY, date_to: "2026-11-29" });
    await userEvent.click(screen.getByRole("button", { name: "Add a row" }));
    await userEvent.selectOptions(screen.getByRole("combobox", { name: "Project" }), FIT.id);
    await userEvent.click(screen.getByRole("checkbox", { name: "Billable" }));
    await userEvent.click(screen.getByRole("button", { name: "Add" }));
    // FIT-07 · no task · not billable joins the grid.
    expect(
      screen.getByRole("textbox", { name: /FIT-07 · No task \(No\), Monday, Nov 23/ }),
    ).toHaveValue("");
  });

  it("links people who see everyone's time to the timesheet report of the week (T12)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) =>
          url.includes("/options")
            ? { body: options }
            : { body: entryPage(week, { can_view_all: true, can_approve: true }) },
        ),
      ),
    );
    renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    expect(await screen.findByRole("link", { name: "Time report" })).toHaveAttribute(
      "href",
      `/o/${ORG}/reports/timesheet?date_from=${MONDAY}&date_to=2026-11-29`,
    );
    expect(screen.getByRole("link", { name: "Time approvals" })).toHaveAttribute(
      "href",
      `/o/${ORG}/projects/time-approvals`,
    );
  });

  it("explains an empty week", async () => {
    serve([]);
    renderWithIntl(<WeekGrid org={ORG} initialWeek={MONDAY} />);
    expect(await screen.findByText("No time this week")).toBeInTheDocument();
  });
});
