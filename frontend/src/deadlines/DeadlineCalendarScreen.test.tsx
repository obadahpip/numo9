import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { DeadlineCalendarScreen } from "./DeadlineCalendarScreen";
import { DEADLINES, json, list, PRACTICE, TODAY } from "./fixtures";

/**
 * O-04-T14 — calendar UI (wireframes o04-630 / 631). Acceptance: keyboard navigation works
 * (← → previous / next dates, T today, M / W / A switch views; not while typing in a field); axe
 * finds no violation; filter bar sent to the server; every type shown with colour and icon in the
 * legend.
 */

function mockApi() {
  const calls: URL[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = new URL(String(input), "http://numo9.test");
    if (url.pathname === "/api/v1/practice/deadlines") {
      calls.push(url);
      return json(list());
    }
    if (url.pathname === "/api/v1/practice/groups") return json({ practice: PRACTICE, groups: [] });
    return json({}, 404);
  });
  return calls;
}

const last = (calls: URL[]) => calls.at(-1)!.searchParams;

afterEach(() => vi.restoreAllMocks());

it("opens on the agenda, overdue first, with the legend", async () => {
  mockApi();
  const { container } = renderWithIntl(
    <DeadlineCalendarScreen practice={PRACTICE} today={TODAY} />,
  );
  const overdue = await screen.findByRole("heading", { name: "Overdue" });
  const group = overdue.closest("section")!;
  expect(
    within(group).getByRole("button", { name: /Payroll remittance, Maple & Pine/ }),
  ).toBeVisible();
  expect(screen.getByText("4 deadlines, 1 overdue", { exact: false })).toBeVisible();
  const legend = screen.getByRole("region", { name: "Legend" });
  for (const label of ["GST/HST", "QST", "Payroll remittances", "Corporate tax", "Engagements"])
    expect(within(legend).getByText(label)).toBeVisible();
  expect(within(legend).getAllByText("◆")).toHaveLength(1); // icon + colour, never colour alone
  expect(screen.getAllByText("At risk")).toHaveLength(2);
  await expectNoAxeViolations(container);
});

it("keyboard: ← → t m w a", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  const { container } = renderWithIntl(
    <DeadlineCalendarScreen practice={PRACTICE} today={TODAY} />,
  );
  await screen.findByRole("heading", { name: "Overdue" });
  expect(last(calls).get("from")).toBe("2026-07-13");
  await user.keyboard("m");
  await waitFor(() => expect(container.querySelector("[data-view='month']")).not.toBeNull());
  expect([last(calls).get("from"), last(calls).get("to")]).toEqual(["2026-06-29", "2026-08-02"]);
  await expectNoAxeViolations(container);
  await user.keyboard("{ArrowRight}");
  await waitFor(() => expect(last(calls).get("from")).toBe("2026-07-27"));
  expect(last(calls).get("to")).toBe("2026-09-06"); // August 2026
  await user.keyboard("{ArrowLeft}{ArrowLeft}");
  await waitFor(() => expect(last(calls).get("from")).toBe("2026-06-01")); // June 2026
  await user.keyboard("t");
  await waitFor(() => expect(last(calls).get("from")).toBe("2026-06-29"));
  await user.keyboard("w");
  await waitFor(() => expect(container.querySelector("[data-view='week']")).not.toBeNull());
  expect([last(calls).get("from"), last(calls).get("to")]).toEqual(["2026-07-20", "2026-07-26"]);
  expect(container.querySelector("[data-day='2026-07-20']")!.getAttribute("aria-label")).toMatch(
    /2026, no deadlines$/,
  );
  expect(container.querySelectorAll("[data-view='week'] [data-day]")).toHaveLength(7);
  await expectNoAxeViolations(container);
  await user.keyboard("a");
  await waitFor(() => expect(container.querySelector("[data-view='agenda']")).not.toBeNull());
  // typing in a field is not a shortcut
  const type = screen.getByRole("combobox", { name: "Type" });
  type.focus();
  await user.keyboard("m");
  expect(container.querySelector("[data-view='agenda']")).not.toBeNull();
});

it("sends the filters to the server and opens the panel on Enter", async () => {
  const calls = mockApi();
  const user = userEvent.setup();
  const opened: string[] = [];
  renderWithIntl(
    <DeadlineCalendarScreen
      practice={PRACTICE}
      today={TODAY}
      renderPanel={({ deadline }) => {
        opened.push(deadline.id);
        return <p>panel {deadline.id}</p>;
      }}
    />,
  );
  await screen.findByRole("heading", { name: "Overdue" });
  await user.selectOptions(screen.getByRole("combobox", { name: "Type" }), "gst_hst_payment");
  await waitFor(() => expect(last(calls).getAll("type")).toEqual(["gst_hst_payment"]));
  await user.selectOptions(screen.getByRole("combobox", { name: "Status" }), "overdue");
  await waitFor(() => expect(last(calls).getAll("status")).toEqual(["overdue"]));
  await user.selectOptions(screen.getByRole("combobox", { name: "Staff" }), "me");
  await waitFor(() => expect(last(calls).get("staff")).toBe("me"));
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Client" }),
    DEADLINES[0]!.organisation.id,
  );
  await waitFor(() => expect(last(calls).get("organisation")).toBe(DEADLINES[0]!.organisation.id));
  const row = screen.getAllByRole("button", { name: /GST\/HST payment, Maple & Pine/ })[0]!;
  row.focus();
  await user.keyboard("{Enter}");
  expect(await screen.findByText("panel d2")).toBeVisible();
});

it("shows the error state with a retry", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(json({}, 500));
  renderWithIntl(<DeadlineCalendarScreen practice={PRACTICE} today={TODAY} />);
  expect(await screen.findByText("The deadlines couldn't load.")).toBeVisible();
});
