import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { resetCsrfToken } from "@/auth/client";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { leadQuery, type LeadPage, type LeadRow } from "./api";
import { LeadsScreen } from "./LeadsScreen";

/**
 * Q-02-T08 — Console → Leads: list, filters, status / assignee, CSV export of the same filters.
 * (Export equals list is tested against the API: backend/tests/test_leads_console.py.)
 */
const row = (id: string, overrides: Partial<LeadRow> = {}): LeadRow => ({
  id,
  type: "demo",
  status: "new",
  name: "Sam Roy",
  email: "sam@birchlane.ca",
  phone: "",
  company: "Birch Lane Bakery",
  province: "QC",
  message: "Interested in payroll.",
  client_count: "",
  preferred_time: "afternoon",
  preferred_date: null,
  locale: "en-ca",
  source: "google / cpc",
  landing_path: "/en/pricing",
  consent_marketing: false,
  consent_newsletter: false,
  assigned_to: null,
  anonymised: false,
  created_at: "2026-12-07T15:42:00Z",
  ...overrides,
});

const page = (results: LeadRow[]): LeadPage => ({
  count: results.length,
  page: 1,
  page_size: 50,
  pages: 1,
  results,
});

const calls: { url: string; method: string; body: unknown }[] = [];
let patchStatus = 200;

function serve(data: LeadPage) {
  calls.length = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, method, body });
      const json = (payload: unknown, status = 200) =>
        new Response(JSON.stringify(payload), {
          status,
          headers: { "Content-Type": "application/json" },
        });
      if (url.includes("auth/csrf")) return json({ csrfToken: "t" });
      if (url.endsWith("/assignees"))
        return json([{ id: "u-1", name: "Lee Morgan", email: "lee@numo9.ca" }]);
      if (method === "PATCH") {
        if (patchStatus !== 200) return json({ detail: "no" }, patchStatus);
        const current = data.results[0]!;
        return json({
          ...current,
          ...(body.status ? { status: body.status } : {}),
          ...("assigned_to" in body
            ? {
                assigned_to: body.assigned_to
                  ? { id: "u-1", name: "Lee Morgan", email: "lee@numo9.ca" }
                  : null,
              }
            : {}),
        });
      }
      return json(data);
    }),
  );
}

beforeEach(() => {
  resetCsrfToken();
  patchStatus = 200;
});

it("lists leads with type, person, company, source and highlights the linked one", async () => {
  serve(page([row("a"), row("b", { type: "newsletter", name: "", email: "", anonymised: true })]));
  const { container } = renderWithIntl(<LeadsScreen highlight="a" />);
  const table = await screen.findByRole("table", { name: "Website leads, newest first" });
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows).toHaveLength(2);
  expect(rows[0]).toHaveAttribute("aria-current", "true");
  expect(within(rows[0]!).getByText("Guided demo")).toBeVisible();
  expect(within(rows[0]!).getByText("sam@birchlane.ca")).toBeVisible();
  expect(within(rows[0]!).getByText("google / cpc")).toBeVisible();
  expect(within(rows[1]!).getAllByText("Personal data removed")[0]).toBeVisible();
  expect(screen.getByTestId("leads-count")).toHaveTextContent("2 leads · page 1 of 1");
  await expectNoAxeViolations(container);
});

it("filters go to the list and to the export link alike", async () => {
  serve(page([row("a")]));
  const user = userEvent.setup();
  renderWithIntl(<LeadsScreen />);
  await screen.findByRole("table");
  await user.selectOptions(screen.getByLabelText("Type"), "demo");
  await user.selectOptions(screen.getByLabelText("Province"), "QC");
  await user.type(screen.getByLabelText("Name, email or company"), "birch");
  await user.click(screen.getByRole("button", { name: "Apply" }));
  await waitFor(() =>
    expect(
      calls.some((c) => c.url === "/api/v1/platform/leads?type=demo&province=QC&q=birch"),
    ).toBe(true),
  );
  expect(screen.getByTestId("leads-export")).toHaveAttribute(
    "href",
    "/api/v1/platform/leads/export?type=demo&province=QC&q=birch",
  );
});

it("changes status and assignee and announces it", async () => {
  serve(page([row("a")]));
  const user = userEvent.setup();
  renderWithIntl(<LeadsScreen />);
  await screen.findByRole("table");
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Status of the lead from Sam Roy" }),
    "contacted",
  );
  await waitFor(() =>
    expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({ status: "contacted" }),
  );
  expect(await screen.findByText("Lead from Sam Roy updated.")).toBeInTheDocument();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Assignee of the lead from Sam Roy" }),
    "u-1",
  );
  await waitFor(() =>
    expect(calls.filter((c) => c.method === "PATCH").at(-1)?.body).toEqual({ assigned_to: "u-1" }),
  );
  expect(screen.getByRole("combobox", { name: "Assignee of the lead from Sam Roy" })).toHaveValue(
    "u-1",
  );
  patchStatus = 403;
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Status of the lead from Sam Roy" }),
    "won",
  );
  expect(
    await screen.findByText("We couldn't update the lead from Sam Roy. Try again."),
  ).toBeInTheDocument();
});

it("empty list and query helper", async () => {
  serve(page([]));
  renderWithIntl(<LeadsScreen />);
  expect(await screen.findByText("No leads")).toBeVisible();
  expect(leadQuery({ type: "", status: "won", province: "", q: " a " }, 2)).toBe(
    "?status=won&q=a&page=2",
  );
});
