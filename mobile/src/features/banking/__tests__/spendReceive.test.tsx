// Y-02-T10 / Y-02-T11: Spend / Receive money through the real routes (RNTL + MSW).
// T10: expense accounts for spend, revenue for receive; tax codes of the right side in effect
// on the date (an expired rate is never offered); the server's default code (G-02); attachment
// strip. T11 (gap-27 / F-07): petty cash −994.17 caught at entry; online-only submit; confirm
// sheet with amount, account and tax; 409 block and 422 warn-with-reason; a double tap posts one
// transaction (one Idempotency-Key).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, delay, http, HttpResponse, server } from "@/test/msw";
import { goOnline } from "@/test/net";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import { NO_TAX, transactionBody } from "../SpendReceiveScreen";
import {
  bankAccountsEndpoint,
  CHEQUING,
  formEndpoints,
  PETTY_ZERO,
  type FormLog,
} from "@/test/fixtures/banking";

jest.mock("@/features/banking/attachments", () => {
  const actual = jest.requireActual<Record<string, unknown>>("@/features/banking/attachments");
  return {
    ...actual,
    pickPhoto: jest.fn(async () => ({
      uri: "file:///receipt.jpg",
      name: "receipt.jpg",
      mimeType: "image/jpeg",
    })),
    uploadAttachment: jest.fn(async () => ({ id: "doc-1", name: "receipt.jpg" })),
  };
});

const birch = organisation();

beforeEach(async () => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  await goOnline(true);
});

interface Posted {
  key: string | null;
  body: Record<string, unknown>;
}

function postEndpoint(
  posted: Posted[],
  answer: (n: number, body: Record<string, unknown>) => Response,
) {
  return http.post(apiUrl("/api/v1/o/:org/bank-transactions"), async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    posted.push({ key: request.headers.get("Idempotency-Key"), body });
    await delay(150);
    return answer(posted.length, body);
  });
}

const created = (id = "t-new") =>
  HttpResponse.json(
    {
      id,
      kind: "spend",
      bank_account: { id: "bank-petty", name: "Petty Cash" },
      date: "2026-12-16",
      contact: null,
      reference: "",
      tax_mode: "inclusive",
      subtotal: "879.80",
      tax_total: "114.37",
      total: "994.17",
      status: "posted",
      voided_at: null,
      journal: { id: "j", number: "J-0100" },
      override: null,
      lines: [],
    },
    { status: 201 },
  );

async function openForm(
  url: string,
  accounts: unknown[],
  posted: Posted[],
  answer: Parameters<typeof postEndpoint>[1],
  log?: FormLog,
) {
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    bankAccountsEndpoint(accounts),
    ...formEndpoints(log),
    postEndpoint(posted, answer),
    http.get(apiUrl("/api/v1/o/:org/bank-transactions/:id"), () => created()),
  );
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: url });
  await screen.findByTestId(
    url === "/receive-money" ? "receive-money-form" : "spend-money-form",
    {},
    { timeout: 5000 },
  );
  return app;
}

async function typeAmount(digits: string[]) {
  await fireEvent.press(screen.getByTestId("form-amount"));
  for (const key of digits) await fireEvent.press(screen.getByTestId(`form-amount-key-${key}`));
  await fireEvent.press(screen.getByRole("button", { name: "Done" }));
}

async function choose(pickerTestId: string, option: RegExp) {
  await fireEvent.press(screen.getByTestId(pickerTestId));
  await fireEvent.press(await screen.findByRole("radio", { name: option }));
}

/** Petty cash spend of 994.17 on office supplies. */
async function fillPettySpend() {
  await typeAmount(["9", "9", "4", "sep", "1", "7"]);
  await choose("form-bank", /^Petty Cash/);
  await choose("form-account", /^6100 · Office supplies/);
  await waitFor(
    () => expect(screen.getByTestId("form-tax").props.accessibilityLabel).toContain("HST-ON-P"),
    {
      timeout: 5000,
    },
  );
}

test("T10: spend → expense accounts and purchase tax codes in effect; the server's default code", async () => {
  const log: FormLog = { accounts: [], taxCodes: [], taxDefaults: [] };
  await openForm("/spend-money", [CHEQUING, PETTY_ZERO], [], () => created(), log);
  await waitFor(() => expect(log.accounts).toContain("expense"));
  expect(log.accounts).not.toContain("revenue");

  // Parent (header) accounts are not offered.
  await fireEvent.press(screen.getByTestId("form-account"));
  expect(await screen.findByRole("radio", { name: /^6100 · Office supplies/ })).toBeTruthy();
  expect(screen.queryByRole("radio", { name: /^6000 · Operating expenses/ })).toBeNull();
  await fireEvent.press(screen.getByRole("radio", { name: /^6100 · Office supplies/ }));

  await waitFor(() => expect(log.taxDefaults.length).toBeGreaterThan(0), { timeout: 5000 });
  expect(log.taxDefaults.at(-1)?.get("kind")).toBe("spend");
  expect(log.taxDefaults.at(-1)?.get("account")).toBe("acc-office");
  expect(log.taxCodes.at(-1)?.get("side")).toBe("purchase");
  expect(log.taxCodes.at(-1)?.get("date")).toMatch(/^\d{4}-\d{2}-\d{2}$/);

  await waitFor(
    () => expect(screen.getByTestId("form-tax").props.accessibilityLabel).toContain("HST-ON-P"),
    {
      timeout: 5000,
    },
  );
  await fireEvent.press(screen.getByTestId("form-tax"));
  expect(await screen.findByRole("radio", { name: /^GST-P/ })).toBeTruthy();
  expect(screen.getByRole("radio", { name: /^HST-ON-P.*suggested/ })).toBeTruthy();
  expect(screen.getByRole("radio", { name: "No tax" })).toBeTruthy();
  expect(screen.queryByRole("radio", { name: /PST-OLD-P/ })).toBeNull();
}, 60_000);

