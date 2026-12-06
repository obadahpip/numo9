import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { schedule, UPCOMING } from "../schedules/fixtures";
import { draftRun, preflight, preflightClear, RUN_ID } from "./fixtures";
import { NewPayRunScreen } from "./NewPayRunScreen";
import { openingStep, PayRunWizardScreen } from "./PayRunWizardScreen";
import { runUrl } from "./runApi";

/**
 * N-02-T15 — wizard step 1: the period and pay date, the pre-flight checklist (fix / worth a look /
 * passed in words, fix links back to the run), Next disabled with the reason while a red item
 * remains; the new-run form with the next period pre-selected and the pay date explained.
 */
afterEach(() => vi.unstubAllGlobals());

interface Call {
  url: string;
  method: string;
  body: unknown;
}

function serve(handler: (url: string, method: string) => { status?: number; body: unknown }) {
  const calls: Call[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : undefined });
        return handler(url, method);
      }),
    ),
  );
  return calls;
}

const BASE = runUrl("org-1", RUN_ID);

it("a blocking check disables Next with the reason; fix links return to the run", async () => {
  let clear = false;
  serve((url) => {
    if (url === `${BASE}/preflight`) return { body: clear ? preflightClear() : preflight() };
    return { body: draftRun() };
  });
  const user = userEvent.setup();
  const { container } = renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} />);
  const checklist = await screen.findByRole("region", { name: "Pre-flight checks" });
  expect(await within(checklist).findByText("2 items to fix · 2 worth a look")).toBeInTheDocument();
  const items = within(checklist).getAllByRole("listitem");
  expect(items.map((li) => li.getAttribute("data-severity"))).toEqual([
    "fix",
    "fix",
    "check",
    "check",
    "passed",
    "passed",
  ]);
  expect(within(items[0]!).getByText("Fix before continuing")).toBeInTheDocument();
  expect(within(items[2]!).getByText("Worth a look")).toBeInTheDocument();
  expect(within(items[4]!).getByText("Passed")).toBeInTheDocument();
  const td1 = within(items[0]!).getByRole("link", { name: "Open Tax (TD1) tab: Ryan O'Connor" });
  expect(td1).toHaveAttribute(
    "href",
    `/o/org-1/people/employees/w-ryan?tab=tax&return=%2Fo%2Forg-1%2Fpayroll%2Fruns%2F${RUN_ID}`,
  );
  expect(within(items[1]!).getByRole("link", { name: /Open GL mapping/ })).toHaveAttribute(
    "href",
    expect.stringContaining("#gl-mapping"),
  );
  expect(within(items[4]!).queryByRole("link")).not.toBeInTheDocument();
  const next = screen.getByRole("button", { name: "Hours & earnings ›" });
  expect(next).toBeDisabled();
  expect(next).toHaveAccessibleDescription("Fix 2 items before continuing");
  expect(screen.getByRole("navigation", { name: "Pay run steps" })).toHaveTextContent(
    "Step 1 of 5: Period",
  );
  await expectNoAxeViolations(container);
  // Fixed elsewhere, then the checks run again: Next turns on (amber items don't block).
  clear = true;
  await user.click(within(checklist).getByRole("button", { name: "Run the checks again" }));
  await waitFor(() => expect(next).toBeEnabled());
  expect(next).not.toHaveAccessibleDescription();
  await user.click(next);
  expect(screen.getByRole("navigation", { name: "Pay run steps" })).toHaveTextContent(
    "Step 2 of 5: Hours & earnings",
  );
  expect(window.location.search).toContain("step=2");
});

it("shows the period's rank and flags the 27th pay date", async () => {
  serve((url) => {
    if (url === `${BASE}/preflight`) return { body: preflightClear() };
    return {
      body: draftRun({
        period: {
          number: 27,
          pay_dates_in_year: 27,
          periods_per_year: 26,
          extra: true,
          scheduled_pay_date: "2026-12-31",
        },
        pay_date: "2026-12-31",
      }),
    };
  });
  renderWithIntl(<PayRunWizardScreen org="org-1" id={RUN_ID} initialStep={1} />);
  expect(await screen.findByText("Period 27 of 27 in 2026")).toBeInTheDocument();
  expect(screen.getByRole("note")).toHaveTextContent(
    "This is pay date 27 of 27 in 2026: one more than usual. Income tax is still annualised over 26 pay periods (CRA T4127).",
  );
});

