import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { expectNoAxeViolations } from "../../../packages/ui/src/test/axe";
import type { TaxCodeOption } from "./api";
import { json, PRACTICE, SERVICES } from "./fixtures";
import { itemKey, ServiceEditor } from "./ServiceEditor";

/**
 * O-01-T11 — service editor drawer (wireframe o01-601). Acceptance: purchase tax codes are not
 * offered (the picker shows sales codes in force today only); a future price shows "from
 * 2027-01-01". Also: required fields and the per-unit unit; create sends the checklist with
 * generated keys and the first price; server refusals land on their field; the not-registered
 * warning; adding / withdrawing a future price.
 */

const CODES: TaxCodeOption[] = [
  {
    id: "t1",
    code: "sales.ON.standard",
    name: "HST ON 13 %",
    side: "sales",
    type: "taxable",
    effective_from: "2016-07-01",
    effective_to: null,
  },
  {
    id: "t2",
    code: "sales.zero_rated",
    name: "Zero-rated",
    side: "sales",
    type: "zero_rated",
    effective_from: "2000-01-01",
    effective_to: null,
  },
  {
    id: "t3",
    code: "purchase.ON.standard",
    name: "HST ON 13 % (purchases)",
    side: "purchase",
    type: "taxable",
    effective_from: "2016-07-01",
    effective_to: null,
  },
  {
    id: "t4",
    code: "sales.NS.old",
    name: "HST NS 15 % (ended)",
    side: "sales",
    type: "taxable",
    effective_from: "2010-07-01",
    effective_to: "2025-03-31",
  },
];

interface Sent {
  method: string;
  path: string;
  body: Record<string, unknown> | null;
}

function mockApi({ registered = true, refuse = false } = {}) {
  const sent: Sent[] = [];
  let prices = [
    {
      id: "p1",
      amount: "350.00",
      currency: "CAD",
      effective_from: "2026-01-01",
      effective_to: "2026-12-31",
    },
    {
      id: "p2",
      amount: "375.00",
      currency: "CAD",
      effective_from: "2027-01-01",
      effective_to: null,
    },
  ];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = new URL(String(input), "http://numo9.test");
    const method = init?.method ?? "GET";
    const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : null;
    sent.push({ method, path: url.pathname, body });
    if (url.pathname.endsWith("/csrf")) return json({ csrfToken: "t" });
    if (url.pathname === "/api/v1/practice/services/tax-codes")
      return json({
        registered,
        billing_organisation: registered ? { id: "o1", name: "Lakeview CPA (books)" } : null,
        codes: registered
          ? CODES
          : [{ ...CODES[0]!, code: "sales.out_of_scope", type: "out_of_scope" }],
      });
    if (url.pathname === "/api/v1/practice/service-categories")
      return json({ categories: [{ id: "c1", name: "Bookkeeping", service_count: 1 }] });
    if (url.pathname === "/api/v1/practice/services" && method === "POST") {
      if (refuse)
        return json(
          {
            detail: "Another service already uses the code SVC-001.",
            code: "practice.service.code_taken",
            field: "code",
          },
          400,
        );
      return json({ ...SERVICES[0], name: body?.name, warnings: [] }, 201);
    }
    if (url.pathname.endsWith("/prices") && method === "POST") {
      prices = [
        { ...prices[0]!, effective_to: "2027-06-30" },
        { ...prices[1]!, effective_from: "2027-07-01" },
      ];
      return json(prices[1], 201);
    }
    if (url.pathname.includes("/prices/") && method === "DELETE") {
      prices = [prices[0]!];
      return new Response(null, { status: 204 });
    }
    if (url.pathname.endsWith("/prices")) return json({ prices });
    return json({}, 404);
  });
  return sent;
}

// The fixtures' next price starts on 2027-01-01: "today" is before that day.
beforeEach(
  () => void vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-15T12:00:00Z") }),
);
afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

function renderEditor(service = null as (typeof SERVICES)[number] | null) {
  const onSaved = vi.fn();
  const view = renderWithIntl(
    <ServiceEditor
      practice={PRACTICE}
      service={service}
      open
      onOpenChange={() => undefined}
      onSaved={onSaved}
    />,
  );
  return { ...view, onSaved };
}

it("offers sales codes in force today only — never a purchase code", async () => {
  mockApi();
  const user = userEvent.setup();
  renderEditor();
  const drawer = await screen.findByRole("dialog", { name: "New service" });
  const picker = within(drawer).getByRole("combobox", {
    name: "Tax code (sales codes in force today)",
  });
  await waitFor(() => expect(picker).toHaveValue("HST ON 13 %")); // preselected standard code
  await user.clear(picker);
  await user.type(picker, "HST");
  const options = await screen.findAllByRole("option");
  const names = options.map((o) => o.textContent ?? "");
  expect(names.some((n) => n.includes("HST ON 13 %"))).toBe(true);
  expect(names.some((n) => n.includes("purchases"))).toBe(false);
  expect(names.some((n) => n.includes("ended"))).toBe(false);
}, 30_000);

