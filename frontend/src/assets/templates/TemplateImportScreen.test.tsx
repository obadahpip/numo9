import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { FAILED, ORG, V1, detail, list, report, serveJson } from "./fixtures";
import { TemplateImportScreen } from "./TemplateImportScreen";

/**
 * I-04-T09 — the depreciation template importer: Upload · Map · Review (shared ImportSteps),
 * the dry run's mapping, row errors with row and column, "Download errors as XLSX", the
 * self-test (green or red diff), then save as a draft and publish.
 */
afterEach(() => vi.unstubAllGlobals());

async function upload(): Promise<void> {
  await userEvent.upload(
    screen.getByLabelText("Template file (CSV or Excel)"),
    new File(["x"], "client_furniture.xlsx"),
  );
  await userEvent.click(screen.getByRole("button", { name: "Read the file" }));
}

it("uploads, maps, reviews, saves a draft and publishes", async () => {
  const calls: { url: string; method: string; form?: FormData }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        calls.push({ url, method, form: init?.body as FormData | undefined });
        if (url.endsWith("/validate")) return { body: report() };
        if (url.endsWith(`/${V1}/publish`)) return { body: detail() };
        if (url.endsWith("/assets/templates") && method === "POST") {
          return { status: 201, body: detail({ status: "draft", number: 1 }) };
        }
        return { body: list() };
      }),
    ),
  );
  const { container } = renderWithIntl(<TemplateImportScreen org={ORG} />);
  const steps = screen.getByRole("list", { name: "Import steps" });
  expect(within(steps).getByText("1. Upload")).toHaveAttribute("aria-current", "step");
  expect(screen.getByRole("heading", { name: "Step 1 of 3: Upload" })).toBeInTheDocument();
  await upload();
  expect(await screen.findByRole("heading", { name: "Step 2 of 3: Map columns" })).toBeVisible();
  const mapping = screen.getByLabelText("Field for column Rate %");
  expect(mapping).toHaveValue("rate");
  await userEvent.selectOptions(mapping, "");
  await userEvent.click(screen.getByRole("button", { name: "Review" }));
  expect(await screen.findByRole("heading", { name: "Step 3 of 3: Review" })).toBeVisible();
  const sent = calls.filter((c) => c.url.endsWith("/validate")).at(-1)?.form;
  expect(JSON.parse(String(sent?.get("columns")))["Rate %"]).toBe("");
  expect(sent?.get("tax_year")).toBe(String(new Date().getFullYear()));
  expect(screen.getByText("2 classes are valid · 0 errors")).toBeInTheDocument();
  expect(screen.getByText(/Worked example reproduced to the cent/)).toBeInTheDocument();
  expect(screen.getByText("Declining balance 20 %")).toBeInTheDocument();
  expect(screen.getByText("Straight-line 60 months")).toBeInTheDocument();
  await expectNoAxeViolations(container);
  await userEvent.click(screen.getByRole("button", { name: "Save as draft version" }));
  expect(await screen.findByText("Saved as draft version 1 for 2026.")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Publish for 2026" }));
  expect(await screen.findByText(/New assets of these categories now start/)).toBeInTheDocument();
  expect(calls.some((c) => c.url.endsWith(`/${V1}/publish`) && c.method === "POST")).toBe(true);
});

it("lists errors by row and column and downloads them as XLSX", async () => {
  const downloads: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/validate/errors.xlsx")) {
        downloads.push(url);
        return new Response(new Blob(["xlsx"]), { status: 200 });
      }
      return serveJson(() => {
        if (url.endsWith("/validate")) {
          return {
            body: report({
              ok: false,
              publishable: false,
              rows: [],
              errors: [
                {
                  sheet: "classes",
                  row: 3,
                  column: "Rate %",
                  field: "rate",
                  code: "assets.templates.rate",
                  message: "Enter a rate above 0 % and up to 100 %.",
                  value: "150",
                },
              ],
            }),
          };
        }
        return { body: list() };
      })(input, init);
    }),
  );
  URL.createObjectURL = vi.fn(() => "blob:errors");
  URL.revokeObjectURL = vi.fn();
  renderWithIntl(<TemplateImportScreen org={ORG} />);
  await upload();
  await userEvent.click(await screen.findByRole("button", { name: "Review" }));
  const table = await screen.findByRole("table", { name: "Errors by row and column" });
  const row = within(table).getByText("150").closest("tr");
  expect(row).toHaveAttribute("data-error-row", "3");
  expect(within(row as HTMLElement).getByText("Rate %")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Save as draft version" })).toBeDisabled();
  await userEvent.click(screen.getByRole("button", { name: "Download errors as XLSX" }));
  expect(downloads).toHaveLength(1);
  expect(URL.createObjectURL).toHaveBeenCalled();
});

it("shows the red diff table when the worked example doesn't match", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) =>
        url.endsWith("/validate")
          ? { body: report({ publishable: false, self_test: FAILED }) }
          : {
              body: list({
                can_manage_practice: true,
                practice: { id: "p", name: "North Star CPA" },
              }),
            },
      ),
    ),
  );
  renderWithIntl(<TemplateImportScreen org={ORG} />);
  expect(await screen.findByLabelText("Every client of North Star CPA")).toBeInTheDocument();
  await userEvent.click(screen.getByLabelText("Every client of North Star CPA"));
  await upload();
  await userEvent.click(await screen.findByRole("button", { name: "Review" }));
  expect(
    await screen.findByText("The worked example doesn't match: publishing is blocked"),
  ).toBeInTheDocument();
  const diff = screen.getByRole("table", {
    name: "Worked example: expected and computed amortization by fiscal year",
  });
  const year = within(diff).getByText("2027").closest("tr") as HTMLElement;
  expect(year).toHaveAttribute("data-ok", "no");
  expect(within(year).getByText("Differs")).toBeInTheDocument();
  expect(within(year).getByText("-$50.00")).toBeInTheDocument();
});