test("T10: receive → revenue accounts and sales tax codes", async () => {
  const log: FormLog = { accounts: [], taxCodes: [], taxDefaults: [] };
  await openForm("/receive-money", [CHEQUING], [], () => created(), log);
  await waitFor(() => expect(log.accounts).toContain("revenue"));
  expect(screen.getByTestId("form-bank").props.accessibilityLabel).toContain("RBC Chequing"); // only one: chosen
  await choose("form-account", /^4000 · Sales/);
  await waitFor(() => expect(log.taxCodes.at(-1)?.get("side")).toBe("sales"), { timeout: 5000 });
  await fireEvent.press(screen.getByTestId("form-tax"));
  expect(await screen.findByRole("radio", { name: /^HST-ON-S/ })).toBeTruthy();
  expect(screen.queryByRole("radio", { name: /HST-ON-P/ })).toBeNull();
}, 60_000);

test("T11 gap-27: −994.17 caught at entry; double tap posts one transaction with one key", async () => {
  const posted: Posted[] = [];
  const app = await openForm("/spend-money", [CHEQUING, PETTY_ZERO], posted, () => created());
  await fillPettySpend();
  // Caught at entry, before anything is sent.
  const preview = screen.getByTestId("form-negative-preview");
  expect(within(preview).getByText("This payment takes Petty Cash to -$994.17.")).toBeTruthy();
  expect(within(preview).getByText(/Cash on hand can’t be negative/)).toBeTruthy();

  // Attach a receipt.
  await fireEvent.press(screen.getByTestId("attach-camera"));
  expect(await screen.findByTestId("attachment-done")).toBeTruthy();

  await fireEvent.press(screen.getByTestId("form-review"));
  const sheet = await screen.findByTestId("spend-confirm");
  expect(within(sheet).getByText("$994.17")).toBeTruthy();
  expect(within(sheet).getByText("Petty Cash")).toBeTruthy();
  expect(within(sheet).getByText("6100 · Office supplies")).toBeTruthy();
  expect(within(sheet).getByText("HST-ON-P · HST-ON-P name")).toBeTruthy();
  expect(within(sheet).getByText("$13.00")).toBeTruthy(); // tax included (server preview)

  const confirm = screen.getByTestId("spend-confirm-confirm");
  await fireEvent.press(confirm);
  await fireEvent.press(confirm);
  await waitFor(() => expect(app.getPathname()).toBe("/bank-transactions/t-new"), {
    timeout: 5000,
  });
  expect(posted).toHaveLength(1);
  expect(posted[0]?.key).toMatch(/^[0-9a-f-]{36}$/);
  expect(posted[0]?.body).toEqual(
    transactionBody({
      kind: "spend",
      bankAccount: "bank-petty",
      date: posted[0]?.body.date as string,
      contact: null,
      reference: "",
      account: "acc-office",
      amountCents: 99417,
      description: "",
      taxCode: "HST-ON-P",
      attachments: ["doc-1"],
    }),
  );
}, 60_000);

test("T11: a retry after a dropped answer reuses the key (the server replays, never posts twice)", async () => {
  const posted: Posted[] = [];
  await openForm("/spend-money", [CHEQUING, PETTY_ZERO], posted, (n) =>
    n === 1
      ? HttpResponse.json({ detail: "Bad gateway", code: "server_error" }, { status: 502 })
      : created(),
  );
  await fillPettySpend();
  await fireEvent.press(screen.getByTestId("form-review"));
  await fireEvent.press(await screen.findByTestId("spend-confirm-confirm"));
  expect(await screen.findByTestId("spend-submit-error", {}, { timeout: 5000 })).toBeTruthy();
  await fireEvent.press(screen.getByTestId("spend-confirm-confirm"));
  await waitFor(() => expect(posted).toHaveLength(2), { timeout: 5000 });
  expect(posted[1]?.key).toBe(posted[0]?.key);
}, 60_000);

