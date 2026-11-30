import type { Project, ProjectFigures, ProjectLines, ProjectPnl } from "./api";

/** Sample projects for the J-01 screens' tests (the backend P&L fixture, November 2026). */
export const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";
export const RENO = "44444444-0000-4000-8000-000000000001";
export const FIT = "44444444-0000-4000-8000-000000000002";
export const DECK = "44444444-0000-4000-8000-000000000003";

export const figures = (over: Partial<ProjectFigures> = {}): ProjectFigures => ({
  revenue: "4250.00",
  direct_cost: "1275.00",
  time_cost: "0.00",
  cost: "1275.00",
  margin: "2975.00",
  margin_pct: "70.0",
  health: "good",
  ...over,
});

export const reno = (over: Partial<Project> = {}): Project => ({
  id: RENO,
  code: "RENO-24",
  name: "Kitchen renovation",
  description: "",
  customer: { id: "c1", name: "Birchwood Homes" },
  status: "active",
  status_label: "Active",
  start_date: "2026-11-02",
  end_date: "2027-01-29",
  budget_revenue: "18400.00",
  budget_cost: "13800.00",
  target_margin_pct: "25.00",
  url: `/o/${ORG}/projects/${RENO}`,
  updated_at: "2026-11-30T10:00:00Z",
  actual: figures(),
  tasks: [
    {
      id: "t1",
      name: "Demolition",
      estimate_hours: "16.00",
      rate: "65.0000",
      estimate_value: "1040.00",
      position: 0,
    },
  ],
  ...over,
});

export const fit = reno({
  id: FIT,
  code: "FIT-07",
  name: "Store fit-out",
  customer: null,
  target_margin_pct: "30.00",
  actual: figures({
    revenue: "1000.00",
    direct_cost: "800.00",
    cost: "800.00",
    margin: "200.00",
    margin_pct: "20.0",
    health: "warning",
  }),
});

export const deck = reno({
  id: DECK,
  code: "DECK-03",
  name: "Backyard deck",
  actual: figures({
    revenue: "9800.00",
    direct_cost: "10410.00",
    cost: "10410.00",
    margin: "-610.00",
    margin_pct: "-6.2",
    health: "danger",
  }),
});

export const novemberPnl: ProjectPnl = {
  project: { id: RENO, code: "RENO-24" },
  from: "2026-11-01",
  to: "2026-11-30",
  pnl: figures({
    revenue: "3750.00",
    direct_cost: "1200.00",
    cost: "1200.00",
    margin: "2550.00",
    margin_pct: "68.0",
  }),
  life: figures(),
  budget: {
    revenue: "18400.00",
    cost: "13800.00",
    margin: "4600.00",
    remaining_cost: "12525.00",
    remaining_revenue: "14150.00",
  },
  target_margin_pct: "25.00",
  time_cost_available: false,
};

export const costLines: ProjectLines = {
  kind: "cost",
  total: "1200.00",
  count: 3,
  page: 1,
  pages: 1,
  page_size: 50,
  lines: [
    {
      date: "2026-11-04",
      journal: "JE-0003",
      narration: "Bill B-0311",
      description: "",
      account: { code: "5100", name: "Job materials" },
      contact: "Northwood Timber",
      amount: "1200.00",
      source: { type: "purchases.bill", url: "/o/x/purchases/bills/b1", journal_url: "/j" },
    },
    {
      date: "2026-11-12",
      journal: "JE-0005",
      narration: "Wrong",
      description: "",
      account: { code: "5100", name: "Job materials" },
      contact: "",
      amount: "300.00",
      source: {
        type: "ledger.journalentry",
        url: "/o/x/accounting/journals/j5",
        journal_url: "/j",
      },
    },
    {
      date: "2026-11-13",
      journal: "JE-0006",
      narration: "Reversal of JE-0005",
      description: "",
      account: { code: "5100", name: "Job materials" },
      contact: "",
      amount: "-300.00",
      source: {
        type: "ledger.journalentry",
        url: "/o/x/accounting/journals/j6",
        journal_url: "/j",
      },
    },
  ],
};
