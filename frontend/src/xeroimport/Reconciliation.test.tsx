import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, Tieout, TieoutDrill } from "./api";
import { ImportStep } from "./ImportStep";
import { comparison, comparisonCsv, Reconciliation } from "./Reconciliation";

/**
 * T-01-T46 — reconciliation: hero difference, month strip, comparison table sorted by code with
 * opening / movement / closing, drill-down drawer to Xero rows and Numo9 lines, "Explain this
 * difference"; Flow B in ≤ 3 clicks; the CSV export is the table on screen.
 */
const TIEOUT: Tieout = {
  ran_at: "2026-12-07T10:00:00Z",
  conversion_date: "2026-07-01",
  difference: "0.01",
  dates: [
    {
      date: "2026-06-30",
      kind: "conversion",
      difference: "0.00",
      rows: [
        {
          xero_code: "6200",
          name: "Office Supplies",
          numo9_codes: ["6200"],
          xero: "0.00",
          numo9: "0.00",
          difference: "0.00",
        },
        {
          xero_code: "1010",
          name: "Chequing",
          numo9_codes: ["1010"],
          xero: "25000.00",
          numo9: "25000.00",
          difference: "0.00",
        },
      ],
    },
    {
      date: "2026-07-31",
      kind: "month_end",
      difference: "0.01",
      rows: [
        {
          xero_code: "6200",
          name: "Office Supplies",
          numo9_codes: ["6200"],
          xero: "84.01",
          numo9: "84.00",
          difference: "-0.01",
        },
        {
          xero_code: "1010",
          name: "Chequing",
          numo9_codes: ["1010"],
          xero: "24000.00",
          numo9: "24000.00",
          difference: "0.00",
        },
      ],
    },
  ],
  subledgers: [],
  ranking: [
    {
      kind: "account",
      key: "6200",
      name: "Office Supplies",
      first_date: "2026-07-31",
      difference: "-0.01",
    },
  ],
};
const DRILL: TieoutDrill = {
  code: "6200",
  date: "2026-07-31",
  since: "2026-06-30",
  xero_rows: [
    {
      file: "tb_2026-07-31.csv",
      row: 9,
      account: "Office Supplies",
      debit: "84.01",
      credit: "0.00",
    },
  ],
  numo9_lines: [
    {
      date: "2026-07-12",
      journal: 7,
      entry: "e7",
      account: "6200",
      narration: "Spend money: Paper",
      source_type: "banking.banktransaction",
      description: "",
      debit: "84.00",
      credit: "0.00",
    },
  ],
  explanation: "Numo9 shows 84.00 and Xero 84.01: 0.01 less in Numo9.",
};

let calls: string[];
beforeEach(() => {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        calls.push(`${init?.method ?? "GET"} ${url}`);
        if (url.includes("/tieout/drill")) return { body: DRILL };
        if (url.endsWith("/tieout")) return { body: TIEOUT };
        if (url.endsWith("/import") && init?.method === "POST") {
          return { status: 409, body: { code: "x", detail: "Run the dry run first." } };
        }
        if (url.endsWith("/import")) return { status: 404, body: {} };
        return { status: 404, body: {} };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

const BATCH = { id: "b1", status: "imported", stats: {} } as unknown as Batch;

it("Flow B: hero, month strip, sorted table, drawer and explanation in ≤ 3 clicks", async () => {
  const user = userEvent.setup();
  renderWithIntl(<Reconciliation org="acme" batch={BATCH} />);
  expect(await screen.findByTestId("tieout-difference")).toHaveTextContent("0.01");
  expect(screen.getByRole("status")).toHaveTextContent(
    "1 difference to explain before you can finalise.",
  );
  const strip = screen.getByRole("group", { name: "Dates compared" });
  await user.click(within(strip).getByRole("button", { name: /2026-07-31/ })); // click 1
  const rows = screen.getAllByRole("row").slice(1);
  expect(rows.map((r) => within(r).getAllByRole("cell")[0]?.textContent)).toEqual(["1010", "6200"]);
  expect(
    within(rows[0]!)
      .getAllByRole("cell")
      .map((c) => c.textContent),
  ).toEqual(["1010", "Chequing", "25000.00", "-1000.00", "24000.00", "24000.00", "0.00"]);
  await user.click(screen.getByRole("button", { name: "Details of Office Supplies" })); // click 2
  const drawer = await screen.findByRole("dialog");
  await waitFor(() =>
    expect(
      within(drawer).getByText("tb_2026-07-31.csv, row 9: Dr 84.01 · Cr 0.00"),
    ).toBeInTheDocument(),
  );
  expect(within(drawer).getByText(/journal 7 · Spend money: Paper: Dr 84.00/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Explain this difference" })); // click 3
  expect(within(drawer).getByRole("status")).toHaveTextContent("0.01 less in Numo9");
  expect(calls).toContain(
    "GET /api/v1/o/acme/imports/xero/batches/b1/tieout/drill?code=6200&date=2026-07-31",
  );
});

it("the export is the table on screen", () => {
  const rows = comparison(TIEOUT, 1);
  const csv = comparisonCsv(rows).split("\n");
  expect(csv[0]).toBe(
    '"code","account","xero_opening","xero_movement","xero_closing","numo9","difference"',
  );
  expect(csv[2]).toBe('"6200","Office Supplies","0.00","84.01","84.01","84.00","-0.01"');
  expect(csv).toHaveLength(rows.length + 1);
});

it("import step: a refused import shows the reason", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ImportStep org="acme" batch={{ ...BATCH, status: "dry_run" } as Batch} />);
  await user.click(screen.getByRole("button", { name: "Import now" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "The import can't start: Run the dry run first.",
  );
});