it("validates, then creates with the checklist and the first price", async () => {
  const sent = mockApi();
  const user = userEvent.setup();
  const { onSaved, container } = renderEditor();
  const drawer = await screen.findByRole("dialog", { name: "New service" });
  await user.click(within(drawer).getByRole("button", { name: "Save" }));
  expect(await within(drawer).findAllByText("Fill in this field.")).not.toHaveLength(0);
  expect(within(drawer).getByText("Enter a price of 0.00 or more.")).toBeVisible();

  await user.type(within(drawer).getByLabelText("Name"), "Payroll run");
  await user.selectOptions(within(drawer).getByLabelText("Billing"), "per_unit");
  await user.click(within(drawer).getByRole("button", { name: "Save" }));
  expect(
    await within(drawer).findByText("Say what one unit is (employee, slip, hour…)."),
  ).toBeVisible();
  await user.type(within(drawer).getByLabelText("Unit (employee, slip, hour…)"), "employee");
  await user.type(within(drawer).getByLabelText("Price"), "12");
  await user.selectOptions(within(drawer).getByLabelText("Category"), "c1");
  await user.click(within(drawer).getByRole("button", { name: "Add item" }));
  await user.type(within(drawer).getByLabelText("Item 1"), "Hours for the period");
  await user.selectOptions(within(drawer).getByLabelText("Kind of item 1"), "document");
  await user.type(within(drawer).getByLabelText("Due days after start, item 1"), "2");
  await user.click(within(drawer).getByLabelText("Clients can buy it in the portal"));
  await expectNoAxeViolations(container.ownerDocument.body);
  await user.click(within(drawer).getByRole("button", { name: "Save" }));

  await waitFor(() => expect(onSaved).toHaveBeenCalled());
  const post = sent.find((s) => s.method === "POST" && s.path === "/api/v1/practice/services")!;
  expect(post.body).toMatchObject({
    practice: PRACTICE,
    name: "Payroll run",
    billing_type: "per_unit",
    unit_label: "employee",
    category: "c1",
    default_tax_code: "sales.ON.standard",
    portal_visible: true,
    price: "12.00",
    deliverables: [
      {
        key: "hours_for_the_period",
        label: "Hours for the period",
        kind: "document",
        due_offset_days: 2,
      },
    ],
  });
}, 30_000);

it("shows a server refusal on its field", async () => {
  mockApi({ refuse: true });
  const user = userEvent.setup();
  renderEditor();
  const drawer = await screen.findByRole("dialog", { name: "New service" });
  await user.type(within(drawer).getByLabelText("Name"), "Books");
  await user.type(within(drawer).getByLabelText("Price"), "100");
  await waitFor(() =>
    expect(
      within(drawer).getByRole("combobox", { name: "Tax code (sales codes in force today)" }),
    ).toHaveValue("HST ON 13 %"),
  );
  await user.click(within(drawer).getByRole("button", { name: "Save" }));
  expect(
    await within(drawer).findByText("Another service already uses the code SVC-001."),
  ).toBeVisible();
}, 30_000);

it("warns when the practice isn't GST/HST-registered", async () => {
  mockApi({ registered: false });
  renderEditor();
  expect(await screen.findByText("Not GST/HST-registered")).toBeVisible();
}, 30_000);

it("shows the price schedule with the future price and schedules / withdraws one", async () => {
  const sent = mockApi();
  const user = userEvent.setup();
  renderEditor(SERVICES[0]!);
  const drawer = await screen.findByRole("dialog", { name: "Edit Monthly bookkeeping" });
  const schedule = await within(drawer).findByText(/\$375\.00 from 2027-01-01/);
  expect(schedule.parentElement).toHaveTextContent("future price");
  expect(within(drawer).getByLabelText("Name")).toHaveValue("Monthly bookkeeping");
  await user.type(within(drawer).getByLabelText("New price"), "380");
  await user.type(within(drawer).getByLabelText("From"), "2027-07-01");
  await user.click(within(drawer).getByRole("button", { name: "Add a future price" }));
  expect(await within(drawer).findByText(/from 2027-07-01/)).toBeVisible();
  expect(sent.some((s) => s.method === "POST" && s.path.endsWith("/prices"))).toBe(true);
  await user.click(
    within(drawer).getByRole("button", { name: "Withdraw the price from 2027-07-01" }),
  );
  await waitFor(() => expect(within(drawer).queryByText(/from 2027-07-01/)).toBeNull());
}, 30_000);

it("derives unique checklist keys from labels", () => {
  const taken = new Set(["statements"]);
  expect(itemKey("Statements", taken)).toBe("statements_2");
  expect(itemKey("Relevés bancaires", taken)).toBe("releves_bancaires");
  expect(itemKey("!!!", taken)).toBe("item");
});
