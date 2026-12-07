import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, Decision } from "./api";
import { ReviewStep } from "./ReviewStep";

/**
 * T-01-T28 — Tax codes (effective-dated codes, zero-rated vs exempt), Contacts (duplicate merge
 * card, role picker), Items (tracked vs service) and Fixed assets (CCA class picker) tabs.
 */
function d(kind: Decision["kind"], key: string, suggestion: Record<string, unknown>): Decision {
  return {
    id: `${kind}-${key}`,
    kind,
    source_key: key,
    suggestion,
    reason: `Why ${key}`,
    decision: "pending",
    final: {},
    one_by_one: false,
    decided_by: null,
    decided_at: null,
  };
}

const DATA: Record<string, Decision[]> = {
  tax: [
    d("tax", "NS HST 15% (pre 1 April '25) on Sales (15%)", {
      versions: [{ code: "sales.NS.standard", version: 1, from: "2010-07-01", to: "2025-03-31" }],
      codes: {},
    }),
    d("tax", "Exempt Sales (0%)", {
      versions: [],
      codes: { sales: "sales.exempt" },
      question: "zero_rated_or_exempt",
    }),
    d("tax", "account:5515", { default: "purchase.ON.standard" }),
  ],
  contact: [
    d("contact", "duplicate:a:b", { action: "merge", survivor: "a", merged: "b" }),
    d("contact", "c1", {
      action: "create",
      values: { display_name: "Old Harbour Marina", currency: "CAD" },
      address: { province: "NS" },
      roles: ["customer"],
    }),
  ],
  item: [
    d("item", "TENT-2P", {
      name: "Two-person trail tent",
      tracked: true,
      inventory_account: "1500",
      opening_quantity: "11",
      opening_value: "1760.00",
    }),
    d("item", "FIT-SVC", { name: "Fitting service", tracked: false }),
  ],
  asset: [
    d("asset", "FA-0005", {
      name: "Executive car",
      cost: "62000.00",
      in_service: "2026-02-03",
      cca_class: "10.1",
    }),
  ],
  account: [],
  gifi: [],
};

let calls: { method: string; url: string; body: unknown }[];
beforeEach(() => {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        const method = init?.method ?? "GET";
        const body = init?.body ? JSON.parse(String(init.body)) : null;
        calls.push({ method, url, body });
        if (method === "PATCH") return { body: { updated: 1, results: [], left: [] } };
        const kind = new URL(url, "http://x").searchParams.get("kind") ?? "account";
        const results = DATA[kind] ?? [];
        return {
          body: {
            count: results.length,
            counts: {},
            offset: 0,
            limit: 200,
            next_offset: null,
            prev_offset: null,
            results,
            stats: {},
          },
        };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

const BATCH = { id: "b1", stats: { decisions: { account: {} } } } as unknown as Batch;
const patches = () => calls.filter((c) => c.method === "PATCH").map((c) => c.body);

it("tax codes: effective dates and the zero-rated or exempt question", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewStep org="acme" batch={BATCH} reload={async () => {}} />);
  await user.click(await screen.findByRole("tab", { name: "Tax codes" }));
  expect(
    await screen.findByText("sales.NS.standard · 2010-07-01 → 2025-03-31"),
  ).toBeInTheDocument();
  expect(screen.queryByText("account:5515")).not.toBeInTheDocument();
  await user.click(screen.getByRole("radio", { name: "Zero-rated (input tax credits allowed)" }));
  await waitFor(() => expect(patches()).toHaveLength(1));
  expect(patches()[0]).toEqual({
    action: "changed",
    ids: ["tax-Exempt Sales (0%)"],
    final: { versions: [], codes: { sales: "sales.zero_rated" }, question: "" },
  });
});

it("contacts: merge card and role picker", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewStep org="acme" batch={BATCH} reload={async () => {}} />);
  await user.click(await screen.findByRole("tab", { name: "Contacts" }));
  const card = await screen.findByRole("article", { name: "Possible duplicate contacts" });
  await user.click(within(card).getByRole("button", { name: "Merge" }));
  expect(screen.getByText("New contact · province NS · CAD")).toBeInTheDocument();
  await user.click(screen.getByRole("checkbox", { name: "Supplier" }));
  await waitFor(() => expect(patches()).toHaveLength(2));
  expect(patches()[0]).toEqual({ action: "accepted", ids: ["contact-duplicate:a:b"] });
  expect((patches()[1] as { final: { roles: string[] } }).final.roles).toEqual([
    "customer",
    "supplier",
  ]);
});

it("items and fixed assets: tracked vs service, CCA class picker", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewStep org="acme" batch={BATCH} reload={async () => {}} />);
  await user.click(await screen.findByRole("tab", { name: "Items" }));
  expect(await screen.findByText(/tracked on 1500 · 11 on hand worth 1760.00/)).toBeInTheDocument();
  expect(screen.getByText(/not tracked \(never affects stock\)/)).toBeInTheDocument();
  await user.click(screen.getByRole("tab", { name: "Fixed assets" }));
  const picker = await screen.findByRole("combobox", { name: "CCA class" });
  expect(picker).toHaveValue("10.1");
  await user.selectOptions(picker, "10");
  await waitFor(() => expect(patches()).toHaveLength(1));
  expect((patches()[0] as { final: { cca_class: string } }).final.cca_class).toBe("10");
});
