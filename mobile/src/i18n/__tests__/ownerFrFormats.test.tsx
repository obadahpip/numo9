// Y-02-T47 — owner screens in fr-CA: money as "12 500,00 $" (no-break spaces, comma decimals,
// sign before the digits), dates as "31 déc. 2026", times as "10 h 24", the glossary's words —
// one rendered screen per owner area not already covered by its own fr-CA test (Home, Approvals,
// Banking, Sales dates; Capture is in capture/__tests__/review.test.tsx, More › Tax payments in
// taxes/__tests__/taxPayments.test.tsx, Loans and Best sellers in their own tests).
import { screen, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { approvalsEndpoints, billRow, claimRow } from "@/test/approvals";
import { CHEQUING, PETTY, bankAccountsEndpoint, registerEndpoint } from "@/test/fixtures/banking";
import { homeEndpoint, needsYouEndpoint, SECTIONS } from "@/test/fixtures/home";
import { INVOICE_IDS, invoiceEndpoints } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

jest.mock("@/features/sales/invoices/device", () => ({
  copyText: jest.fn(async () => undefined),
  shareLink: jest.fn(async () => undefined),
  savedPdf: jest.fn(() => null),
  savePdf: jest.fn(),
  openPdf: jest.fn(async () => undefined),
  sharePdf: jest.fn(async () => undefined),
  pdfFileName: (id: string, revision: number | null) => `${id}-r${revision ?? 0}.pdf`,
  PDF_MIME: "application/pdf",
}));

const birch = organisation();
const SLOW = { timeout: 8000 };
/** Canadian French money: no-break (or narrow no-break) spaces, comma decimals, "$" after. */
const FR_MONEY = /^-?\d{1,3}([  ]\d{3})*,\d{2}[  ]\$$/;
jest.setTimeout(60_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

async function openFr(url: string, ready: string) {
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: url, locale: "fr-CA" });
  return screen.findByTestId(ready, {}, SLOW);
}

/** "12 500,00 $" with whatever no-break space the formatter uses. */
const money = (text: string) =>
  new RegExp(
    `^${text.replace(/[.*+?^${}()|[\]\\$]/g, "\\$&").replace(/ /g, "[\\u00a0\\u202f ]")}$`,
  );

test("Home: balances, totals, tax due date and the updated time in Canadian French", async () => {
  server.use(homeEndpoint(birch.id, SECTIONS), needsYouEndpoint());
  const bank = await openFr("/home", "bank-card");
  expect(within(bank).getAllByText(money("12 500,00 $")).length).toBeGreaterThan(0);
  for (const node of within(bank).getAllByText(/\$$/)) {
    expect(String(node.props.children)).toMatch(FR_MONEY);
  }
  expect(screen.getByText("Soldes bancaires")).toBeTruthy();
  expect(screen.getByText(/^Mis à jour à \d{1,2} h \d{2}$/)).toBeTruthy();
  expect(screen.getByText("28 déc. 2026")).toBeTruthy();
  expect(screen.getByText(money("3 200,00 $"))).toBeTruthy();
  expect(screen.getByText("Prochain versement le 20 déc. 2026")).toBeTruthy();
  expect(screen.getByText("Factures fournisseurs à payer")).toBeTruthy();
});

test("Approvals: amount, limit and due date in French; bill = facture fournisseur", async () => {
  const api = approvalsEndpoints({ bills: [billRow()], claims: [claimRow()] });
  server.use(...api.handlers);
  await openFr("/approvals", `approve-${billRow().id}`);
  expect(screen.getByText(money("1 250,00 $"))).toBeTruthy();
  expect(screen.getByText(money("Dans votre limite de 5 000,00 $"))).toBeTruthy();
  expect(screen.getByText(money("Échéance : 31 déc. 2026 · ML-4410"))).toBeTruthy();
  expect(screen.getByText("Factures fournisseurs")).toBeTruthy();
  expect(screen.getByText("Demandes de remboursement")).toBeTruthy();
  expect(screen.getByText("Approuver")).toBeTruthy();
  expect(screen.getByText("Refuser")).toBeTruthy();
});

test("Banking: balance, negative amounts and register dates in French", async () => {
  server.use(bankAccountsEndpoint([CHEQUING, PETTY]), registerEndpoint(3));
  await openFr("/banking/bank-chq", "transaction-e1:1");
  expect(within(screen.getByTestId("account-header")).getByText(money("12 500,00 $"))).toBeTruthy();
  const row = screen.getByTestId("transaction-e1:1");
  expect(within(row).getByText("1 déc. 2026")).toBeTruthy();
  expect(within(row).getByText(money("-10,00 $"))).toBeTruthy();
  expect(within(row).getByText("Non rapprochée")).toBeTruthy();
  expect(screen.getByText("3 opérations")).toBeTruthy();
});

test("Sales: invoice dates and the activity's date-time in French", async () => {
  server.use(...invoiceEndpoints());
  await openFr(`/invoices/${INVOICE_IDS.revised}`, "invoice-detail");
  expect(screen.getByText("2 nov. 2026")).toBeTruthy();
  expect(screen.getByText("2 janv. 2027")).toBeTruthy();
  expect(screen.getByText(/^20 nov\. 2026, 10 h 00$/)).toBeTruthy();
  expect(screen.getByText(money("9 × 100,00 $ · Taxe HST-ON"))).toBeTruthy();
  expect(within(screen.getByTestId("invoice-total")).getByText(money("1 017,00 $"))).toBeTruthy();
});
