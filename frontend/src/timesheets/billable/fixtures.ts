/** Fixtures of the billable items picker (J-03-T08): RENO-24 time and an expense, an item in
 * another currency, and the server's dry-run lines per grouping. */
import type { BillableItem, BillableList, PlannedLine, ProjectUnbilled } from "./api";

export const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";
export const INVOICE = "5a1c0b4e-7d2f-4e8a-9b3c-1d2e3f4a5b6c";
export const RENO = {
  id: "8c2f6a7e-1b3d-4c5e-8f9a-0b1c2d3e4f5a",
  code: "RENO-24",
  name: "Kitchen renovation",
};

export function item(over: Partial<BillableItem> = {}): BillableItem {
  return {
    key: "time:11111111-1111-4111-8111-111111111111",
    kind: "time",
    date: "2026-11-23",
    project: RENO,
    task: { id: "t-demo", name: "Demolition" },
    who: "Alex Morin",
    description: "Tear-out",
    minutes: 240,
    quantity: "4.0000",
    rate: "95.00",
    cost: "380.00",
    currency: "CAD",
    source: "",
    addable: true,
    problems: [],
    ...over,
  };
}

export const ITEMS: BillableItem[] = [
  item(),
  item({
    key: "time:22222222-2222-4222-8222-222222222222",
    date: "2026-11-24",
    description: "Haul",
    minutes: 210,
    quantity: "3.5000",
    cost: "332.50",
  }),
  item({
    key: "time:33333333-3333-4333-8333-333333333333",
    task: { id: "t-cab", name: "Cabinet install" },
    who: "Jo Tremblay",
    description: "",
    minutes: 360,
    quantity: "6.0000",
    rate: "110.00",
    cost: "660.00",
    date: "2026-11-25",
  }),
  item({
    key: "bill_line:44444444-4444-4444-8444-444444444444",
    kind: "bill_line",
    task: null,
    who: "Home Depot",
    description: "Lumber",
    minutes: 0,
    quantity: "1.0000",
    rate: null,
    cost: "172.00",
    date: "2026-11-20",
    source: "B-0042",
  }),
  item({
    key: "bill_line:55555555-5555-4555-8555-555555555555",
    kind: "bill_line",
    task: null,
    who: "Cascade Tools",
    description: "",
    minutes: 0,
    rate: null,
    cost: "240.00",
    currency: "USD",
    addable: false,
    problems: [
      {
        code: "billable.currency_mismatch",
        message: "In USD: it can't go on a CAD invoice — invoice it in USD.",
      },
    ],
  }),
];

export function list(items: BillableItem[] = ITEMS): BillableList {
  return {
    invoice: {
      id: INVOICE,
      number: "",
      status: "draft",
      editable: true,
      currency: "CAD",
      customer: { id: "c-birch", name: "Birchwood Homes" },
    },
    items,
    totals: { count: items.filter((i) => i.addable).length, minutes: 0, amount: "0.00" },
    billed: [],
  };
}

/** The server's grouping: per task (time) and one line per project for expenses (mark-up %). */
export function planByTask(keys: string[], markup: number): PlannedLine[] {
  const chosen = ITEMS.filter((i) => keys.includes(i.key));
  const lines: PlannedLine[] = [];
  const time = new Map<string, typeof chosen>();
  for (const i of chosen.filter((c) => c.kind === "time")) {
    const k = i.task?.id ?? "";
    time.set(k, [...(time.get(k) ?? []), i]);
  }
  for (const group of time.values()) {
    const minutes = group.reduce((n, i) => n + i.minutes, 0);
    const rate = Number(group[0]!.rate);
    lines.push({
      description: `RENO-24 · ${group[0]!.task?.name ?? ""}`,
      quantity: (minutes / 60).toFixed(4),
      unit_price: rate.toFixed(4),
      amount: ((minutes / 60) * rate).toFixed(2),
      project: RENO,
      kind: "time",
      items: group.map((i) => i.key),
    });
  }
  const expenses = chosen.filter((c) => c.kind !== "time");
  if (expenses.length) {
    const total = expenses.reduce(
      (n, i) => n + Math.round(Number(i.cost) * (100 + markup)) / 100,
      0,
    );
    lines.push({
      description: "RENO-24 — expenses",
      quantity: "1.0000",
      unit_price: total.toFixed(4),
      amount: total.toFixed(2),
      project: RENO,
      kind: "expenses",
      items: expenses.map((i) => i.key),
    });
  }
  return lines;
}

export function unbilled(over: Partial<ProjectUnbilled> = {}): ProjectUnbilled {
  return {
    project: RENO,
    customer: { id: "c-birch", name: "Birchwood Homes" },
    currency: "CAD",
    time: { count: 3, minutes: 810, amount: "1372.50" },
    expenses: { count: 1, amounts: [{ currency: "CAD", amount: "172.00" }] },
    ...over,
  };
}
