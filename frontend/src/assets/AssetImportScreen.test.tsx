import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import {
  AssetImportScreen,
  TEMPLATE_HEADERS,
  templateHref,
  type ImportAnswer,
} from "./AssetImportScreen";
import { ORG, serveJson } from "./fixtures";

/**
 * I-01-T20 — the import screen: the dry run's mapping, totals and per-row problems (nothing
 * saved), then Import applies the same mapping; the template has the import's columns.
 */
afterEach(() => vi.unstubAllGlobals());

const FIELDS = [
  { key: "number", label: "Asset number", match_key: true },
  { key: "name", label: "Name", match_key: false },
  { key: "opening_accum_dep", label: "Opening accumulated amortization", match_key: false },
];

function answer(applied: boolean): ImportAnswer {
  return {
    applied,
    headers: ["Asset number", "Name", "Accumulated depreciation"],
    columns: {
      "Asset number": "number",
      Name: "name",
      "Accumulated depreciation": "opening_accum_dep",
    },
    fields: FIELDS,
    counts: { create: 1, update: 0, unchanged: 0, error: 1 },
    rows: [
      {
        row: 2,
        key: "FA-0101",
        action: "create",
        label: "FA-0101 · Reception desk",
        changes: { opening_accum_dep: [null, "1600.00"] },
        errors: [],
      },
      {
        row: 3,
        key: "FA-0103",
        action: "error",
        label: "",
        changes: {},
        errors: [
          {
            field: "name",
            code: "assets.import.required",
            message: "A new asset needs a name and an asset type.",
          },
        ],
      },
    ],
  };
}

it("reviews the file (dry run) then imports with the same mapping", async () => {
  const forms: FormData[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        const form = init?.body as FormData;
        forms.push(form);
        return { body: answer(form.get("apply") === "true") };
      }),
    ),
  );
  renderWithIntl(<AssetImportScreen org={ORG} />);
  const file = new File(["Asset number,Name\n"], "register.csv", { type: "text/csv" });
  await userEvent.upload(screen.getByLabelText("File"), file);
  await userEvent.click(screen.getByRole("button", { name: "Review the file" }));
  expect(
    await screen.findByText("1 to add · 0 to update · 0 unchanged · 1 with problems"),
  ).toBeVisible();
  expect(forms[0]?.get("apply")).toBeNull();
  const table = screen.getByRole("table", { name: "Rows of the file" });
  expect(
    within(table).getByText("Opening accumulated amortization: empty → 1600.00"),
  ).toBeVisible();
  expect(
    within(table).getByText("Name: A new asset needs a name and an asset type."),
  ).toBeVisible();
  expect(screen.getByLabelText("Field for the column Accumulated depreciation")).toHaveValue(
    "opening_accum_dep",
  );
  await userEvent.click(screen.getByRole("button", { name: "Import 1 asset" }));
  expect(
    await screen.findByText("Imported. The register and its reconciliation are up to date."),
  ).toBeVisible();
  expect(forms[1]?.get("apply")).toBe("true");
  expect(JSON.parse(String(forms[1]?.get("columns")))).toEqual(answer(false).columns);
  await expectNoAxeViolations();
});

it("offers a template with the import's columns", () => {
  expect(decodeURIComponent(templateHref())).toContain(TEMPLATE_HEADERS.join(","));
  expect(TEMPLATE_HEADERS).toContain("Opening accumulated amortization");
});
