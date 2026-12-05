import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { EoqGrid, EoqParamsRow } from "./eoqApi";
import { checkValue, EoqParametersGrid, rowsToSave } from "./EoqParametersGrid";

/**
 * H-11-T12 — EOQ parameters grid: rows per item (every location + location rows), the defaults
 * line, the supplier lead-time placeholder, the "Derived" badge; bulk edit with client validation
 * and the server's per-row refusals under the cell; "Derive from history" for selected items.
 */
afterEach(() => vi.unstubAllGlobals());

const chair = { id: "i1", code: "CH-100", name: "Oak chair", sku: null, base_unit: "ea" };
const lamp = { id: "i2", code: "LMP-30", name: "Brass lamp", sku: null, base_unit: "ea" };
const store = { id: "l2", code: "MTL", name: "Montréal Store" };
const row = (over: Partial<EoqParamsRow>): EoqParamsRow => ({
  id: "p1",
  item: chair,
  location: null,
  annual_demand: "1200",
  demand_source: "manual",
  demand_sigma: "3",
  ordering_cost: "50",
  holding_mode: "amount",
  holding_cost: "2",
  service_level: "95",
  safety_stock: null,
  lead_time_days: null,
  derived_at: null,
  derivation: {},
  supplier_lead_time: 9,
  ...over,
});
const GRID: EoqGrid = {
  count: 2,
  results: [
    row({}),
    row({ id: "p2", location: store, holding_mode: "percent", holding_cost: "30" }),
    row({
      id: null, item: lamp, annual_demand: null, demand_sigma: null, ordering_cost: null,
      holding_mode: "percent", holding_cost: null, service_level: null, supplier_lead_time: null,
    }),
  ],
  settings: {
    default_lead_time_days: 14, default_service_level: "95", default_ordering_cost: null,
    default_holding_pct: "25", derive_window: 365, auto_draft: false, digest_enabled: true,
  },
}; // prettier-ignore

function serve(saveStatus = 200) {
  const calls: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : undefined;
        calls.push({ url, method, body });
        if (url.endsWith("/eoq-parameters/derive"))
          return {
            body: {
              count: 1,
              results: [
                row({ id: "p3", item: lamp, annual_demand: "299.9935", demand_source: "derived" }),
              ],
            },
          };
        if (url.endsWith("/eoq-parameters") && method === "PUT")
          return saveStatus === 200
            ? { body: { results: [row({ annual_demand: "1500" })] } }
            : {
                status: 400,
                body: {
                  code: "inventory.eoq.service_level",
                  detail: "Enter a service level between 50 and 99.99 %.",
                  errors: [
                    {
                      row: 0,
                      field: "service_level",
                      code: "inventory.eoq.service_level",
                      detail: "Enter a service level between 50 and 99.99 %.",
                    },
                  ],
                },
              };
        if (url.includes("/eoq-parameters")) return { body: GRID };
        return { body: {} };
      }),
    ),
  );
  return calls;
}

test("rows, defaults, placeholders; edit with validation and save", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<EoqParametersGrid org="acme" />);
  expect(await screen.findByText(/Defaults: lead time 14 days/)).toHaveTextContent(
    "ordering cost not set",
  );
  const lead = screen.getByLabelText("Lead time (days) of CH-100 · Oak chair, All locations");
  expect(lead).toHaveAttribute("placeholder", "supplier: 9");
  expect(
    screen.getByLabelText("Lead time (days) of LMP-30 · Brass lamp, All locations"),
  ).toHaveAttribute("placeholder", "default: 14");
  const holding = screen.getByLabelText("Holding cost (H) of CH-100 · Oak chair, All locations");
  await user.clear(holding);
  await user.type(holding, "0");
  expect(
    screen.getByText("The holding cost must be above 0: the EOQ divides by it."),
  ).toBeVisible();
  expect(screen.getByRole("button", { name: "Save changes (1)" })).toBeDisabled();
  await user.clear(holding);
  await user.type(holding, "2");
  const demand = screen.getByLabelText("Annual demand (D) of CH-100 · Oak chair, All locations");
  await user.clear(demand);
  await user.type(demand, "1500");
  await user.click(screen.getByRole("button", { name: "Save changes (1)" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Saved 1 row.");
  const put = calls.find((c) => c.method === "PUT")!;
  expect(put.body).toEqual({
    rows: [{ item: "i1", location: null, holding_cost: "2", annual_demand: "1500" }],
  });
});

test("server refusals land under the cell; nothing saved", async () => {
  const user = userEvent.setup();
  serve(400);
  renderWithIntl(<EoqParametersGrid org="acme" />);
  const service = await screen.findByLabelText(
    "Service level % of CH-100 · Oak chair, Montréal Store",
  );
  await user.clear(service);
  await user.type(service, "99");
  await user.click(screen.getByRole("button", { name: "Save changes (1)" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Fix the highlighted cells");
  const storeRow = document.querySelector('[data-eoq-row="i1:l2"]') as HTMLElement;
  expect(within(storeRow).getByText("Enter a service level between 50 and 99.99 %.")).toBeVisible();
});

test("derive from history for the selected items", async () => {
  const user = userEvent.setup();
  const calls = serve();
  renderWithIntl(<EoqParametersGrid org="acme" />);
  await user.click(await screen.findByLabelText("Select LMP-30 · Brass lamp"));
  await user.click(screen.getByRole("button", { name: "Derive from history (1)" }));
  expect(await screen.findByRole("status")).toHaveTextContent("Derived 1 item from sales history.");
  await waitFor(() =>
    expect(
      screen.getByLabelText("Annual demand (D) of LMP-30 · Brass lamp, All locations"),
    ).toHaveValue("299.9935"),
  );
  expect(screen.getByText("Derived")).toBeVisible();
  expect(calls.find((c) => c.url.endsWith("/derive"))!.body).toEqual({
    items: ["i2"],
    location: null,
  });
});

test("helpers: value checks and the save payload", () => {
  expect(checkValue("holding_cost", "0")).toBe("errHolding");
  expect(checkValue("service_level", "40")).toBe("errService");
  expect(checkValue("lead_time_days", "2.5")).toBe("errLead");
  expect(checkValue("annual_demand", "-1")).toBe("errNegative");
  expect(checkValue("ordering_cost", "abc")).toBe("errNumber");
  expect(checkValue("ordering_cost", "")).toBeNull();
  expect(
    rowsToSave(GRID.results, { "i2:*": { lead_time_days: 5, ordering_cost: "" } as never }),
  ).toEqual([{ item: "i2", location: null, lead_time_days: 5, ordering_cost: null }]);
});
