import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { panel, row, RUN_ID } from "./fixtures";
import { StatHolidayPanel } from "./StatHolidayPanel";

/**
 * N-13-T11 — the run's "Statutory holidays in this period" panel: lists the eligible employees
 * (and the one not eligible with the reason, the salaried one "In salary"), the formula from the
 * rule data, totals, the amber Review note while the rule is unconfirmed; recording hours worked sends
 * the attendance and tells the wizard; nothing shown without a holiday; axe clean.
 */
afterEach(() => vi.unstubAllGlobals());

function serve(
  handler: (url: string, method: string, body: unknown) => { status?: number; body: unknown },
) {
  const calls: { url: string; method: string; body: unknown }[] = [];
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

test("lists eligible employees with the formula, reasons and totals; axe clean", async () => {
  serve(() => ({ body: panel() }));
  const { container } = renderWithIntl(<StatHolidayPanel org="org-1" runId={RUN_ID} />);
  const section = await screen.findByRole("region", { name: "Statutory holidays in this period" });
  expect(section).toHaveTextContent("1 holiday · 2 eligible");
  expect(section).toHaveTextContent("⚖ Labour Day · September 7, 2026 · ON");
  const priya = screen.getByRole("row", { name: /Priya Nair/ });
  expect(priya).toHaveTextContent("✓ Eligible");
  expect(priya).toHaveTextContent("3,600.00 ÷ 20 = 180.00");
  expect(priya).toHaveTextContent("$180.00");
  const arjun = screen.getByRole("row", { name: /Arjun Mehta/ });
  expect(arjun).toHaveTextContent("✕ Not eligible");
  expect(arjun).toHaveTextContent("Absent without reason on 2026-09-04");
  expect(screen.getByRole("row", { name: /Omar Haddad/ })).toHaveTextContent("In salary ($355.77)");
  expect(screen.getByText(/Review: the stat-pay rule of ON/)).toBeInTheDocument();
  expect(section.querySelector("[data-total-holiday-pay]")).toHaveTextContent("$180.00");
  expect(screen.getByRole("link", { name: "Open holiday calendar" })).toHaveAttribute(
    "href",
    "/o/org-1/payroll/settings/holidays",
  );
  await expectNoAxeViolations(container);
});

test("recording hours worked sends the attendance and refreshes the run", async () => {
  const user = userEvent.setup();
  const after = panel({
    stale: true,
    rows: [
      row({
        hours_worked: "6.00",
        premium: "216.00",
        premium_formula: "6 h × 24.00 × 1.5 = 216.00",
      }),
    ],
  });
  const calls = serve((url, method) => (method === "PUT" ? { body: after } : { body: panel() }));
  const onChanged = vi.fn();
  renderWithIntl(<StatHolidayPanel org="org-1" runId={RUN_ID} onChanged={onChanged} />);
  const hours = await screen.findByRole("spinbutton", {
    name: "Hours Priya Nair worked on Labour Day",
  });
  await user.clear(hours);
  await user.type(hours, "6");
  await user.click(screen.getByRole("button", { name: "Save for Priya Nair" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
  const put = calls.find((c) => c.method === "PUT");
  expect(put?.url).toContain(`/runs/${RUN_ID}/stat-holidays/attendance`);
  expect(put?.body).toEqual({
    worker: "w-priya",
    holiday: "2026-09-07",
    hours_worked: "6",
    substitute_day: false,
    absent_days: [],
  });
  const priya = screen.getByRole("row", { name: /Priya Nair/ });
  expect(within(priya).getByText("$216.00")).toBeInTheDocument();
  expect(screen.getByText(/recalculate \(Ctrl\+Enter\)/)).toBeInTheDocument();
});

test("a refusal is shown on the row; read-only once submitted; nothing without a holiday", async () => {
  const user = userEvent.setup();
  serve((url, method) =>
    method === "PUT"
      ? { status: 400, body: { holiday: ["2026-09-08 isn't a statutory holiday day off."] } }
      : { body: panel() },
  );
  const view = renderWithIntl(<StatHolidayPanel org="org-1" runId={RUN_ID} />);
  await user.click(await screen.findByRole("button", { name: "Save for Priya Nair" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("isn't a statutory holiday day off");
  view.unmount();

  serve(() => ({ body: panel({ editable: false }) }));
  const readOnly = renderWithIntl(<StatHolidayPanel org="org-1" runId={RUN_ID} />);
  await screen.findByRole("row", { name: /Priya Nair/ });
  expect(screen.queryByRole("button", { name: "Save for Priya Nair" })).toBeNull();
  readOnly.unmount();

  serve(() => ({ body: panel({ holidays: [], rows: [] }) }));
  const { container } = renderWithIntl(<StatHolidayPanel org="org-1" runId={RUN_ID} />);
  await waitFor(() => expect(container).toBeEmptyDOMElement());
});
