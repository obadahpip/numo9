import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import type { Batch, ImportException } from "./api";
import { ImportExceptions } from "./ImportExceptions";

/** T-01-T47 — exceptions after the import, by severity, with a draft correcting journal. */
const ITEMS: ImportException[] = [
  {
    key: "local:XERO_IMPORT_NEGATIVE_CASH:1000",
    rule: "XERO_IMPORT_NEGATIVE_CASH",
    rule_name: "Imported cash account below zero",
    severity: "critical",
    subject: "1000 · Petty Cash",
    amount: "-994.17",
    explanation: "1000 · Petty Cash is -994.17 after the import.",
    can_fix: true,
  },
  {
    key: "finding:f2",
    rule: "MISSING_BN",
    rule_name: "No Business Number",
    severity: "warning",
    subject: "Refined Interiors Inc.",
    amount: null,
    explanation: "The organisation has no Business Number.",
    can_fix: false,
  },
];

let posted: string[];
beforeEach(() => {
  posted = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.endsWith("/exceptions/fix")) {
          posted.push(String(init?.body));
          return { status: 201, body: { journal: "j1", status: "draft" } };
        }
        return { body: { checked_at: "2026-12-07T10:00:00Z", items: ITEMS } };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("lists the exceptions most severe first and drafts the correcting journal", async () => {
  const user = userEvent.setup();
  renderWithIntl(<ImportExceptions org="acme" batch={{ id: "b1" } as unknown as Batch} />);
  const items = await screen.findAllByRole("listitem");
  expect(within(items[0]!).getByText("Critical")).toBeInTheDocument();
  expect(within(items[1]!).getByText("Warning")).toBeInTheDocument();
  expect(within(items[1]!).queryByRole("button")).toBeNull();
  await user.click(
    within(items[0]!).getByRole("button", { name: "Create draft correcting journal" }),
  );
  expect(await within(items[0]!).findByRole("status")).toHaveTextContent(
    "Draft journal created: review and post it in Journals.",
  );
  expect(posted[0]).toContain("local:XERO_IMPORT_NEGATIVE_CASH:1000");
});
