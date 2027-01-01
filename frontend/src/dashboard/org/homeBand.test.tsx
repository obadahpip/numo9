import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import type { ApiResult } from "@/auth/client";
import { renderWithIntl, testFormatMessage } from "@/test/intl";
import { expectNoAxeViolations } from "../../../../packages/ui/src/test/axe";

import { daysBetween, isoToday, type HomeSources } from "./homeSources";
import { HORIZON_DAYS, NextNinety, readTickets } from "./NextNinety";
import { ProductNotes, shortDay } from "./ProductNotes";

/**
 * Z-03 — the organisation home: the five product notes and the tickets of the next 90 days. Every
 * source answers on its own: one that is refused or fails never empties the others.
 */
const TODAY = "2027-01-10";

const ok = <T,>(body: T) => Promise.resolve({ status: 200, body } as unknown as ApiResult<T>);
const refused = (status: number, body: unknown = {}) =>
  Promise.resolve({ status, body } as unknown as ApiResult<never>);

const invoice = (id: string, due: string, amount: string) => ({
  kind: "invoice",
  id,
  number: id,
  number_display: id,
  customer: { id: `c-${id}`, name: `Customer ${id}` },
  due_date: due,
  amount_due: amount,
  url: `/o/acme/sales/invoices/${id}`,
});

function sources(over: Partial<Record<keyof HomeSources, () => unknown>> = {}): HomeSources {
  return {
    owed: () => ok({ total: "11640.00", overdue_count: 1, open_count: 2 }),
    taxesDue: () => ok({ items: [], amount: "0.00" }),
    deadlines: () =>
      ok({
        items: [
          {
            kind: "gst_hst",
            label: "GST/HST",
            period_start: "2026-10-01",
            period_end: "2026-12-31",
            due_date: "2027-01-31",
            days: 21,
            status: "open",
            href: "/o/acme/tax/returns/r1",
          },
          {
            kind: "gst_hst",
            label: "GST/HST",
            period_start: "2027-01-01",
            period_end: "2027-03-31",
            due_date: "2027-04-30",
            days: 110,
            status: "open",
            href: "/o/acme/tax/returns/r2",
          },
        ],
      }),
    lateInvoices: () => ok({ results: [invoice("101", "2026-12-20", "8588.00")] }),
    openInvoices: () =>
      ok({
        results: [invoice("101", "2026-12-20", "8588.00"), invoice("104", "2027-01-22", "3051.00")],
      }),
    openBills: () =>
      ok({
        results: [
          {
            id: "b1",
            number: "BILL-0003",
            supplier_invoice_no: "THS-551207",
            supplier: { id: "s1", name: "Toronto Hydro" },
            due_date: "2027-01-17",
            amount_due: "723.20",
            url: "/o/acme/purchases/bills/b1",
          },
        ],
      }),
    schedules: () =>
      ok({
        results: [
          {
            id: "p1",
            name: "Bi-weekly staff",
            active: true,
            archived: false,
            employees: 2,
            upcoming: ["2027-01-22", "2027-02-05", "2027-02-19", "2027-03-05", "2027-03-19"].map(
              (pay_date) => ({ start: "2027-01-03", end: "2027-01-16", pay_date }),
            ),
          },
        ],
      }),
    remittances: () => refused(403),
    lowStock: () => refused(500),
    loans: () => refused(402, { code: "entitlements.feature_required" }),
    ...over,
  } as unknown as HomeSources;
}

beforeEach(() => void vi.useFakeTimers({ toFake: ["Date"], now: new Date(`${TODAY}T15:00:00Z`) }));
afterEach(() => vi.useRealTimers());

describe("days", () => {
  it("counts calendar days and names a day in both languages", () => {
    expect(isoToday(new Date(2027, 0, 5))).toBe("2027-01-05");
    expect(daysBetween("2026-12-20", TODAY)).toBe(21);
    expect(daysBetween(TODAY, "2027-01-10")).toBe(0);
    expect(shortDay("2027-01-08", "en-CA")).toMatch(/^8 Jan\.?$/);
    expect(shortDay("2027-01-08", "fr-CA")).toMatch(/^8 janv\.?$/);
  });
});