test("T11 F-07: 409 negative_cash blocks with the server's reason — no way past it", async () => {
  const posted: Posted[] = [];
  await openForm("/spend-money", [CHEQUING, PETTY_ZERO], posted, () =>
    HttpResponse.json(
      {
        code: "ledger.journal.negative_cash",
        detail: "Petty Cash would go below zero.",
        adviser: false,
        shortfalls: [
          {
            account: { id: "gl-petty", label: "1010 Petty Cash" },
            change: "-994.17",
            at_date: "-994.17",
            date: "2026-12-16",
            lowest: "-994.17",
            lowest_on: "2026-12-16",
            message: "This takes 1010 Petty Cash to -$994.17 on Dec 16, 2026.",
            action: "block",
          },
        ],
      },
      { status: 409 },
    ),
  );
  await fillPettySpend();
  await fireEvent.press(screen.getByTestId("form-review"));
  await fireEvent.press(await screen.findByTestId("spend-confirm-confirm"));
  const blocked = await screen.findByTestId("spend-negative-blocked", {}, { timeout: 5000 });
  expect(
    within(blocked).getByText("This takes 1010 Petty Cash to -$994.17 on Dec 16, 2026."),
  ).toBeTruthy();
  expect(within(blocked).getByText("Can’t be recorded")).toBeTruthy();
  expect(screen.queryByTestId("spend-override-reason")).toBeNull();
  await fireEvent.press(screen.getByTestId("spend-confirm-confirm"));
  expect(posted).toHaveLength(1);
}, 60_000);

test("T11 F-07: 422 warning asks for a reason and sends it with a new key", async () => {
  const posted: Posted[] = [];
  const app = await openForm("/spend-money", [CHEQUING, PETTY_ZERO], posted, (n) =>
    n === 1
      ? HttpResponse.json(
          {
            code: "ledger.journal.override_reason_required",
            detail: "Give a reason to go below zero.",
            adviser: true,
            shortfalls: [
              {
                account: { id: "gl-petty", label: "1010 Petty Cash" },
                lowest: "-994.17",
                message: "This takes 1010 Petty Cash to -$994.17.",
                action: "warn",
              },
            ],
          },
          { status: 422 },
        )
      : created(),
  );
  await fillPettySpend();
  await fireEvent.press(screen.getByTestId("form-review"));
  await fireEvent.press(await screen.findByTestId("spend-confirm-confirm"));
  const warning = await screen.findByTestId("spend-negative-warning", {}, { timeout: 5000 });
  expect(within(warning).getByText("This takes 1010 Petty Cash to -$994.17.")).toBeTruthy();
  // No reason yet: the button says why it can't record.
  await fireEvent.press(screen.getByTestId("spend-confirm-confirm"));
  expect(posted).toHaveLength(1);
  await fireEvent.changeText(screen.getByLabelText("Reason"), "Owner paid from pocket");
  await fireEvent.press(screen.getByTestId("spend-confirm-confirm"));
  await waitFor(() => expect(app.getPathname()).toBe("/bank-transactions/t-new"), {
    timeout: 5000,
  });
  expect(posted).toHaveLength(2);
  expect(posted[1]?.body.override_reason).toBe("Owner paid from pocket");
  expect(posted[1]?.key).not.toBe(posted[0]?.key);
}, 60_000);

test("T11: online-only — offline the Review button needs a connection and nothing is sent", async () => {
  const posted: Posted[] = [];
  await openForm("/spend-money", [CHEQUING, PETTY_ZERO], posted, () => created());
  await fillPettySpend();
  await goOnline(false);
  // The tab content is behind the connectivity gate; the form route itself keeps the button disabled.
  const review = screen.queryByTestId("form-review");
  if (review) {
    expect(review.props.accessibilityState?.disabled).toBe(true);
    await fireEvent.press(review);
  }
  expect(screen.queryByTestId("spend-confirm-confirm")).toBeNull();
  expect(posted).toHaveLength(0);
  // Back online while the app is mounted (TanStack Query's online state is module-wide).
  await goOnline(true);
}, 60_000);

test("T10: required fields are explained; no bank account → set-up prompt", async () => {
  await openForm("/spend-money", [CHEQUING, PETTY_ZERO], [], () => created());
  await fireEvent.press(screen.getByTestId("form-review"));
  expect(screen.getByText("Enter an amount above $0.00.")).toBeTruthy();
  expect(screen.getByText("Choose the bank or cash account.")).toBeTruthy();
  expect(screen.getByText("Choose the account this is for.")).toBeTruthy();
  expect(screen.queryByTestId("spend-confirm-confirm")).toBeNull();
  expect(NO_TAX).toBe("__none__");
}, 60_000);

test("T10: an organisation with no bank account is sent to the web to add one", async () => {
  server.use(
    ...shellEndpoints({ organisations: [birch] }),
    bankAccountsEndpoint([]),
    ...formEndpoints(),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: "/spend-money" });
  const card = await screen.findByTestId("spend-no-bank", {}, { timeout: 15000 });
  expect(within(card).getByRole("button", { name: "Set up on the web" })).toBeTruthy();
}, 30_000);
