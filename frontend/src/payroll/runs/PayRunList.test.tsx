import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { schedule } from "../schedules/fixtures";
import { runPage, runRow } from "./fixtures";
import { filtersOf, listQuery, viewFields } from "./listApi";
import { PayRunList } from "./PayRunList";

/**
 * N-02-T19 — the pay-runs list: status chips with counts and words, filters (status, type,
 * schedule, number), saved views, New pay run with Alt+P, empty / error / 402 states.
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

function routes(url: string, method: string): { status?: number; body: unknown } {
  if (url.includes("/views")) {
    if (method === "POST")
      return {
        status: 201,
        body: {
          id: "v-1",
          list: "payroll.runs",
          name: "Waiting for approval",
          filters: { status: "submitted" },
          columns: [],
          sort: ["-pay_date"],
          density: "comfortable",
          is_default: false,
        },
      };
    return { body: [] };
  }
  if (url.endsWith("/payroll/schedules")) return { body: { results: [schedule()] } };
  if (url.includes("/payroll/runs?")) {
    const submitted = url.includes("status=submitted");
    return { body: runPage(submitted ? [runRow({ status: "submitted" })] : undefined) };
  }
  return { status: 404, body: {} };
}

it("lists the runs with status chips, counts and the New pay run link (Alt+P)", async () => {
  serve(routes);
  const { container } = renderWithIntl(<PayRunList org="org-1" />);
  const table = await screen.findByRole("table", { name: "Pay runs, newest pay date first" });
  const row = within(table).getByRole("row", { name: /2026-25/ });
  expect(within(row).getByRole("link", { name: "Pay run 2026-25" })).toHaveAttribute(
    "href",
    `/o/org-1/payroll/runs/${runRow().id}`,
  );
  expect(within(row).getByText("Bi-weekly staff")).toBeInTheDocument();
  expect(within(row).getByText("December 11, 2026")).toBeInTheDocument();
  expect(within(row).getByText("$22,940.00")).toBeInTheDocument();
  expect(row.querySelector('[data-status="calculated"]')).toHaveTextContent("Calculated");
  expect(within(row).getByText("Needs recalculation")).toBeInTheDocument();
  const chips = screen.getByRole("group", { name: "Status" });
  expect(within(chips).getByRole("button", { name: "Posted (10)" })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
  const create = screen.getByRole("link", { name: /New pay run/ });
  expect(create).toHaveAttribute("href", "/o/org-1/payroll/runs/new");
  expect(create).toHaveAttribute("aria-keyshortcuts", "Alt+P");
  expect(screen.getByText("3 of 3 pay runs")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("filters by status, type, schedule and number, and saves the view", async () => {
  const calls = serve(routes);
  const user = userEvent.setup();
  renderWithIntl(<PayRunList org="org-1" />);
  await screen.findByRole("table");
  await user.click(screen.getByRole("button", { name: "Submitted (1)" }));
  await waitFor(() =>
    expect(calls.some((c) => c.url.includes("payroll/runs?status=submitted"))).toBe(true),
  );
  expect(screen.getByRole("button", { name: /Submitted/ })).toHaveAttribute("aria-pressed", "true");
  await user.selectOptions(screen.getByLabelText("Run type"), "regular");
  await user.selectOptions(screen.getByLabelText("Pay schedule"), schedule().id ?? "");
  await waitFor(() => {
    const last = calls.filter((c) => c.url.includes("/payroll/runs?")).at(-1)?.url ?? "";
    expect(last).toContain("run_type=regular");
    expect(last).toContain(`schedule=${schedule().id}`);
  });
  await user.click(screen.getByRole("button", { name: "Save view" }));
  await user.type(screen.getByRole("textbox", { name: /name/i }), "Waiting for approval{Enter}");
  await waitFor(() => expect(calls.some((c) => c.method === "POST")).toBe(true));
  expect(calls.find((c) => c.method === "POST")?.body).toMatchObject({
    list: "payroll.runs",
    name: "Waiting for approval",
    filters: { status: "submitted", run_type: "regular", schedule: schedule().id },
  });
  await user.click(screen.getByRole("button", { name: "Clear filters" }));
  expect(screen.getByRole("button", { name: /Submitted/ })).toHaveAttribute(
    "aria-pressed",
    "false",
  );
});

it("empty, error with retry and the locked panel without Payroll", async () => {
  let mode: "empty" | "error" | "locked" = "empty";
  serve((url, method) => {
    if (url.includes("/payroll/runs?")) {
      if (mode === "empty")
        return { body: { count: 0, status_counts: runPage().status_counts, results: [] } };
      if (mode === "error") return { status: 500, body: {} };
      return {
        status: 402,
        body: {
          code: "entitlement.feature_not_in_package",
          detail: "Pay runs are part of Payroll, which isn't in this organisation's package.",
          feature: "payroll.core.read",
          product: "payroll",
          product_name: "Payroll",
          packages: [{ code: "complete", name: "Complete" }],
        },
      };
    }
    return routes(url, method);
  });
  const user = userEvent.setup();
  const first = renderWithIntl(<PayRunList org="org-1" />);
  expect(await screen.findByText(/No pay run yet/)).toBeInTheDocument();
  first.unmount();
  mode = "error";
  const second = renderWithIntl(<PayRunList org="org-1" />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Pay runs can't be shown right now.");
  mode = "empty";
  await user.click(screen.getByRole("button", { name: "Try again" }));
  expect(await screen.findByText(/No pay run yet/)).toBeInTheDocument();
  second.unmount();
  mode = "locked";
  renderWithIntl(<PayRunList org="org-1" />);
  await waitFor(() => expect(screen.getAllByText(/Payroll/).length).toBeGreaterThan(1));
  expect(screen.queryByRole("table")).not.toBeInTheDocument();
  expect(screen.queryByRole("group", { name: "Status" })).not.toBeInTheDocument();
});

it("saved-view fields round-trip and the query string", () => {
  const filters = {
    statuses: ["draft", "calculated"] as ("draft" | "calculated")[],
    runType: "bonus" as const,
    schedule: "s-1",
    q: "2026-2",
  };
  const fields = viewFields(filters);
  expect(fields.filters).toEqual({
    status: "draft,calculated",
    run_type: "bonus",
    schedule: "s-1",
    q: "2026-2",
  });
  expect(
    filtersOf({
      id: "v",
      list: "payroll.runs",
      name: "x",
      filters: { ...fields.filters, status: "draft,nonsense" },
      columns: [],
      sort: [],
      density: "comfortable",
      is_default: false,
    }),
  ).toEqual({ ...filters, statuses: ["draft"] });
  expect(listQuery(filters)).toBe(
    "status=draft%2Ccalculated&run_type=bonus&schedule=s-1&q=2026-2&limit=100&offset=0",
  );
});
