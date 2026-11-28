import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";

import { renderWithIntl } from "@/test/intl";

import { ACCOUNTS, ORG, serveJson } from "./fixtures";
import { TransferDialog } from "./TransferDialog";
import { TransferScreen } from "./TransferScreen";

/**
 * F-06-T07 — the transfer dialog: balances under the pickers, swap, preset chips, the server's
 * check before saving — a negative-balance warning appears (inline, with the reason) **before**
 * save and the reason is sent with the transfer; a block keeps saving off; a refused rule is
 * shown with its message. (The Playwright half is e2e/banking-transfer.spec.ts.)
 */
const [CHEQUING, VISA, PETTY] = ACCOUNTS as [
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
  (typeof ACCOUNTS)[0],
];

const SHORTFALL = {
  account: { id: PETTY.ledger_account.id, label: "1010 · Petty Cash" },
  message: "Petty Cash would be −994.17 on 15 Jun 2026",
  remedies: [],
};

let checks: Record<string, unknown>[] = [];
let posted: Record<string, unknown>[] = [];
let checkAnswer: (body: Record<string, unknown>) => unknown = () => ({
  ok: true,
  errors: [],
  shortfalls: [],
  adviser: false,
  may_override: true,
});
let createAnswers: { status: number; body: unknown }[] = [];

beforeEach(() => {
  checks = [];
  posted = [];
  createAnswers = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((url, init) => {
        if (url.includes("/bank-accounts?")) return { body: { results: ACCOUNTS } };
        if (url.endsWith("/bank-transfers/check")) {
          const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
          checks.push(body);
          return { body: checkAnswer(body) };
        }
        if (url.endsWith("/bank-transfers") && init?.method === "POST") {
          const body = JSON.parse(String(init.body)) as Record<string, unknown>;
          posted.push(body);
          return (
            createAnswers.shift() ?? {
              status: 201,
              body: {
                id: "t1",
                from_account: { id: body.from_account, name: "TD Business Chequing" },
                to_account: { id: body.to_account, name: "Petty Cash" },
                amount: body.amount,
                currency: "CAD",
              },
            }
          );
        }
        return { status: 404, body: {} };
      }),
    ),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  checkAnswer = () => ({
    ok: true,
    errors: [],
    shortfalls: [],
    adviser: false,
    may_override: true,
  });
});

function open(props: Partial<Parameters<typeof TransferDialog>[0]> = {}) {
  const onSaved = vi.fn();
  const onOpenChange = vi.fn();
  renderWithIntl(
    <TransferDialog org={ORG} open onOpenChange={onOpenChange} onSaved={onSaved} {...props} />,
  );
  return { onSaved, onOpenChange };
}

const from = () => screen.getByRole("combobox", { name: "From" });
const to = () => screen.getByRole("combobox", { name: "To" });

