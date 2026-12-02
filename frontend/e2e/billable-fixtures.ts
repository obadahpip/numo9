import type { Page } from "@playwright/test";

import { CUSTOMER, INVOICE, ORG, REVENUE, savedInvoice } from "./invoices-fixtures";

/**
 * A small stateful server for the J-03 suites (time & expense to invoice) on mocked routes: the
 * time entries (submitted → approved → billed), the billable items of an invoice (only approved
 * billable time on no invoice), the pull (per entry or per task, the running total = the lines
 * added) and the release of a removed line's entries. The rules themselves are tested on the
 * real API in backend/tests/test_billable_*.
 */
export { CUSTOMER, INVOICE, ORG };
export const SECOND = "2b2b2b2b-0000-4000-8000-000000000002";
export const RENO = {
  id: "44444444-0000-4000-8000-000000000001",
  code: "RENO-24",
  name: "Kitchen renovation",
};
const DEMO = { id: "55555555-0000-4000-8000-000000000001", name: "Demolition" };
const CAB = { id: "55555555-0000-4000-8000-000000000002", name: "Cabinet install" };
const ALEX = { id: "66666666-0000-4000-8000-000000000001", name: "Alex Morin" };
const JO = { id: "66666666-0000-4000-8000-000000000002", name: "Jo Tremblay" };

export interface Entry {
  id: string;
  user: { id: string; name: string };
  task: { id: string; name: string };
  date: string;
  minutes: number;
  rate: string;
  status: "submitted" | "approved" | "billed";
  /** The billed line's key, while billed. */
  key: string | null;
}

export interface BillingState {
  entries: Entry[];
  /** Lines of each invoice id (the grid's rows, with billable_key on billed ones). */
  lines: Record<string, Record<string, unknown>[]>;
  pulls: Record<string, unknown>[];
}

export function entries(): Entry[] {
  return [
    {
      id: "77777777-0000-4000-8000-000000000001",
      user: ALEX,
      task: DEMO,
      date: "2026-11-23",
      minutes: 450,
      rate: "95.00",
      status: "submitted",
      key: null,
    },
    {
      id: "77777777-0000-4000-8000-000000000002",
      user: JO,
      task: CAB,
      date: "2026-11-25",
      minutes: 360,
      rate: "110.00",
      status: "submitted",
      key: null,
    },
  ];
}

const money = (n: number) => (Math.round(n * 100) / 100).toFixed(2);
const cost = (e: Entry) => (e.minutes / 60) * Number(e.rate);

export function timeRow(e: Entry) {
  return {
    id: e.id,
    user: e.user,
    project: RENO,
    task: e.task,
    date: e.date,
    minutes: e.minutes,
    duration: `${Math.floor(e.minutes / 60)}:${String(e.minutes % 60).padStart(2, "0")}`,
    billable: true,
    notes: "",
    rate: e.rate,
    cost_rate: "40.00",
    rate_source: "task",
    amount: money(cost(e)),
    cost: "0.00",
    status: e.status,
    status_label: e.status,
    running: false,
    timer_started_at: null,
    rejection_reason: "",
    submitted_at: null,
    decided_by: null,
    decided_at: null,
    can_edit: false,
    can_approve: e.status === "submitted",
    blocked: e.status === "submitted" ? null : "status",
    billed_on: null,
  };
}

function item(e: Entry) {
  return {
    key: `time:${e.id}`,
    kind: "time",
    date: e.date,
    project: RENO,
    task: e.task,
    who: e.user.name,
    description: "",
    minutes: e.minutes,
    quantity: (e.minutes / 60).toFixed(4),
    rate: e.rate,
    cost: money(cost(e)),
    currency: "CAD",
    source: "",
    addable: true,
    problems: [],
  };
}

function plan(chosen: Entry[]) {
  // One line per entry (the picker's default) or per task: one rate per task here, so the same.
  return chosen.map((e) => ({
    description: `RENO-24 · ${e.task.name} — ${e.user.name}, ${e.date}`,
    quantity: (e.minutes / 60).toFixed(4),
    unit_price: `${e.rate}00`,
    amount: money(cost(e)),
    project: RENO,
    kind: "time",
    items: [`time:${e.id}`],
  }));
}