describe("readTickets", () => {
  it("keeps what falls in the next 90 days, soonest first, at most four of a kind", async () => {
    const tickets = await readTickets("acme", sources(), testFormatMessage(), "en-CA", TODAY);
    expect(HORIZON_DAYS).toBe(90);
    expect(tickets.map((t) => [t.date, t.title, t.tone])).toEqual([
      ["2027-01-17", "Pay Toronto Hydro", "green"],
      ["2027-01-22", "Pay day", "blue"],
      ["2027-01-22", "Customer 104 pays", "green"],
      ["2027-01-31", "GST/HST return", "violet"],
      ["2027-02-05", "Pay day", "blue"],
      ["2027-02-19", "Pay day", "blue"],
      ["2027-03-05", "Pay day", "blue"],
    ]);
    expect(tickets[0]).toMatchObject({
      amount: "$723.20",
      body: "Bill THS-551207 is due.",
      href: "/o/acme/purchases/bills/b1",
      action: "Open the bill",
    });
  });

  it("leaves out a source that is refused, fails or throws, and keeps the others", async () => {
    const broken = sources({
      deadlines: () => Promise.reject(new Error("offline")),
      schedules: () => refused(403),
      openBills: () => ok(null),
    });
    const tickets = await readTickets("acme", broken, testFormatMessage(), "en-CA", TODAY);
    expect(tickets.map((t) => t.title)).toEqual(["Customer 104 pays"]);
  });
});

describe("NextNinety", () => {
  it("opens a ticket where it is, and Esc closes it", async () => {
    const user = userEvent.setup();
    const { container } = renderWithIntl(<NextNinety org="acme" sources={sources()} />);
    const ticket = await screen.findByRole("button", { name: /Pay Toronto Hydro/ });
    expect(ticket).toHaveAttribute("aria-expanded", "false");
    await user.click(ticket);
    expect(ticket).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("link", { name: "Open the bill" })).toHaveAttribute(
      "href",
      "/o/acme/purchases/bills/b1",
    );
    await user.keyboard("{Escape}");
    expect(ticket).toHaveAttribute("aria-expanded", "false");
    expect(screen.getByRole("button", { name: "Later" })).toBeVisible();
    await expectNoAxeViolations(container);
  });

  it("says so when nothing is due", async () => {
    const nothing = () => ok({ results: [], items: [], remittances: [] });
    renderWithIntl(
      <NextNinety
        org="acme"
        sources={sources({
          deadlines: nothing,
          schedules: nothing,
          openBills: nothing,
          openInvoices: nothing,
        })}
      />,
    );
    expect(await screen.findByText("Nothing is due in the next 90 days.")).toBeVisible();
  });
});

describe("ProductNotes", () => {
  it("shows each product's figure, its rows when open, and the products it can't show", async () => {
    const user = userEvent.setup();
    const { container } = renderWithIntl(<ProductNotes org="acme" sources={sources()} />);
    const strip = await screen.findByRole("region", { name: "Your five products" });
    const accounting = within(strip).getByRole("button", { name: "Accounting" });
    expect(accounting).toHaveAttribute("aria-expanded", "true");
    await waitFor(() => expect(strip).toHaveTextContent("$11,640.00"));
    const row = await within(strip).findByRole("link", { name: /Customer 101/ });
    expect(row).toHaveTextContent("21 days late");
    expect(row).toHaveAttribute("href", "/o/acme/sales/invoices/101");

    const payroll = within(strip).getByRole("button", { name: "Payroll" });
    await waitFor(() => expect(payroll).toHaveAccessibleDescription(/22 Jan.*2 people/));
    await user.click(payroll);
    expect(accounting).toHaveAttribute("aria-expanded", "false");
    expect(payroll).toHaveAttribute("aria-expanded", "true");

    // Finance is not in the package; stock didn't load: each says so on its own note.
    await waitFor(() =>
      expect(within(strip).getByRole("button", { name: "Finance" })).toHaveAccessibleDescription(
        "Not in your package",
      ),
    );
    expect(within(strip).getByRole("button", { name: "Inventory" })).toHaveAccessibleDescription(
      /Not loaded/,
    );
    await expectNoAxeViolations(container);
  });
});
