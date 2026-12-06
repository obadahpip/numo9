import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { ALL_TYPES, box14, itemType, lodging, otherBenefits } from "./fixtures";
import { boxCodesUrl, reportingText } from "./itemsApi";
import { PayItemTypesGrid } from "./PayItemTypesGrid";

/**
 * N-03-T13 — the pay item types grid (category tabs with counts, treatment chips, T4 / RL-1,
 * system vs custom, search) and the box / code picker (searchable by box number and words,
 * keyboard choice), with the server's refusals shown before saving.
 */
afterEach(() => vi.unstubAllGlobals());

interface Seen {
  urls: string[];
  posts: unknown[];
}

function serve(): Seen {
  const seen: Seen = { urls: [], posts: [] };
  let attempts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        seen.urls.push(url);
        if (url.includes("/box-codes")) {
          const q = new URL(url, "http://x").searchParams.get("q") ?? "";
          const rows = [lodging, otherBenefits, box14].filter(
            (r) => !q || r.code === q || r.title.toLowerCase().includes(q.toLowerCase()),
          );
          return { body: { results: rows } };
        }
        if (url.endsWith("/item-types") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as Record<string, unknown>;
          seen.posts.push(body);
          attempts += 1;
          if (attempts === 1) {
            return {
              status: 400,
              body: {
                t4_code: [
                  "A taxable benefit is reported in box 14 with its other-information code (30, 34, 40 …): choose the code.",
                ],
              },
            };
          }
          return {
            status: 201,
            body: itemType({
              id: "type-new",
              code: "staff_housing",
              name: "Staff housing",
              display_name: "Staff housing",
              category: "taxable_benefit",
              is_system: false,
              locked: [],
              t4_code: "30",
              sort: 200,
            }),
          };
        }
        return { body: { results: ALL_TYPES } };
      }),
    ),
  );
  return seen;
}

it("lists the types with tabs, treatment chips, boxes and system badges", async () => {
  serve();
  const { container } = renderWithIntl(<PayItemTypesGrid org="acme" />);
  expect(
    await screen.findByRole("heading", { name: "Earnings, deductions & benefits" }),
  ).toBeVisible();
  expect(screen.getByRole("tab", { name: "All 3" })).toHaveAttribute("aria-selected", "true");
  expect(screen.getByRole("tab", { name: "Taxable benefits 1" })).toBeInTheDocument();
  const car = container.querySelector('[data-type="automobile"]') as HTMLElement;
  expect(within(car).getByText("14 · 34")).toBeInTheDocument();
  expect(within(car).getByText("W")).toBeInTheDocument();
  expect(within(car).getByText("CPP/QPP")).toBeInTheDocument();
  expect(within(car).queryByText("EI")).not.toBeInTheDocument(); // non-cash: not insurable
  expect(within(car).getByText("Non-cash")).toBeInTheDocument();
  expect(within(car).getByText("System")).toBeInTheDocument();
  const dues = container.querySelector('[data-type="union_dues"]') as HTMLElement;
  expect(within(dues).getByText("Reduces Tax")).toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: "Pre-tax deductions 1" }));
  expect(screen.queryByText("Overtime 1.5×")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("tab", { name: "All 3" }));
  await userEvent.type(screen.getByLabelText("Search types"), "34");
  expect(screen.getAllByRole("row")).toHaveLength(2); // header + automobile
  expect(reportingText(ALL_TYPES[2]!)).toBe("T4 14 · 34 · RL-1 A · W");
  await expectNoAxeViolations(container);
});

it("system types keep their treatment in the editor", async () => {
  serve();
  renderWithIntl(<PayItemTypesGrid org="acme" />);
  await userEvent.click(
    await screen.findByRole("button", { name: "Automobile standby & operating" }),
  );
  const dialog = await screen.findByRole("dialog");
  expect(within(dialog).getByText(/A system type keeps its treatment/)).toBeInTheDocument();
  expect(within(dialog).getByLabelText("Category")).toBeDisabled();
  expect(within(dialog).getByLabelText("Name")).toBeEnabled();
  expect(within(dialog).getByRole("button", { name: "34" })).toBeDisabled();
});

it("creates a type with the picker, showing the refusal first", async () => {
  const seen = serve();
  renderWithIntl(<PayItemTypesGrid org="acme" />);
  await userEvent.click(await screen.findByRole("button", { name: "New type" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.type(within(dialog).getByLabelText("Name"), "Staff housing");
  await userEvent.type(within(dialog).getByLabelText(/^Code/), "staff_housing");
  await userEvent.selectOptions(within(dialog).getByLabelText("Category"), "taxable_benefit");
  await userEvent.click(within(dialog).getByLabelText("Taxable — federal"));
  await userEvent.click(within(dialog).getByLabelText("Non-cash (benefit in kind)"));
  await userEvent.click(within(dialog).getByRole("button", { name: "Save type" }));
  expect(await within(dialog).findByText("Fix before saving")).toBeInTheDocument();
  expect(within(dialog).getAllByText(/choose the code/)).toHaveLength(2);
  // The T4 other-information code picker: search by words, keyboard choice.
  const codeField = within(dialog).getByText("T4 other-information code").parentElement!;
  await userEvent.click(within(codeField).getByRole("button", { name: "Choose…" }));
  const picker = await screen.findByLabelText("Search by box number or words");
  await userEvent.type(picker, "lodging");
  await waitFor(() => expect(seen.urls).toContain(boxCodesUrl("acme", "lodging", "T4")));
  expect(await screen.findByText(/Housing, rent-free/)).toBeInTheDocument();
  await userEvent.keyboard("{Enter}");
  await waitFor(() => expect(screen.queryByLabelText("Search by box number or words")).toBeNull());
  expect(within(dialog).getByRole("button", { name: "30" })).toBeInTheDocument();
  await userEvent.click(within(dialog).getByRole("button", { name: "Save type" }));
  expect(await screen.findByText("Staff housing saved.")).toBeInTheDocument();
  const last = seen.posts.at(-1) as Record<string, unknown>;
  expect(last).toMatchObject({ code: "staff_housing", category: "taxable_benefit", t4_code: "30" });
  expect((last.flags as Record<string, boolean>).non_cash).toBe(true);
});

it("finds a code by its number", async () => {
  const seen = serve();
  renderWithIntl(<PayItemTypesGrid org="acme" />);
  await userEvent.click(await screen.findByRole("button", { name: "New type" }));
  const dialog = await screen.findByRole("dialog");
  const codeField = within(dialog).getByText("T4 other-information code").parentElement!;
  await userEvent.click(within(codeField).getByRole("button", { name: "Choose…" }));
  await userEvent.type(await screen.findByLabelText("Search by box number or words"), "40");
  await waitFor(() => expect(seen.urls).toContain(boxCodesUrl("acme", "40", "T4")));
  const options = await screen.findAllByRole("option");
  expect(options[0]).toHaveTextContent("Other taxable allowances and benefits");
  expect(options.at(-1)).toHaveTextContent("Not reported on a slip");
});
