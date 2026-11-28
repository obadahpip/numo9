import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { BankAccountDetail } from "./BankAccountDetail";
import { ACCOUNTS, bankAccount, ORG, serveJson } from "./fixtures";
import { TransfersList } from "./TransfersList";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

/**
 * F-06-T08 — a transfer is visible on **both** accounts' pages (money out on the from-account,
 * money in on the to-account); on an account page, Transfer money and Alt+T open the dialog with
 * that account as From, and the lists are read again once it is saved. (Playwright half:
 * e2e/banking-transfer-lists.spec.ts.)
 */
const [CHEQUING, , PETTY] = ACCOUNTS as [
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
];

const TRANSFER = {
  id: "t1",
  from_account: { id: CHEQUING.id, name: "TD Business Chequing", type: "chequing" },
  to_account: { id: PETTY.id, name: "Petty Cash", type: "cash" },
  date: "2026-06-15",
  amount: "1000.00",
  currency: "CAD",
  reference: "Float",
  status: "posted",
  voided_at: null,
  journal: { id: "j1", number: 12 },
  override: null,
};

let transfers: unknown[] = [TRANSFER];
let listed: string[] = [];
let posted: Record<string, unknown>[] = [];

beforeEach(() => {
  transfers = [TRANSFER];
  listed = [];
  posted = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/bank-transfers?")) {
          listed.push(url);
          return { body: { results: transfers } };
        }
        if (url.endsWith("/bank-transfers/check"))
          return {
            body: { ok: true, errors: [], shortfalls: [], adviser: false, may_override: true },
          };
        if (url.endsWith("/bank-transfers") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as Record<string, unknown>;
          posted.push(body);
          transfers = [TRANSFER, { ...TRANSFER, id: "t2", amount: body.amount, reference: "" }];
          return { status: 201, body: { ...TRANSFER, id: "t2", amount: body.amount } };
        }
        if (url.includes("/bank-accounts?")) return { body: { results: ACCOUNTS } };
        if (url.includes("/register"))
          return { body: { account: bankAccount({ id: CHEQUING.id }), results: [] } };
        return { body: { results: [] } };
      }),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("shows the same transfer as money out on one account and money in on the other", async () => {
  const { unmount } = renderWithIntl(<TransfersList org={ORG} account={CHEQUING.id} />);
  const out = await screen.findByRole("row", { name: /To Petty Cash/ });
  expect(out).toHaveAttribute("data-direction", "out");
  expect(within(out).getAllByRole("cell")[4]).toHaveTextContent("$1,000.00");
  expect(within(out).getByRole("link", { name: "Float" })).toHaveAttribute(
    "href",
    `/o/${ORG}/accounting/journals/j1`,
  );
  unmount();

  renderWithIntl(<TransfersList org={ORG} account={PETTY.id} />);
  const into = await screen.findByRole("row", { name: /From TD Business Chequing/ });
  expect(into).toHaveAttribute("data-direction", "in");
  expect(within(into).getAllByRole("cell")[3]).toHaveTextContent("$1,000.00");
  expect(listed).toEqual([
    `/api/v1/o/${ORG}/bank-transfers?bank_account=${CHEQUING.id}`,
    `/api/v1/o/${ORG}/bank-transfers?bank_account=${PETTY.id}`,
  ]);
});

it("an empty list says so", async () => {
  transfers = [];
  renderWithIntl(<TransfersList org={ORG} account={CHEQUING.id} />);
  expect(await screen.findByText("No transfers in or out of this account yet.")).toBeVisible();
});

it("on the account page Alt+T opens the dialog with the account as From; saving refreshes", async () => {
  renderWithIntl(<BankAccountDetail org={ORG} account={CHEQUING.id} />);
  await screen.findByRole("row", { name: /To Petty Cash/ });
  expect(screen.getByRole("button", { name: "Transfer money" })).toHaveAttribute(
    "aria-keyshortcuts",
    "Alt+T",
  );
  fireEvent.keyDown(document.body, { key: "t", code: "KeyT", altKey: true });
  const dialog = await screen.findByRole("dialog", { name: "Transfer money" });
  await waitFor(() =>
    expect(within(dialog).getByRole("combobox", { name: "From" })).toHaveValue(CHEQUING.id),
  );
  await userEvent.selectOptions(within(dialog).getByRole("combobox", { name: "To" }), PETTY.id);
  await userEvent.type(within(dialog).getByRole("textbox", { name: "Amount" }), "250.00");
  const save = within(dialog).getByRole("button", { name: "Transfer" });
  await waitFor(() => expect(save).toBeEnabled());
  await userEvent.click(save);
  await waitFor(() =>
    expect(screen.getAllByRole("row", { name: /To Petty Cash/ })).toHaveLength(2),
  );
  expect(posted[0]).toMatchObject({
    from_account: CHEQUING.id,
    to_account: PETTY.id,
    amount: "250.00",
  });
  expect(document.querySelector("[data-transfer-saved]")).toHaveTextContent(
    "$250.00 transferred from TD Business Chequing to Petty Cash.",
  );
});