it("opens the asked step only when the status allows it", () => {
  expect(openingStep("draft", 2)).toBe(2);
  expect(openingStep("draft", 4)).toBe(1);
  expect(openingStep("calculated", 1)).toBe(1);
  expect(openingStep("submitted", 1)).toBe(4);
  expect(openingStep("posted")).toBe(5);
});

it("new run: the next period is pre-selected with its pay date explained, then created", async () => {
  const navigate = vi.fn();
  const calls = serve((url, method) => {
    if (url.includes("/periods?")) return { body: { results: UPCOMING } };
    if (url.endsWith("/payroll/schedules")) return { body: { results: [schedule()] } };
    if (method === "POST") return { status: 201, body: draftRun() };
    return { status: 404, body: {} };
  });
  const user = userEvent.setup();
  const { container } = renderWithIntl(
    <NewPayRunScreen org="org-1" today={new Date(2026, 11, 14)} navigate={navigate} />,
  );
  const period = await screen.findByLabelText("Pay period");
  // Dec 14: the Dec 11 pay date has passed → the next period (paid Thursday Dec 24).
  await waitFor(() => expect(period).toHaveValue("2026-12-06"));
  expect(screen.getByLabelText("Pay schedule")).toHaveDisplayValue("Bi-weekly staff (26 a year)");
  const info = container.querySelector("[data-pay-date-info]") as HTMLElement;
  expect(info).toHaveAttribute("data-pay-date-info", "2026-12-24");
  expect(info).toHaveTextContent("Pay date December 24, 2026");
  expect(info).toHaveTextContent(
    "Pay date = period end + 6 days. A pay date on a weekend or statutory holiday moves to the previous business day (schedule rule).",
  );
  expect(info).toHaveTextContent("Moved from December 25, 2026 (Christmas Day)");
  await expectNoAxeViolations(container);
  await user.click(screen.getByRole("button", { name: "Create draft run" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/o/org-1/payroll/runs/${RUN_ID}`));
  const created = calls.find((c) => c.method === "POST");
  expect(created?.body).toEqual({
    run_type: "regular",
    schedule: schedule().id,
    period_start: "2026-12-06",
  });
});

it("new run opened from the practice payroll page: the asked period is pre-selected (N-10-T06)", async () => {
  serve((url) => {
    if (url.includes("/periods?")) return { body: { results: UPCOMING } };
    if (url.endsWith("/payroll/schedules")) return { body: { results: [schedule()] } };
    return { status: 404, body: {} };
  });
  renderWithIntl(
    <NewPayRunScreen
      org="org-1"
      today={new Date(2026, 11, 14)}
      initialSchedule={schedule().id ?? ""}
      initialPeriodStart="2026-11-22"
    />,
  );
  const period = await screen.findByLabelText("Pay period");
  // Dec 14: the Nov 22 – Dec 5 period (paid Dec 11) is overdue — the practice asked for it.
  await waitFor(() => expect(period).toHaveValue("2026-11-22"));
});

it("new run: off-cycle asks for the pay date; a refusal is shown as worded", async () => {
  serve((url, method) => {
    if (url.includes("/periods?")) return { body: { results: UPCOMING } };
    if (url.endsWith("/payroll/schedules")) return { body: { results: [schedule()] } };
    if (method === "POST")
      return {
        status: 409,
        body: {
          code: "payroll.run.note_required",
          detail: "Say what the correction run corrects.",
        },
      };
    return { status: 404, body: {} };
  });
  const user = userEvent.setup();
  renderWithIntl(<NewPayRunScreen org="org-1" today={new Date(2026, 11, 1)} navigate={vi.fn()} />);
  await screen.findByLabelText("Pay period");
  await user.click(screen.getByRole("radio", { name: "Correction" }));
  expect(screen.queryByLabelText("Pay period")).not.toBeInTheDocument();
  await user.type(screen.getByLabelText("Pay date"), "2026-12-18");
  await user.type(screen.getByLabelText("What this run is for"), "Fix");
  await user.click(screen.getByRole("button", { name: "Create draft run" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "Say what the correction run corrects.",
  );
});
