import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { renderWithIntl } from "@/test/intl";

import { ORG, PV1, V1, V2, list, serveJson, version } from "./fixtures";
import { TemplateVersions } from "./TemplateVersions";

/**
 * I-04-T10 — the template versions screen: active per tax year, the Active badge on the versions
 * that apply, publish a draft, compare two versions, apply to existing assets with a preview.
 */
afterEach(() => vi.unstubAllGlobals());

it("shows which version is active for which tax year", async () => {
  vi.stubGlobal("fetch", vi.fn(serveJson(() => ({ body: list() }))));
  const { container } = renderWithIntl(<TemplateVersions org={ORG} />);
  const year = await screen.findByText("2027: organisation v1 · 2026 · practice v1 · 2026");
  expect(year).toHaveAttribute("data-active-year", "2027");
  const table = screen.getByRole("table", { name: "Template versions" });
  const rows = within(table).getAllByRole("row").slice(1);
  expect(rows.map((r) => r.getAttribute("data-active"))).toEqual(["no", "yes", "no"]);
  expect(within(rows[1] as HTMLElement).getByText("Active")).toBeInTheDocument();
  expect(within(rows[0] as HTMLElement).queryByText("Active")).toBeNull();
  expect(within(rows[0] as HTMLElement).getByText("Draft")).toBeInTheDocument();
  expect(within(rows[2] as HTMLElement).getByText("Practice · North Star CPA")).toBeInTheDocument();
  // The organisation draft can be published by someone who manages templates here.
  expect(within(rows[0] as HTMLElement).getByRole("button", { name: "Publish" })).toBeVisible();
  await expectNoAxeViolations(container);
});

it("publishes a draft and the badge moves", async () => {
  let published = false;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith(`/${V2}/publish`) && init?.method === "POST") {
          published = true;
          return { body: version({ id: V2 }) };
        }
        if (!published) return { body: list() };
        return {
          body: list({
            results: [
              version({ id: V2, number: 2, label: "v2 · 2027", tax_year: 2027, active: true }),
              version(),
            ],
            active: [
              { tax_year: 2027, organisation: V2, practice: null },
              { tax_year: 2026, organisation: V1, practice: null },
            ],
          }),
        };
      }),
    ),
  );
  renderWithIntl(<TemplateVersions org={ORG} />);
  await userEvent.click(await screen.findByRole("button", { name: "Publish" }));
  expect(await screen.findByText("Published v2 · 2027.")).toBeInTheDocument();
  expect(await screen.findByText("2027: organisation v2 · 2027 · practice —")).toBeInTheDocument();
  const row = document.querySelector(`[data-version='${V2}']`) as HTMLElement;
  expect(row).toHaveAttribute("data-active", "yes");
});

it("compares two versions row by row", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url) => {
        if (url.includes("/compare?with=")) {
          return {
            body: {
              left: version(),
              right: version({ id: PV1, level_label: "Practice" }),
              rows: [
                {
                  category: "furniture",
                  left: { book_method: "db", rate: "20.00", life_months: null, cca_class_no: "8" },
                  right: { book_method: "db", rate: "30.00", life_months: null, cca_class_no: "8" },
                  changed: ["rate"],
                  status: "changed",
                },
                {
                  category: "vehicles",
                  left: null,
                  right: {
                    book_method: "db",
                    rate: "30.00",
                    life_months: null,
                    cca_class_no: "10",
                  },
                  changed: [],
                  status: "added",
                },
              ],
            },
          };
        }
        return { body: list() };
      }),
    ),
  );
  renderWithIntl(<TemplateVersions org={ORG} />);
  const compare = await screen.findByRole("button", { name: "Compare the two versions" });
  expect(compare).toBeDisabled();
  await userEvent.click(screen.getByLabelText("Compare Organisation v1 · 2026"));
  await userEvent.click(screen.getByLabelText("Compare Practice v1 · 2026"));
  await userEvent.click(compare);
  const table = await screen.findByRole("table", {
    name: "Organisation v1 · 2026 compared with Practice v1 · 2026",
  });
  const furniture = within(table).getByText("furniture").closest("tr") as HTMLElement;
  expect(within(furniture).getByText("Declining balance 30 % · CCA 8")).toBeInTheDocument();
  expect(within(furniture).getByText("Changed")).toBeInTheDocument();
  expect(within(table).getByText("Added")).toBeInTheDocument();
});

it("applies to existing assets after a preview", async () => {
  const applied: unknown[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith(`/${V1}/apply-preview`)) {
          return {
            body: {
              count: 1,
              lines: [
                {
                  asset_id: "a1",
                  number: "FA-0001",
                  name: "Reception desk",
                  asset_type: "Furniture and fixtures",
                  category: "furniture",
                  before: {
                    book_method: "sl",
                    book_rate: null,
                    useful_life_months: 84,
                    convention: "full_month",
                  },
                  after: {
                    book_method: "db",
                    book_rate: "20.00",
                    useful_life_months: null,
                    convention: "full_month",
                  },
                  changed: ["book_method", "book_rate", "useful_life_months"],
                },
              ],
            },
          };
        }
        if (url.endsWith(`/${V1}/apply`)) {
          applied.push(JSON.parse(String(init?.body)));
          return { status: 202, body: { job: { id: "j1", status: "queued" } } };
        }
        return { body: list() };
      }),
    ),
  );
  renderWithIntl(<TemplateVersions org={ORG} />);
  const rows = await screen.findAllByRole("button", { name: "Apply to existing assets…" });
  await userEvent.click(rows[0] as HTMLElement);
  const dialog = await screen.findByRole("dialog", { name: "Apply v1 · 2026 to existing assets" });
  expect(
    await within(dialog).findByText(
      "FA-0001 · Reception desk: Straight-line 84 months → Declining balance 20 %",
    ),
  ).toBeInTheDocument();
  expect(applied).toEqual([]);
  await userEvent.click(within(dialog).getByRole("button", { name: "Apply to 1 asset" }));
  expect(await screen.findByText(/Applying in the background/)).toBeInTheDocument();
  expect(applied).toEqual([{ asset_ids: ["a1"] }]);
});
