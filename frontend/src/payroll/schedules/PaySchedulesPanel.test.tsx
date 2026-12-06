import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { period, schedule, SCHEDULE_ID, UPCOMING } from "./fixtures";
import { PaySchedulesPanel } from "./PaySchedulesPanel";

/**
 * N-02-T14 — pay schedules settings: the list (frequency, next pay date, employees), the inline
 * form with the live preview of the next 6 pay dates (moved holiday named, 27th pay date flagged),
 * save, frozen period fields once runs use the schedule, archive, read-only.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        return handler(url, method, body);
      }),
    ),
  );
  return calls;
}

const BASE = "/api/v1/o/org-1/payroll/schedules";

it("lists the schedules with frequency, next pay date and employees", async () => {
  serve(() => ({ body: { results: [schedule()] } }));
  const { container } = renderWithIntl(<PaySchedulesPanel org="org-1" />);
  const row = await screen.findByRole("row", { name: /Bi-weekly staff/ });
  expect(within(row).getByText("Bi-weekly (26 a year)")).toBeInTheDocument();
  expect(within(row).getByText("December 11, 2026")).toBeInTheDocument();
  expect(within(row).getByText("12")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("adding a schedule previews the next 6 pay dates, then saves", async () => {
  const extra = period({
    start: "2026-12-18",
    end: "2026-12-31",
    nominal_pay_date: "2026-12-31",
    pay_date: "2026-12-31",
    number: 27,
    pay_dates_in_year: 27,
    extra: true,
  });
  const calls = serve((url, method) => {
    if (url === `${BASE}/preview`) {
      return {
        body: schedule({
          id: null,
          upcoming: [...UPCOMING.slice(0, 5), extra],
          extra_period_years: [2026],
        }),
      };
    }
    if (method === "POST") return { status: 201, body: schedule({ name: "Thursday crew" }) };
    return { body: { results: [] } };
  });
  const user = userEvent.setup();
  const { container } = renderWithIntl(<PaySchedulesPanel org="org-1" />);
  await user.click(await screen.findByRole("button", { name: "Add pay schedule" }));
  const form = screen.getByRole("form", { name: "New pay schedule" });
  expect(within(form).getByText(/Fill in the frequency/)).toBeInTheDocument();
  await user.type(within(form).getByLabelText("Name"), "Thursday crew");
  await user.type(within(form).getByLabelText("First day of a pay period"), "2025-12-19");
  const list = await within(form).findByRole("list");
  expect(within(list).getAllByRole("listitem")).toHaveLength(6);
  expect(within(form).getByRole("heading", { name: "Next 6 pay dates" })).toBeInTheDocument();
  expect(
    within(list).getByText("Moved from December 25, 2026 (Christmas Day)"),
  ).toBeInTheDocument();
  expect(within(list).getByText("Extra pay date — the year has 27")).toBeInTheDocument();
  expect(within(form).getByRole("note")).toHaveTextContent(
    "2026 has one pay date more than usual (26 + 1). Income tax is still annualised over 26 pay periods (CRA T4127).",
  );
  const previewCall = calls.find((c) => c.url === `${BASE}/preview`);
  expect(previewCall?.body).toMatchObject({ frequency: "biweekly", anchor_date: "2025-12-19" });
  await expectNoAxeViolations(container);
  await user.click(within(form).getByRole("button", { name: "Save schedule" }));
  await waitFor(() => expect(screen.queryByRole("form")).not.toBeInTheDocument());
  const created = calls.find((c) => c.method === "POST" && c.url === BASE);
  expect(created?.body).toMatchObject({ name: "Thursday crew", holiday_rule: "previous" });
  expect(screen.getByRole("status", { hidden: true })).toBeTruthy();
});

it("shows field errors from the server", async () => {
  serve((url, method) => {
    if (url === `${BASE}/preview`) return { status: 400, body: {} };
    if (method === "POST")
      return {
        status: 400,
        body: { anchor_date: ["Semi-monthly periods run from the 1st to the 15th …"] },
      };
    return { body: { results: [] } };
  });
  const user = userEvent.setup();
  renderWithIntl(<PaySchedulesPanel org="org-1" />);
  await user.click(await screen.findByRole("button", { name: "Add pay schedule" }));
  const form = screen.getByRole("form", { name: "New pay schedule" });
  await user.type(within(form).getByLabelText("Name"), "Semi");
  await user.selectOptions(within(form).getByLabelText("Frequency"), "semi_monthly");
  await user.type(within(form).getByLabelText("First day of a pay period"), "2026-01-05");
  await user.click(within(form).getByRole("button", { name: "Save schedule" }));
  expect(await within(form).findByRole("alert")).toHaveTextContent("The schedule wasn't saved");
  expect(within(form).getByLabelText("First day of a pay period")).toHaveAccessibleDescription(
    /Semi-monthly periods run from the 1st/,
  );
});

it("editing a schedule with runs locks frequency and first day; archive asks first", async () => {
  const calls = serve((url, method) => {
    if (url === `${BASE}/preview`) return { body: schedule() };
    if (method === "PATCH") return { body: schedule({ pay_date_offset_days: 5 }) };
    if (method === "DELETE") return { status: 204, body: null };
    return { body: { results: [schedule()] } };
  });
  const user = userEvent.setup();
  renderWithIntl(<PaySchedulesPanel org="org-1" />);
  await user.click(await screen.findByRole("button", { name: "Edit Bi-weekly staff" }));
  const form = screen.getByRole("form", { name: "Edit Bi-weekly staff" });
  expect(within(form).getByLabelText("Frequency")).toBeDisabled();
  expect(within(form).getByLabelText("First day of a pay period")).toBeDisabled();
  expect(
    within(form).getByText(/its frequency and first period day can't change/),
  ).toBeInTheDocument();
  const offset = within(form).getByLabelText("Days from the end of the period to the pay date");
  await user.clear(offset);
  await user.type(offset, "5");
  await user.click(within(form).getByRole("button", { name: "Save schedule" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PATCH")).toBe(true));
  const patch = calls.find((c) => c.method === "PATCH");
  expect(patch?.url).toBe(`${BASE}/${SCHEDULE_ID}`);
  expect(patch?.body).not.toHaveProperty("frequency");
  expect(patch?.body).toMatchObject({ pay_date_offset_days: 5 });
  await user.click(await screen.findByRole("button", { name: "Edit Bi-weekly staff" }));
  await user.click(screen.getByRole("button", { name: "Archive schedule" }));
  expect(screen.getByText(/Archive Bi-weekly staff\?/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Archive schedule" }));
  await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
});

it("read-only without the manage permission", async () => {
  serve(() => ({ body: { results: [schedule()] } }));
  renderWithIntl(<PaySchedulesPanel org="org-1" canManage={false} />);
  await screen.findByRole("row", { name: /Bi-weekly staff/ });
  expect(screen.queryByRole("button", { name: "Add pay schedule" })).not.toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Edit/ })).not.toBeInTheDocument();
});
