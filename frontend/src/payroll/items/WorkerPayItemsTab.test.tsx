import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";
import { ALL_TYPES, automobile, unionDues } from "./fixtures";
import type { PayItem } from "./itemsApi";
import { WorkerPayItemsTab } from "./WorkerPayItemsTab";

/**
 * N-03-T14 — the employee's Benefits & pay items tab (effective-dated items with status,
 * treatment and amount) and the automobile calculator modal, whose result fills the item amount.
 */
afterEach(() => vi.unstubAllGlobals());

function payItem(fields: Partial<PayItem>): PayItem {
  return {
    id: "pi-1",
    worker: "w-1",
    item_type: {
      id: unionDues.id,
      code: unionDues.code,
      name: unionDues.display_name,
      category: unionDues.category,
      calc_method: unionDues.calc_method,
      formula: "",
      flags: unionDues.flags,
    },
    amount: "22.50",
    quantity: null,
    rate: null,
    frequency: "every_pay",
    effective_from: "2026-01-01",
    effective_to: null,
    inputs: {},
    note: "",
    status: "current",
    ...fields,
  };
}

const CAR_RESULT = {
  pay_date: "2026-12-11",
  periods: "12",
  standby: "8640.00",
  reduced: true,
  standby_after_reduction: "4319.14",
  operating: "3400.00",
  operating_method: "per_km",
  total: "7719.14",
  per_pay: "296.89",
  business_use: "0.6667",
  edition: "T4127 July 2026",
  steps: [
    { key: "periods", label: "30-day periods", working: "365 ÷ 30", value: "12" },
    { key: "standby", label: "Standby charge", working: "2 % × 36,000.00 × 12", value: "8,640.00" },
    {
      key: "reduced",
      label: "Reduced standby charge",
      working: "8,640.00 × 10,000 ÷ 20,004",
      value: "4,319.14",
    },
    {
      key: "operating",
      label: "Operating expense benefit",
      working: "10,000 km × 0.34",
      value: "3,400.00",
    },
    { key: "total", label: "Automobile benefit", working: "", value: "7,719.14" },
  ],
};

interface Seen {
  posts: { url: string; body: Record<string, unknown> }[];
}

function serve(): Seen {
  const seen: Seen = { posts: [] };
  let attempts = 0;
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as Record<string, unknown>;
          seen.posts.push({ url, body });
          if (url.endsWith("/automobile-benefit")) return { body: CAR_RESULT };
          attempts += 1;
          if (attempts === 1) {
            return {
              status: 400,
              body: {
                effective_from: [
                  "Maya Chen already has Union dues in force on some of these days. End the current one first: a change is a new row.",
                ],
              },
            };
          }
          const type = body.item_type === automobile.id ? automobile : unionDues;
          return {
            status: 201,
            body: payItem({
              id: `pi-${attempts}`,
              item_type: {
                ...payItem({}).item_type,
                id: type.id,
                code: type.code,
                name: type.display_name,
                category: type.category,
                flags: type.flags,
              },
              amount: String(body.amount),
            }),
          };
        }
        if (url.includes("/pay-items")) {
          return {
            body: {
              results: [
                payItem({}),
                payItem({
                  id: "pi-0",
                  item_type: {
                    ...payItem({}).item_type,
                    code: "overtime",
                    name: "Overtime 1.5×",
                    category: "earning",
                    calc_method: "hours",
                    flags: ALL_TYPES[0]!.flags,
                  },
                  amount: null,
                  quantity: "6.00",
                  rate: "32.5000",
                  frequency: "once",
                  effective_from: "2026-12-06",
                  effective_to: "2026-12-19",
                  status: "scheduled",
                }),
              ],
            },
          };
        }
        return { body: { results: ALL_TYPES } };
      }),
    ),
  );
  return seen;
}

const WORKER = { id: "w-1", display_name: "Maya Chen" };

