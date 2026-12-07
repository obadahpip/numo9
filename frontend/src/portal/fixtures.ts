/** Fixtures of the client portal tests (O-05): Maple & Pine Supply Co., owner Ana Ruiz. */
import { vi } from "vitest";

import type { FeedItem, PortalHome, PortalOrganisation, PortalSession } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const BIRCH = "0b1c2d3e-4f50-4617-8899-aabbccddeeff";

export const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

export function session(overrides: Partial<PortalSession> = {}): PortalSession {
  return {
    organisation: {
      id: ORG,
      name: "Maple & Pine Supply Co.",
      status: "active",
      time_zone: "America/Toronto",
      locale: "en-ca",
    },
    person: { id: "p1", name: "Ana Ruiz", role: "owner", role_label: "Owner" },
    practices: [{ id: "lk", name: "Lakeview CPA" }],
    state: {
      mode: "full",
      reason: "active",
      since: null,
      package: "essentials",
      package_name: "Essentials",
      status: "active",
      trial_ends_at: null,
      trial_days_left: null,
      grace_until: null,
    },
    view_as: null,
    ...overrides,
  };
}

export const ORGS: PortalOrganisation[] = [
  { id: BIRCH, name: "Birch Dental", status: "active", role: "admin", role_label: "Admin" },
  {
    id: ORG,
    name: "Maple & Pine Supply Co.",
    status: "active",
    role: "owner",
    role_label: "Owner",
  },
];

/** Answer `fetch` from a `"METHOD url" → () => Response` map; anything else is a 500. */
export function mockFetch(answers: Record<string, () => Response>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    if (url.includes("/auth/csrf")) return json({ csrfToken: "tok" });
    const method = (init?.method ?? "GET").toUpperCase();
    const answer = answers[`${method} ${url}`] ?? answers[`${method} ${url.split("?")[0]}`];
    return answer ? answer() : json({ detail: "unexpected " + method + " " + url }, 500);
  });
}

export function feedItem(overrides: Partial<FeedItem> = {}): FeedItem {
  return {
    kind: "signature",
    source: "signatures",
    id: "l1",
    title: "Sign the engagement letter: Year-end 2026",
    subtitle: "Lakeview CPA · version 1",
    action: "sign",
    href: `/portal/${ORG}/documents/sign/l1`,
    priority: 10,
    amount: null,
    due_date: null,
    overdue: false,
    can_act: true,
    blocked: null,
    ...overrides,
  };
}

export function home(overrides: Partial<PortalHome> = {}): PortalHome {
  return {
    as_of: "2026-07-20",
    feed: {
      items: [
        feedItem(),
        feedItem({
          kind: "approval",
          source: "tax_payments",
          id: "t1",
          title: "Approve the tax payment: GST/HST Q2",
          subtitle: "Started by Dana Buyer",
          action: "approve",
          href: `/portal/${ORG}/approvals?kind=tax_payment`,
          priority: 20,
          amount: "4210.00",
          due_date: "2026-07-31",
        }),
        feedItem({
          kind: "invoices",
          source: "bills_due",
          id: "bills_due",
          title: "2 bills to pay",
          subtitle: "1 overdue · the rest due within 7 days",
          action: "pay",
          href: `/o/${ORG}/purchases/bills?tab=awaiting_payment`,
          priority: 40,
          amount: "650.00",
          due_date: "2026-07-18",
          overdue: true,
          can_act: false,
          blocked: "permission",
        }),
      ],
      count: 3,
      actionable: 2,
    },
    kpis: [
      { key: "cash", state: "available", amount: "48210.33", href: "/r" },
      { key: "owed_to_you", state: "available", amount: "12904.00", overdue: "904.00" },
      { key: "to_pay", state: "forbidden" },
      {
        key: "next_deadline",
        state: "available",
        deadline: {
          id: "d1",
          type: "gst_hst_return",
          label: "GST/HST return",
          due_date: "2026-07-31",
          status: "upcoming",
          amount: null,
        },
      },
    ],
    calendar: {
      month: "2026-07",
      range: { from: "2026-06-29", to: "2026-08-02" },
      items: [],
      next: [],
    },
    counts: { approvals: 1 },
    ...overrides,
  };
}
