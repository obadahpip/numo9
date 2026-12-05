import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { IntlWrapper, renderWithIntl } from "@/test/intl";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";

import frCA from "../../messages/fr-CA.json";
import { calendar, ORG, SALES } from "./fixtures";
import { LeaveCalendar } from "./LeaveCalendar";
import { addMonths, monthGrid, ranges } from "./dates";

/**
 * M-03-T11 — the leave calendar: month grid with leave bars (icon + name, pending dashed + the
 * word), statutory holidays shaded and named (Boxing Day on its observed Monday), legend with
 * icons, overlap warning; **keyboard navigable**: one tab stop, arrows / Home / End / Page Up /
 * Page Down move the focused day (month changes load the new range), Enter opens the day's
 * panel; `T` switches to the team view, whose grid is navigable too; filters go to the server;
 * axe clean; French.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(answer = calendar()) {
  const urls: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        urls.push(url);
        if (url.includes("/people/departments"))
          return {
            body: {
              results: [
                {
                  ...SALES,
                  parent: null,
                  tracking_option: "",
                  archived: false,
                  people: 4,
                  positions: 1,
                },
              ],
            },
          };
        return { body: answer };
      }),
    ),
  );
  return urls;
}

const cell = (date: string) => document.querySelector<HTMLElement>(`[data-day="${date}"]`)!;

it("draws the month with leave bars, holidays, legend and overlaps", async () => {
  const urls = serve();
  renderWithIntl(<LeaveCalendar org={ORG} initialDate="2026-12-21" />);
  const grid = await screen.findByRole("grid", { name: "Leave in December 2026" });
  expect(urls.some((u) => u.includes("/leave/calendar?from=2026-11-30&to=2027-01-03"))).toBe(true);
  // a pending request: dashed border and the word "pending"
  const monday = cell("2026-12-21");
  const maya = within(monday).getByText("Maya Chen · Vacation — pending");
  expect(maya.closest("[data-entry]")).toHaveClass("border-dashed");
  expect(
    within(monday).getByText("Omar Haddad · Vacation").closest("[data-entry]"),
  ).not.toHaveClass("border-dashed");
  expect(monday).toHaveAccessibleName("Monday, December 21, 2026, 3 people away");
  // Christmas Day and Boxing Day observed on Monday Dec 28 are shaded and named
  expect(within(cell("2026-12-25")).getByText("Christmas Day")).toBeInTheDocument();
  expect(cell("2026-12-28")).toHaveAttribute("data-off");
  expect(within(cell("2026-12-28")).getByText("Boxing Day")).toBeInTheDocument();
  expect(cell("2026-12-28")).toHaveAccessibleName(
    "Monday, December 28, 2026, statutory holiday: Boxing Day, nobody away",
  );
  // weekends and holidays hold no bar of a multi-day request (they aren't counted in it)
  expect(within(cell("2026-12-27")).queryByText(/Maya Chen/)).toBeNull();
  expect(within(cell("2026-12-25")).queryByText(/Maya Chen/)).toBeNull();
  expect(within(cell("2026-12-29")).getByText(/Maya Chen/)).toBeInTheDocument();
  // legend: icon + words for each type, pending, days off
  const legend = screen.getByRole("region", { name: "Legend" });
  for (const name of [
    "Vacation",
    "Sick leave",
    "Personal leave",
    "Bereavement leave",
    "Family responsibility leave",
    "Unpaid leave",
  ])
    expect(within(legend).getByText(name)).toBeInTheDocument();
  expect(within(legend).getByText(/dashed border \+ the word “pending”/)).toBeInTheDocument();
  // 3 of 4 in Sales away Dec 21–24: flagged, not blocked
  expect(screen.getByText(/3 of 4 in Sales are away Dec 21–Dec 24\./)).toBeInTheDocument();
  expect(grid).toBeInTheDocument();
  await expectNoAxeViolations();
});

it("is keyboard navigable: one tab stop, arrows, Home/End, Page Up/Down, Enter", async () => {
  const urls = serve();
  renderWithIntl(<LeaveCalendar org={ORG} initialDate="2026-12-21" />);
  await screen.findByRole("grid");
  const user = userEvent.setup();
  // exactly one cell is in the tab order
  expect(document.querySelectorAll('[role="gridcell"][tabindex="0"]')).toHaveLength(1);
  await user.tab(); // the Month / Team toggle and the other controls come first
  cell("2026-12-21").focus();
  await user.keyboard("{ArrowRight}");
  expect(cell("2026-12-22")).toHaveFocus();
  await user.keyboard("{ArrowDown}");
  expect(cell("2026-12-29")).toHaveFocus();
  await user.keyboard("{ArrowLeft}{ArrowUp}");
  expect(cell("2026-12-21")).toHaveFocus();
  await user.keyboard("{End}");
  expect(cell("2026-12-27")).toHaveFocus();
  await user.keyboard("{Home}");
  expect(cell("2026-12-21")).toHaveFocus();
  expect(cell("2026-12-21")).toHaveAttribute("tabindex", "0");
  expect(cell("2026-12-22")).toHaveAttribute("tabindex", "-1");
  // Enter: who is away that day
  await user.keyboard("{Enter}");
  const panel = document.querySelector("[data-day-details]")!;
  expect(panel).toHaveAttribute("data-day-details", "2026-12-21");
  expect(
    within(panel as HTMLElement).getByText(
      /Maya Chen — Vacation, Dec 21 to Jan 1 \(7 days\), pending approval/,
    ),
  ).toBeInTheDocument();
  expect(cell("2026-12-21")).toHaveAttribute("aria-selected", "true");
  // Page Down: next month, focus follows and the new range is loaded
  await user.keyboard("{PageDown}");
  await screen.findByRole("grid", { name: "Leave in January 2027" });
  await waitFor(() => expect(cell("2027-01-21")).toHaveFocus());
  expect(urls.some((u) => u.includes("from=2026-12-28&to=2027-01-31"))).toBe(true);
  await user.keyboard("{PageUp}");
  await screen.findByRole("grid", { name: "Leave in December 2026" });
  await waitFor(() => expect(cell("2026-12-21")).toHaveFocus());
  // an arrow past the month's end moves to the next month
  cell("2026-12-31").focus();
  await user.keyboard("{ArrowDown}");
  await waitFor(() => expect(cell("2027-01-07")).toHaveFocus());
});

it("switches to the team view with T and navigates people and days", async () => {
  const urls = serve();
  renderWithIntl(<LeaveCalendar org={ORG} initialDate="2026-12-21" />);
  await screen.findByRole("grid");
  const user = userEvent.setup();
  cell("2026-12-21").focus();
  await user.keyboard("t");
  const team = await screen.findByRole("grid", { name: "Team leave, week of Dec 21" });
  expect(screen.getByRole("button", { name: "Team" })).toHaveAttribute("aria-pressed", "true");
  expect(urls.some((u) => u.includes("from=2026-12-21&to=2026-12-27"))).toBe(true);
  const first = within(team).getByRole("gridcell", {
    name: "Maya Chen, Monday, December 21, 2026: Maya Chen · Vacation — pending",
  });
  expect(first).toHaveAttribute("tabindex", "0");
  first.focus();
  await user.keyboard("{ArrowDown}");
  expect(
    within(team).getByRole("gridcell", {
      name: /^Omar Haddad, Monday, December 21, 2026: Omar Haddad · Vacation$/,
    }),
  ).toHaveFocus();
  await user.keyboard("{ArrowRight}{ArrowRight}{ArrowRight}{ArrowRight}");
  expect(
    within(team).getByRole("gridcell", {
      name: "Omar Haddad, Friday, December 25, 2026: no leave",
    }),
  ).toHaveFocus();
  expect(within(team).getAllByRole("columnheader")[5]).toHaveTextContent("Christmas Day");
  await user.keyboard("{PageDown}");
  await screen.findByRole("grid", { name: "Team leave, week of Dec 28" });
  // ? lists the shortcuts; T again: back to the month
  await user.keyboard("?");
  expect(screen.getByRole("region", { name: "Keyboard shortcuts" })).toBeInTheDocument();
  await user.keyboard("t");
  await screen.findByRole("grid", { name: /Leave in/ });
});

it("sends the department filter and picks the province calendar", async () => {
  const urls = serve(
    calendar({
      holidays: [
        ...calendar().holidays,
        {
          jurisdiction: "FED",
          code: "christmas_day",
          name: "Christmas Day",
          name_fr: "Noël",
          date: "2026-12-25",
          observed_on: "2026-12-25",
        },
      ],
    }),
  );
  renderWithIntl(<LeaveCalendar org={ORG} initialDate="2026-12-21" />);
  await screen.findByRole("grid");
  const province = screen.getByLabelText("Province calendar");
  expect(province).toHaveValue("ON");
  expect(
    within(province)
      .getAllByRole("option")
      .map((o) => o.textContent),
  ).toEqual(["Ontario", "Federal (Canada Labour Code)"]);
  fireEvent.change(province, { target: { value: "FED" } });
  expect(cell("2026-12-28")).not.toHaveAttribute("data-off");
  await screen.findByRole("option", { name: "Sales" });
  fireEvent.change(screen.getByLabelText("Department"), { target: { value: SALES.id } });
  await waitFor(() => expect(urls.some((u) => u.includes(`department=${SALES.id}`))).toBe(true));
});

it("shows the error, empty and missing-calendar states", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ status: 500, body: {} }))));
  renderWithIntl(<LeaveCalendar org={ORG} initialDate="2026-12-21" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("couldn't be loaded");
  vi.unstubAllGlobals();
  serve(calendar({ workers: [], entries: [], missing_calendars: ["ON 2028"] }));
  await userEvent.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText(/No employees to show/)).toBeInTheDocument();
  expect(screen.getByText(/No statutory holiday calendar for ON 2028/)).toBeInTheDocument();
});

it("renders in Canadian French", async () => {
  serve();
  render(
    <IntlWrapper locale="fr-CA" messages={frCA}>
      <LeaveCalendar org={ORG} initialDate="2026-12-21" />
    </IntlWrapper>,
  );
  expect(await screen.findByRole("heading", { name: "Congés", level: 1 })).toBeInTheDocument();
  expect(
    within(cell("2026-12-21")).getByText("Maya Chen · Vacances — en attente"),
  ).toBeInTheDocument();
  expect(within(cell("2026-12-25")).getByText("Noël")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Équipe" })).toBeInTheDocument();
});

it("date helpers: Monday-first month grid, month arithmetic, ranges", () => {
  const dec = monthGrid("2026-12-21");
  expect(dec[0]![0]).toBe("2026-11-30");
  expect(dec[dec.length - 1]![6]).toBe("2027-01-03");
  expect(addMonths("2027-01-31", 1)).toBe("2027-02-28");
  expect(ranges(["2026-12-22", "2026-12-21", "2026-12-24"])).toEqual([
    ["2026-12-21", "2026-12-22"],
    ["2026-12-24", "2026-12-24"],
  ]);
});
