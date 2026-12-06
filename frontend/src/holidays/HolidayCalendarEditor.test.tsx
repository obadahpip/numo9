import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { calendar } from "./fixtures";
import { HolidayCalendarEditor } from "./HolidayCalendarEditor";

/**
 * N-13-T11 — holiday calendar editor: the holidays with their day off (Boxing Day moved to Mon
 * Dec 28) and origin in words, the confirmation chip; add an organisation holiday (reason sent),
 * hide a platform holiday for us, edit / remove an organisation holiday; a year without a
 * calendar is named; read-only without the permission; axe clean.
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

test("lists the holidays with the observed day off and origin; axe clean", async () => {
  serve(() => ({ body: calendar() }));
  const { container } = renderWithIntl(<HolidayCalendarEditor org="org-1" initialYear={2026} />);
  const boxing = await screen.findByRole("row", { name: /Boxing Day/ });
  expect(boxing).toHaveTextContent("December 28, 2026");
  expect(boxing).toHaveTextContent("Falls on a weekend → next working day");
  expect(screen.getByRole("row", { name: /Civic Holiday/ })).toHaveTextContent("★ Organisation");
  expect(screen.getByRole("row", { name: /Labour Day/ })).toHaveTextContent("⚖ Statutory");
  expect(screen.getByText(/client to confirm/)).toBeInTheDocument();
  expect(screen.getByText("2 statutory holidays + 1 organisation holiday")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

test("adds an organisation holiday with its reason and hides a platform day", async () => {
  const user = userEvent.setup();
  const calls = serve((url, method) =>
    method === "POST" ? { status: 201, body: { id: "c-2" } } : { body: calendar() },
  );
  renderWithIntl(<HolidayCalendarEditor org="org-1" initialYear={2026} />);
  await user.click(await screen.findByRole("button", { name: "Add organisation holiday" }));
  const form = screen.getByRole("form", { name: "Add organisation holiday" });
  await user.type(within(form).getByLabelText("Name"), "Founders' Day");
  await user.type(within(form).getByLabelText("Date"), "2026-06-12");
  await user.type(within(form).getByLabelText("Reason (required, audited)"), "Company anniversary");
  await user.click(within(form).getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({
      name: "Founders' Day",
      date: "2026-06-12",
      observed_on: null,
      reason: "Company anniversary",
      jurisdiction: "ON",
      action: "add",
    }),
  );
  expect(await screen.findByText(/Saved. Leave and pay runs/)).toBeInTheDocument();

  await user.click(screen.getByRole("button", { name: "Hide Labour Day for this organisation" }));
  const hide = screen.getByRole("form", { name: "Hide Labour Day for this organisation" });
  await user.type(within(hide).getByLabelText("Reason (required, audited)"), "Shop open");
  await user.click(within(hide).getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(calls.filter((c) => c.method === "POST")[1]?.body).toEqual({
      jurisdiction: "ON",
      action: "hide",
      date: "2026-09-07",
      reason: "Shop open",
    }),
  );
});

test("a refused change shows the field's cause; edit and remove an organisation holiday", async () => {
  const user = userEvent.setup();
  const calls = serve((url, method) => {
    if (method === "PATCH") return { status: 400, body: { reason: ["Say why."] } };
    if (method === "DELETE") return { status: 204, body: null };
    return { body: calendar() };
  });
  renderWithIntl(<HolidayCalendarEditor org="org-1" initialYear={2026} />);
  await user.click(await screen.findByRole("button", { name: "Edit Civic Holiday" }));
  const form = screen.getByRole("form", { name: "Edit Civic Holiday" });
  await user.clear(within(form).getByLabelText("Reason (required, audited)"));
  await user.type(within(form).getByLabelText("Reason (required, audited)"), "x");
  await user.click(within(form).getByRole("button", { name: "Save" }));
  expect(await within(form).findByText("Say why.")).toBeInTheDocument();
  expect(calls.find((c) => c.method === "PATCH")?.url).toContain("/holidays/changes/c-1");
  await user.click(screen.getByRole("button", { name: "Remove Civic Holiday" }));
  await waitFor(() => expect(calls.some((c) => c.method === "DELETE")).toBe(true));
});

test("a missing year is named and the page is read-only without the permission", async () => {
  serve(() => ({
    body: calendar({
      year: 2028,
      calendar: null,
      holidays: [],
      missing: { code: "x", detail: "x" },
    }),
  }));
  renderWithIntl(<HolidayCalendarEditor org="org-1" initialYear={2028} canManage={false} />);
  expect(await screen.findByText(/No 2028 calendar yet/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Add organisation holiday" })).toBeNull();
  expect(screen.getByText(/someone who manages payroll settings/)).toBeInTheDocument();
});