it("shows the balance under each picker, swaps, and pre-fills from a preset chip", async () => {
  open();
  const dialog = await screen.findByRole("dialog", { name: "Transfer money" });
  await waitFor(() => expect(within(from()).getAllByRole("option")).toHaveLength(4));
  await userEvent.selectOptions(from(), CHEQUING.id);
  await userEvent.selectOptions(to(), VISA.id);
  expect(from()).toHaveAccessibleDescription("Balance: $12,450.30");
  expect(to()).toHaveAccessibleDescription("Balance: $1,200.00 owed");
  await userEvent.click(within(dialog).getByRole("button", { name: "Swap accounts" }));
  expect(from()).toHaveValue(VISA.id);
  expect(to()).toHaveValue(CHEQUING.id);

  await userEvent.click(within(dialog).getByRole("button", { name: "Fund petty cash" }));
  expect(from()).toHaveValue(CHEQUING.id);
  expect(to()).toHaveValue(PETTY.id);
  expect(within(dialog).getByRole("button", { name: "Fund petty cash" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  expect(within(dialog).getByRole("button", { name: "Pay credit card" })).toBeInTheDocument();
});

it("warns before saving and sends the reason with the transfer", async () => {
  checkAnswer = () => ({
    ok: false,
    errors: [],
    shortfalls: [{ ...SHORTFALL, action: "warn" }],
    adviser: true,
    may_override: true,
  });
  const { onSaved } = open({ initial: { from: PETTY.id, to: CHEQUING.id, date: "2026-06-15" } });
  await screen.findByRole("dialog", { name: "Transfer money" });
  await userEvent.type(screen.getByRole("textbox", { name: "Amount" }), "576.95");
  const panel = await screen.findByText("Petty Cash would be −994.17 on 15 Jun 2026");
  const notice = panel.closest("[data-negative-balance]") as HTMLElement;
  expect(notice).toHaveAttribute("data-negative-balance", "warn");
  expect(posted).toEqual([]); // before save
  expect(checks.at(-1)).toEqual({
    from_account: PETTY.id,
    to_account: CHEQUING.id,
    date: "2026-06-15",
    amount: "576.95",
  });
  const save = screen.getByRole("button", { name: "Transfer" });
  expect(save).toBeDisabled();
  await userEvent.type(
    within(notice).getByLabelText("Reason for saving it anyway"),
    "Owner tops the float up Monday.",
  );
  expect(save).toBeEnabled();
  await userEvent.click(save);
  await waitFor(() => expect(onSaved).toHaveBeenCalled());
  expect(posted[0]).toMatchObject({
    amount: "576.95",
    override_reason: "Owner tops the float up Monday.",
  });
});

it("a block keeps saving off; a refused rule is shown", async () => {
  checkAnswer = (body) =>
    body.from_account === body.to_account
      ? {
          ok: false,
          errors: [
            {
              code: "banking.transfer.same_account",
              message:
                "Choose two different accounts: money can't be transferred to the same account.",
            },
          ],
          shortfalls: [],
          adviser: false,
          may_override: true,
        }
      : {
          ok: false,
          errors: [],
          shortfalls: [{ ...SHORTFALL, action: "block" }],
          adviser: false,
          may_override: true,
        };
  open({ initial: { from: PETTY.id, to: CHEQUING.id, amount: "20.00", date: "2026-06-15" } });
  await waitFor(() =>
    expect(document.querySelector("[data-negative-balance='block']")).not.toBeNull(),
  );
  expect(screen.getByText(/Who can override: your adviser/)).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Transfer" })).toBeDisabled();

  await userEvent.selectOptions(to(), PETTY.id);
  expect(
    await screen.findByText(
      "Choose two different accounts: money can't be transferred to the same account.",
    ),
  ).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Transfer" })).toBeDisabled();
});

it("a refusal on saving (422) shows the panel from the server's answer", async () => {
  createAnswers = [
    {
      status: 422,
      body: {
        code: "ledger.journal.override_reason_required",
        detail: "…",
        adviser: true,
        shortfalls: [{ ...SHORTFALL, action: "warn" }],
      },
    },
  ];
  open({ initial: { from: PETTY.id, to: CHEQUING.id, amount: "20.00", date: "2026-06-15" } });
  await screen.findByRole("dialog", { name: "Transfer money" });
  const save = screen.getByRole("button", { name: "Transfer" });
  await waitFor(() => expect(checks).toHaveLength(1));
  await userEvent.click(save);
  expect(await screen.findByLabelText("Reason for saving it anyway")).toBeInTheDocument();
  expect(posted).toHaveLength(1);
});

it("the screen route opens the from-account's page once saved", async () => {
  const navigate = vi.fn();
  renderWithIntl(
    <TransferScreen
      org={ORG}
      navigate={navigate}
      initial={{ from: CHEQUING.id, to: PETTY.id, amount: "1000.00", date: "2026-06-15" }}
    />,
  );
  await screen.findByRole("dialog", { name: "Transfer money" });
  await waitFor(() => expect(checks).toHaveLength(1));
  await userEvent.click(screen.getByRole("button", { name: "Transfer" }));
  await waitFor(() => expect(navigate).toHaveBeenCalledWith(`/o/${ORG}/banking/${CHEQUING.id}`));
  expect(posted[0]).toEqual({
    from_account: CHEQUING.id,
    to_account: PETTY.id,
    date: "2026-06-15",
    amount: "1000.00",
    reference: "",
  });
});
