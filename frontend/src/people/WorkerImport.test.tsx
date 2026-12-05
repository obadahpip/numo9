import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import type { ImportAnswer } from "./api";
import { ORG, TEST_SIN } from "./fixtures";
import { WorkerImport } from "./WorkerImport";

/**
 * M-01-T15 — the worker import screen: dry run with the suggested mapping, the report (totals,
 * actions, an invalid SIN with its row number, changes with the SIN only by name), remapping and
 * checking again, applying.
 */
afterEach(() => vi.unstubAllGlobals());

const answer = (applied = false): ImportAnswer => ({
  headers: ["External ID", "First", "SIN"],
  columns: { "External ID": "external_id", First: "legal_first_name", SIN: "sin" },
  fields: [
    { key: "external_id", label: "External ID", match_key: true, required: false },
    { key: "legal_first_name", label: "Legal first name", match_key: false, required: false },
    { key: "sin", label: "SIN", match_key: false, required: false },
  ],
  applied,
  counts: { create: 1, update: 0, unchanged: 1, error: 1 },
  rows: [
    {
      row: 2,
      key: "ADP-001",
      action: "create",
      label: "Maya Chen",
      changes: { legal_first_name: [null, "Maya"], sin: [null, { masked: true }] },
      errors: [],
    },
    {
      row: 3,
      key: "ADP-002",
      action: "unchanged",
      label: "Julien Tremblay",
      changes: {},
      errors: [],
    },
    {
      row: 4,
      key: "ADP-003",
      action: "error",
      label: "",
      changes: {},
      errors: [
        {
          field: "sin",
          code: "people.import.invalid",
          message: "This SIN doesn't pass the CRA check-digit test.",
        },
      ],
    },
  ],
});

it("checks the file, shows the report with the bad SIN's row, remaps and imports", async () => {
  const bodies: FormData[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((_url, init) => {
        const form = init?.body as FormData;
        bodies.push(form);
        return { body: answer(form.get("apply") === "true") };
      }),
    ),
  );
  const { container } = renderWithIntl(<WorkerImport org={ORG} />);
  const file = new File(["External ID,First,SIN\n"], "workers.csv", { type: "text/csv" });
  await userEvent.upload(screen.getByLabelText("File"), file);
  await userEvent.click(screen.getByRole("button", { name: "Review the file (dry run)" }));
  expect(
    await screen.findByText("1 new · 0 updated · 1 unchanged · 1 with errors"),
  ).toBeInTheDocument();
  expect(screen.getByText("Nothing has been written yet.")).toBeInTheDocument();
  const report = container.querySelector("[data-import-report]") as HTMLElement;
  const bad = within(report).getByText("4").closest("tr") as HTMLElement;
  expect(
    within(bad).getByText("SIN: This SIN doesn't pass the CRA check-digit test."),
  ).toBeInTheDocument();
  expect(within(report).getByText("Changes: Legal first name, SIN")).toBeInTheDocument();
  expect(container.innerHTML).not.toContain(TEST_SIN);
  await expectNoAxeViolations();
  expect(bodies[0]?.get("columns")).toBeNull();
  await userEvent.selectOptions(screen.getByLabelText("First"), "");
  await userEvent.click(screen.getByRole("button", { name: "Review again with this mapping" }));
  await waitFor(() => expect(bodies).toHaveLength(2));
  expect(JSON.parse(String(bodies[1]?.get("columns")))).toEqual({
    "External ID": "external_id",
    First: "",
    SIN: "sin",
  });
  await userEvent.click(await screen.findByRole("button", { name: "Import 1 worker" }));
  expect(await screen.findByText("Imported. Rows with errors were skipped.")).toBeInTheDocument();
  expect(bodies[2]?.get("apply")).toBe("true");
});

it("explains a file that can't be read", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson(() => ({ status: 400, body: { file: ["This file isn't a CSV or Excel file."] } })),
    ),
  );
  renderWithIntl(<WorkerImport org={ORG} />);
  await userEvent.upload(
    screen.getByLabelText("File"),
    new File(["x"], "broken.csv", { type: "text/csv" }),
  );
  await userEvent.click(screen.getByRole("button", { name: "Review the file (dry run)" }));
  expect(await screen.findByRole("alert")).toHaveTextContent(
    "This file isn't a CSV or Excel file.",
  );
});