it("lists the pay items with amount, frequency, dates, treatment and status", async () => {
  serve();
  const { container } = renderWithIntl(<WorkerPayItemsTab org="acme" worker={WORKER} />);
  expect(await screen.findByRole("heading", { name: "Benefits & pay items" })).toBeVisible();
  const dues = container.querySelector('[data-pay-item="union_dues"]') as HTMLElement;
  expect(within(dues).getByText("$22.50 / pay")).toBeInTheDocument();
  expect(within(dues).getByText("Every pay")).toBeInTheDocument();
  expect(within(dues).getByText("Current")).toBeInTheDocument();
  expect(within(dues).getByText("Reduces Tax")).toBeInTheDocument();
  const overtime = container.querySelector('[data-pay-item="overtime"]') as HTMLElement;
  expect(within(overtime).getByText("6 h × $32.50")).toBeInTheDocument();
  expect(within(overtime).getByText("Scheduled")).toBeInTheDocument();
  expect(within(overtime).getByText("Once")).toBeInTheDocument();
  await expectNoAxeViolations(container);
});

it("adds a pay item, showing the refusal first", async () => {
  const seen = serve();
  renderWithIntl(<WorkerPayItemsTab org="acme" worker={WORKER} />);
  await userEvent.click(await screen.findByRole("button", { name: "Add pay item" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.selectOptions(within(dialog).getByLabelText("Item type"), unionDues.id);
  expect(within(dialog).getByText("Calculation: fixed amount")).toBeInTheDocument();
  await userEvent.type(within(dialog).getByLabelText("Amount per pay"), "25.00");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
  expect(await within(dialog).findAllByText(/already has Union dues in force/)).toHaveLength(2);
  await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
  expect(await screen.findByText("Union dues added.")).toBeInTheDocument();
  const last = seen.posts.at(-1)!;
  expect(last.url).toBe("/api/v1/o/acme/payroll/workers/w-1/pay-items");
  expect(last.body).toMatchObject({
    item_type: unionDues.id,
    amount: "25.00",
    frequency: "every_pay",
  });
});

it("the automobile calculator fills the item amount", async () => {
  const seen = serve();
  renderWithIntl(<WorkerPayItemsTab org="acme" worker={WORKER} />);
  await userEvent.click(await screen.findByRole("button", { name: "Add pay item" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.selectOptions(within(dialog).getByLabelText("Item type"), automobile.id);
  await userEvent.click(
    within(dialog).getByRole("button", { name: "Open the automobile calculator" }),
  );
  const calc = await screen.findByRole("dialog", { name: "Automobile benefit calculator" });
  await userEvent.type(within(calc).getByLabelText("Cost including GST/HST and PST"), "36000");
  await userEvent.type(within(calc).getByLabelText("Days available to the employee"), "365");
  await userEvent.type(within(calc).getByLabelText("Personal kilometres"), "10000");
  await userEvent.type(within(calc).getByLabelText("Total kilometres"), "30000");
  await userEvent.click(within(calc).getByRole("button", { name: "Calculate" }));
  expect(await within(calc).findByText("8,640.00 × 10,000 ÷ 20,004")).toBeInTheDocument();
  expect(
    within(calc).getByText(/Automobile benefit: \$7,719.14 · Per pay: \$296.89/),
  ).toBeInTheDocument();
  expect(within(calc).getByText("Rates from the edition T4127 July 2026.")).toBeInTheDocument();
  const asked = seen.posts.find((p) => p.url.endsWith("/automobile-benefit"))!;
  expect(asked.body).toMatchObject({
    cost: "36000",
    days_available: "365",
    periods_per_year: "26",
  });
  await userEvent.click(within(calc).getByRole("button", { name: "Use $296.89" }));
  await waitFor(() =>
    expect(screen.queryByRole("dialog", { name: "Automobile benefit calculator" })).toBeNull(),
  );
  expect(within(dialog).getByLabelText("Amount per pay")).toHaveValue("296.89");
  await userEvent.click(within(dialog).getByRole("button", { name: "Save" })); // refused once
  await userEvent.click(within(dialog).getByRole("button", { name: "Save" }));
  const saved = seen.posts.filter((p) => p.url.endsWith("/pay-items")).at(-1)!;
  expect(saved.body).toMatchObject({ item_type: automobile.id, amount: "296.89" });
  expect((saved.body.inputs as Record<string, unknown>).personal_km).toBe("10000");
});
