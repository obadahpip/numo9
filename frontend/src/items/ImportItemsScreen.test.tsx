import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { ORG, serveJson } from "./fixtures";
import { ImportItemsScreen, exportUrl, type ImportAnswer } from "./ImportItemsScreen";

/**
 * H-01-T21 — item import screen: export links; "Review the file" runs a dry run showing the
 * mapping, totals and each row's changes or problems; Import applies with the mapping shown.
 */
afterEach(() => vi.unstubAllGlobals());

const ANSWER: ImportAnswer = {
  applied: false,
  headers: ["Code", "Name", "Sale price"],
  columns: { Code: "code", Name: "name", "Sale price": "sales_price" },
  fields: [
    { key: "code", label: "Code", match_key: true },
    { key: "name", label: "Name", match_key: false },
    { key: "sales_price", label: "Sale price", match_key: false },
  ],
  counts: { create: 1, update: 1, unchanged: 0, error: 1 },
  rows: [
    {
      row: 2,
      key: "CH-100",
      action: "update",
      label: "CH-100 Oak chair",
      changes: { sales_price: ["150.0000", "165.0000"] },
      errors: [],
    },
    { row: 3, key: "SV-2", action: "create", label: "SV-2 Install", changes: {}, errors: [] },
    {
      row: 4,
      key: "X",
      action: "error",
      label: "",
      changes: {},
      errors: [
        { field: "sales_price", code: "inventory.import.number", message: "abc isn't an amount." },
      ],
    },
  ],
};

it("checks the file, then imports with the mapping shown", async () => {
  const sent: FormData[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        const form = init?.body as FormData;
        sent.push(form);
        return { body: { ...ANSWER, applied: form.get("apply") === "true" } };
      }),
    ),
  );
  renderWithIntl(<ImportItemsScreen org={ORG} />);
  expect(screen.getByRole("link", { name: "Download CSV" })).toHaveAttribute(
    "href",
    exportUrl(ORG, "csv"),
  );
  await userEvent.upload(
    screen.getByLabelText("CSV or Excel file"),
    new File(["Code,Name\n"], "items.csv"),
  );
  await userEvent.click(screen.getByRole("button", { name: "Review the file" }));
  expect(
    await screen.findByText("1 new · 1 changed · 0 unchanged · 1 with problems"),
  ).toBeInTheDocument();
  expect(screen.getByText("Sale price: 150.0000 → 165.0000")).toBeInTheDocument();
  expect(screen.getByText(/abc isn't an amount/)).toBeInTheDocument();
  expect(sent[0]?.get("apply")).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Import 2 items" }));
  await waitFor(() =>
    expect(
      screen.getByText("Import finished. It's one entry in the audit log."),
    ).toBeInTheDocument(),
  );
  expect(sent[1]?.get("apply")).toBe("true");
  expect(JSON.parse(String(sent[1]?.get("columns")))).toEqual(ANSWER.columns);
});
