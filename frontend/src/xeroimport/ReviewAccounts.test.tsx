import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Decision } from "./api";
import { ReviewAccounts } from "./ReviewAccounts";

/**
 * T-01-T27 — Accounts tab: retype / renumber / split / GIFI chips each described by its reason,
 * Accept / Change / Skip, bulk accept of the GIFI group and of the safe account mappings (the
 * server leaves retypes for one by one), keyboard-only review (↑ / ↓, Enter, E, S, /, Shift+A).
 */
function decision(key: string, overrides: Partial<Decision> = {}): Decision {
  return {
    id: `d-${key}`,
    kind: "account",
    source_key: key,
    suggestion: { name: `Account ${key}`, code: key, subtype: "current_asset", proposals: [] },
    reason: `Reason ${key}`,
    decision: "pending",
    final: {},
    one_by_one: false,
    decided_by: null,
    decided_at: null,
    ...overrides,
  };
}

const ACCOUNTS = [
  decision("1000"),
  decision("1500", {
    one_by_one: true,
    suggestion: {
      name: "Inventory",
      code: "1500",
      subtype: "inventory",
      proposals: [
        {
          kind: "retype",
          from: "current_asset",
          to: "inventory",
          reason: "Named Inventory but typed Current Asset.",
        },
      ],
    },
  }),
  decision("820", {
    one_by_one: true,
    suggestion: {
      name: "Sales Tax",
      code: "2100",
      subtype: "sales_tax_control",
      proposals: [
        { kind: "renumber", from: "820", to: "2100", reason: "A 3-digit Xero system code." },
      ],
    },
  }),
  decision("820:split", {
    one_by_one: true,
    suggestion: { split: true },
    reason: "Xero keeps all sales taxes in 820.",
  }),
];
const GIFI = [
  decision("1000", {
    id: "g-1000",
    kind: "gifi",
    suggestion: { gifi: "1001", confidence: 0.97 },
    reason: "Closest template account: Petty cash.",
  }),
];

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
        if (method === "PATCH") {
          const change = body as { kind?: string };
          return {
            body: {
              updated: change.kind === "account" ? 1 : 1,
              results: [],
              left: change.kind === "account" ? ACCOUNTS.slice(1) : [],
            },
          };
        }
        const results = url.includes("kind=gifi") ? GIFI : ACCOUNTS;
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

const patches = () => calls.filter((c) => c.method === "PATCH").map((c) => c.body);

it("chips carry their reasons; accept, change and skip a row", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewAccounts org="acme" batchId="b1" />);
  const retype = await screen.findByRole("button", { name: "Retype → inventory" });
  expect(retype).toHaveAccessibleDescription("Named Inventory but typed Current Asset.");
  expect(screen.getByRole("button", { name: "Renumber → 2100" })).toHaveAccessibleDescription(
    "A 3-digit Xero system code.",
  );
  expect(screen.getByRole("button", { name: "Split into 5 tax accounts" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "GIFI 1001 · 97 %" })).toHaveAccessibleDescription(
    "Closest template account: Petty cash.",
  );
  const row = screen.getByRole("row", { name: "Account 1500 Inventory" });
  await user.click(within(row).getByRole("button", { name: "Accept" }));
  await user.click(within(row).getByRole("button", { name: "Change" }));
  await user.clear(within(row).getByLabelText("Code"));
  await user.type(within(row).getByLabelText("Code"), "1210");
  await user.click(within(row).getByRole("button", { name: "Save" }));
  await user.click(
    within(screen.getByRole("row", { name: "Account 1000 Account 1000" })).getByRole("button", {
      name: "Skip",
    }),
  );
  await waitFor(() => expect(patches()).toHaveLength(3));
  expect(patches()).toEqual([
    { action: "accepted", ids: ["d-1500"] },
    { action: "changed", ids: ["d-1500"], final: { code: "1210", subtype: "inventory" } },
    { action: "skipped", ids: ["d-1000"] },
  ]);
});

it("bulk accepts per group; retypes left for one by one", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewAccounts org="acme" batchId="b1" />);
  await user.click(await screen.findByRole("button", { name: "Accept all GIFI suggestions" }));
  expect(await screen.findByText("1 decision saved.")).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Accept all safe account mappings" }));
  expect(
    await screen.findByText("1 decision saved; 3 need your review one by one."),
  ).toBeInTheDocument();
  expect(patches()).toEqual([
    { action: "accepted", kind: "gifi", all_pending: true },
    { action: "accepted", kind: "account", all_pending: true },
  ]);
});

it("keyboard-only review", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ReviewAccounts org="acme" batchId="b1" />);
  const first = await screen.findByRole("row", { name: "Account 1000 Account 1000" });
  first.focus();
  await user.keyboard("{ArrowDown}");
  expect(screen.getByRole("row", { name: "Account 1500 Inventory" })).toHaveFocus();
  await user.keyboard("{Enter}");
  await user.keyboard("{ArrowDown}");
  await user.keyboard("s");
  await user.keyboard("{Shift>}A{/Shift}");
  await waitFor(() => expect(patches()).toHaveLength(3));
  expect(patches()).toEqual([
    { action: "accepted", ids: ["d-1500"] },
    { action: "skipped", ids: ["d-820"] },
    { action: "accepted", kind: "gifi", all_pending: true },
  ]);
  await user.keyboard("/");
  expect(screen.getByLabelText("Search accounts")).toHaveFocus();
});
