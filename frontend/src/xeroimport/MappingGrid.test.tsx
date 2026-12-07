import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { ColumnsProposal, ImportFile } from "./api";
import { MappingGrid } from "./MappingGrid";

/**
 * T-01-T26 — MappingGrid: a renamed-header chart is mapped with its saved profile in one click
 * (≤ 3); without a profile the person picks the fields (the sources shown), required fields are
 * named until mapped, the mapping is saved as a practice profile; ↑ / ↓ move between pickers.
 */
const FILE: ImportFile = {
  id: "f1",
  name: "coa_renamed.csv",
  size: 10,
  mime: "text/csv",
  export_type: "unknown",
  encoding: "utf-8",
  delimiter: ",",
  sheet: "",
  header_row: 1,
  date_format: "",
  row_count: 142,
  columns: {},
  status: "uploaded",
  row_stats: {},
};
const FIELDS = [
  { key: "code", label: "Code", required: true },
  { key: "name", label: "Name", required: true },
  { key: "type", label: "Type", required: true },
  { key: "balance", label: "Balance", required: false },
];

function proposal(profile: string): ColumnsProposal {
  const source = profile ? "profile" : null;
  return {
    file: FILE,
    export_type: "chart_of_accounts",
    profile,
    fields: FIELDS,
    export_types: [{ key: "chart_of_accounts", label: "Chart of accounts" }],
    columns: [
      {
        header: "Account No.",
        field: profile ? "code" : "code",
        confidence: source ?? "similar",
        samples: ["1000", "1100"],
      },
      {
        header: "Account Title",
        field: profile ? "name" : "",
        confidence: source ?? "none",
        samples: ["Petty Cash"],
      },
      {
        header: "Category",
        field: profile ? "type" : "",
        confidence: source ?? "none",
        samples: ["Current Asset"],
      },
      { header: "Balance", field: "balance", confidence: source ?? "exact", samples: ["-994.17"] },
    ],
  };
}

let calls: { method: string; url: string; body: unknown }[];
let profile: string;

beforeEach(() => {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({ method, url, body });
        if (method === "PUT")
          return { body: { ...FILE, export_type: "chart_of_accounts", columns: body.columns } };
        return { body: proposal(profile) };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("a renamed-header file with a saved profile maps in one click", async () => {
  const user = userEvent.setup();
  profile = "Xero CoA (renamed)";
  const confirmed = vi.fn();
  renderWithIntl(<MappingGrid org="acme" batchId="b1" file={FILE} onConfirmed={confirmed} />);
  expect(await screen.findByText("Saved profile applied: Xero CoA (renamed)")).toBeInTheDocument();
  expect(screen.getByText("Every required field has a column.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Confirm mapping" }));
  await waitFor(() => expect(confirmed).toHaveBeenCalled());
  expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
    columns: {
      "Account No.": "code",
      "Account Title": "name",
      Category: "type",
      Balance: "balance",
    },
    export_type: "chart_of_accounts",
  });
});

it("without a profile: pick fields, required named until mapped, save as profile", async () => {
  const user = userEvent.setup();
  profile = "";
  renderWithIntl(<MappingGrid org="acme" batchId="b1" file={FILE} onConfirmed={vi.fn()} />);
  expect(await screen.findByText("Still to map: Name, Type")).toBeInTheDocument();
  expect(screen.getAllByText("Needs attention")).toHaveLength(2);
  expect(screen.getByText("Similar name")).toBeInTheDocument();
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Numo9 field for Account Title" }),
    "name",
  );
  await user.selectOptions(
    screen.getByRole("combobox", { name: "Numo9 field for Category" }),
    "type",
  );
  expect(screen.getByText("Every required field has a column.")).toBeInTheDocument();
  await user.type(
    screen.getByLabelText("Save as a profile for the practice (optional)"),
    "Lakeview CoA",
  );
  await user.click(screen.getByRole("button", { name: "Confirm mapping" }));
  await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
  expect((calls.find((c) => c.method === "PUT")?.body as { save_as: string }).save_as).toBe(
    "Lakeview CoA",
  );
});

it("arrow keys move between the field pickers", async () => {
  const user = userEvent.setup();
  profile = "";
  renderWithIntl(<MappingGrid org="acme" batchId="b1" file={FILE} onConfirmed={vi.fn()} />);
  const first = await screen.findByRole("combobox", { name: "Numo9 field for Account No." });
  first.focus();
  await user.keyboard("{ArrowDown}");
  expect(screen.getByRole("combobox", { name: "Numo9 field for Account Title" })).toHaveFocus();
  await user.keyboard("{ArrowUp}");
  expect(first).toHaveFocus();
});