export function invoiceWith(id: string, lines: Record<string, unknown>[], over = {}) {
  const subtotal = lines.reduce((n, l) => n + Number(l.net), 0);
  return savedInvoice({
    id,
    url: `/o/${ORG}/sales/invoices/${id}`,
    lines,
    subtotal: money(subtotal),
    total: money(subtotal),
    amount_due: money(subtotal),
    ...over,
  });
}

export function typedLine() {
  return savedInvoice().lines[0] as Record<string, unknown> & { id: string };
}

/** Route the time entries, the billable items and the project's unbilled figures. */
export async function mockBilling(page: Page, state: BillingState) {
  await page.route(`**/api/v1/o/${ORG}/timer`, (r) => r.fulfill({ json: { timer: null } }));
  await page.route(`**/api/v1/o/${ORG}/time-entries?*`, (r) => {
    const status = new URL(r.request().url()).searchParams.get("status");
    const rows = state.entries.filter((e) => !status || e.status === status).map(timeRow);
    const counts = { draft: 0, submitted: 0, approved: 0, rejected: 0, billed: 0 };
    for (const e of state.entries) counts[e.status] += 1;
    return r.fulfill({
      json: {
        count: rows.length,
        page: 1,
        pages: 1,
        page_size: 50,
        counts,
        totals: { minutes: 0, billable_minutes: 0, amount: "0.00", cost: "0.00" },
        can_view_all: true,
        can_approve: true,
        can_manage: false,
        results: rows,
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/time-entries/approve`, (r) => {
    const ids = (r.request().postDataJSON() as { ids: string[] }).ids;
    for (const e of state.entries) if (ids.includes(e.id)) e.status = "approved";
    const done = state.entries.filter((e) => ids.includes(e.id)).map(timeRow);
    return r.fulfill({ json: { approved: done.length, minutes: 0, entries: done, skipped: [] } });
  });
  await page.route(`**/api/v1/o/${ORG}/invoices/*/billable-items*`, (r) => {
    const id = new URL(r.request().url()).pathname.split("/").at(-2)!;
    const open = state.entries.filter((e) => e.status === "approved");
    if (r.request().method() === "GET") {
      return r.fulfill({
        json: {
          invoice: {
            id,
            number: "",
            status: "draft",
            editable: true,
            currency: "CAD",
            customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
          },
          items: open.map(item),
          totals: { count: open.length, minutes: 0, amount: "0.00" },
          billed: [],
        },
      });
    }
    const body = r.request().postDataJSON() as { items: string[]; dry_run?: boolean };
    state.pulls.push(body);
    const chosen = state.entries.filter((e) => body.items.includes(`time:${e.id}`));
    if (chosen.some((e) => e.status !== "approved")) {
      return r.fulfill({
        status: 409,
        json: { code: "billable.already_billed", detail: "Already billed", params: { items: [] } },
      });
    }
    const lines = plan(chosen);
    const total = money(lines.reduce((n, l) => n + Number(l.amount), 0));
    if (body.dry_run) return r.fulfill({ json: { lines, total } });
    const added = lines.map((line, n) => {
      const key = `9a9a9a9a-0000-4000-8000-${String(Date.now() + n).slice(-12)}`;
      const entry = chosen[n]!;
      entry.status = "billed";
      entry.key = key;
      return {
        ...typedLine(),
        id: `billed-${entry.id.slice(-4)}`,
        position: (state.lines[id] ?? []).length + n,
        description: line.description,
        quantity: line.quantity,
        unit_price: line.unit_price,
        net: line.amount,
        amount: line.amount,
        account: { id: REVENUE, code: "4000", name: "Sales" },
        project: RENO,
        billable_key: key,
      };
    });
    state.lines[id] = [...(state.lines[id] ?? [typedLine()]), ...added];
    return r.fulfill({
      status: 201,
      json: { lines, total, invoice: invoiceWith(id, state.lines[id]!) },
    });
  });
}

/** What the server does when an invoice's lines are saved: a billed key missing from the lines
 * releases its entries back to Approved (J-03-T06). */
export function release(state: BillingState, id: string, sent: { billable_key?: string }[]) {
  const kept = new Set(sent.map((l) => l.billable_key).filter(Boolean));
  for (const e of state.entries) {
    if (e.status === "billed" && e.key && !kept.has(e.key)) {
      e.status = "approved";
      e.key = null;
    }
  }
  state.lines[id] = (state.lines[id] ?? []).filter(
    (l) => !l.billable_key || kept.has(String(l.billable_key)),
  );
}
