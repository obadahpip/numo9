import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { serveJson } from "@/banking/fixtures";
import { renderWithIntl } from "@/test/intl";

import { AccountDrawer } from "./AccountDrawer";
import type { Account } from "./api";

/** J-01-T04 — the account's "Every line needs a project" rule is shown and saved. */
const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";

const ACCOUNT: Account = {
  id: "5b1f8a6e-1d2c-4f3a-9b8e-7c6d5e4f3a21",
  code: "5100",
  name: "Job materials",
  description: "",
  type: "expense",
  type_label: "Expense",
  subtype: "expense",
  subtype_label: "Expense",
  parent: null,
  depth: 1,
  has_children: false,
  system_role: "",
  system_role_label: "",
  is_bank: false,
  gifi: null,
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  require_project: false,
  default_tax_key: "",
  status: "active",
  archived_at: null,
  balance: { accounting: "0.00", tax: "0.00" },
} as Account;

describe("AccountDrawer — require a project (J-01-T04)", () => {
  it("sends require_project when the rule is ticked", async () => {
    const sent: Record<string, unknown>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url, init) => {
          if (init?.method === "PATCH") {
            const body = JSON.parse(String(init.body)) as Record<string, unknown>;
            sent.push(body);
            return { body: { ...ACCOUNT, ...body } };
          }
          return { body: { results: [] } };
        }),
      ),
    );
    const onChange = vi.fn();
    renderWithIntl(
      <AccountDrawer org={ORG} account={ACCOUNT} onClose={() => undefined} onChange={onChange} />,
    );
    const rule = screen.getByRole("checkbox", { name: "Every line needs a project" });
    expect(rule).not.toBeChecked();
    await userEvent.click(rule);
    await userEvent.click(screen.getByRole("button", { name: "Save account" }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toMatchObject({ require_project: true });
    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith(expect.objectContaining({ require_project: true })),
    );
  });
});

describe("AccountDrawer — record history (A-04-T10)", () => {
  it("History opens the account's record history drawer", async () => {
    const asked: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(
        serveJson((url) => {
          asked.push(url);
          if (url.includes("/audit/records/")) {
            return {
              body: {
                record: { type: "ledger.Account", type_label: "Account", id: ACCOUNT.id },
                results: [],
                next: null,
                viewer: { locale: "en-ca", time_format: "24h", time_zone: "America/Toronto" },
              },
            };
          }
          return { body: { results: [] } };
        }),
      ),
    );
    renderWithIntl(
      <AccountDrawer
        org={ORG}
        account={ACCOUNT}
        onClose={() => undefined}
        onChange={() => undefined}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "History" }));
    expect(
      await screen.findByRole("dialog", { name: "History of 5100 Job materials" }),
    ).toBeVisible();
    await waitFor(() =>
      expect(asked.some((u) => u.includes(`/audit/records/ledger.Account/${ACCOUNT.id}`))).toBe(
        true,
      ),
    );
  });
});
