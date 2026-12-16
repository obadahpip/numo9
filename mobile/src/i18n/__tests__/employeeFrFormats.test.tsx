// Y-03-T27 — employee screens in fr-CA: money "2 047,38 $", dates "11 déc. 2026" / "18 décembre
// 2026", periods "du 30 nov. 2026 au 13 déc. 2026", hours × rate "2 × 50,00 $", and the payroll
// glossary (docs/i18n/glossary_fr-CA.csv): talon de paie, salaire net, feuillet T4 — État de la
// rémunération payée, indemnité de vacances, demande de remboursement. One rendered screen per
// employee area (Home, Pay, Requests: leave + claims, Time).
import { screen, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import {
  CLAIM_PAID,
  SLIP_ID,
  STUB_ID,
  VACATION,
  employeeEndpoints,
  renderEmployeeApp,
} from "@/test/employee";
import { resetMockMMKV } from "@/test/mmkv";
import { server } from "@/test/msw";

jest.setTimeout(60_000);
const SLOW = { timeout: 8000 };

/** Exact text with any no-break space where the French text has a space. */
const fr = (text: string) =>
  new RegExp(
    `^${text.replace(/[.*+?^${}()|[\]\\$]/g, "\\$&").replace(/ /g, "[\\u00a0\\u202f ]")}$`,
  );

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  server.use(...employeeEndpoints());
});

test("Home: next pay date, pay period, take-home pay", async () => {
  await renderEmployeeApp("/me", "fr-CA");
  expect(await screen.findByText("1 janvier 2027", {}, SLOW)).toBeTruthy();
  expect(screen.getByText("Période de paie du 14 déc. 2026 au 27 déc. 2026")).toBeTruthy();
  expect(screen.getByText("Dernier talon de paie")).toBeTruthy();
  expect(screen.getByText("Dernière paie : 18 décembre 2026")).toBeTruthy();
  expect(screen.getByText("Salaire net à recevoir")).toBeTruthy();
  expect(screen.getByTestId("latest-net")).toHaveTextContent(fr("2 047,38 $"));
});

test("Pay stub: amounts, year to date, period and hours × rate in French", async () => {
  await renderEmployeeApp(`/pay-stubs/${STUB_ID}`, "fr-CA");
  expect(await screen.findByText("Paie du 18 décembre 2026", {}, SLOW)).toBeTruthy();
  expect(
    screen.getByText("Période de paie du 30 nov. 2026 au 13 déc. 2026 · Regular · paie 2026-25"),
  ).toBeTruthy();
  expect(screen.getByText(fr("2 × 50,00 $"))).toBeTruthy();
  expect(screen.getAllByText(fr("2 047,38 $")).length).toBeGreaterThan(0);
  expect(screen.getByText(fr("60 369,12 $"))).toBeTruthy();
  expect(screen.getAllByText("Cette paie · Cumul annuel").length).toBeGreaterThan(0);
  expect(screen.getByText("RPC (part de l’employeur)")).toBeTruthy();
  expect(screen.getAllByText("Salaire net").length).toBeGreaterThan(0);
});

test("T4 slip: feuillet T4 — État de la rémunération payée, boxes in French money", async () => {
  await renderEmployeeApp(`/slips/${SLIP_ID}`, "fr-CA");
  const summary = await screen.findByTestId("slip-summary", {}, SLOW);
  expect(within(summary).getByText("Feuillet T4")).toBeTruthy();
  expect(within(summary).getByText("État de la rémunération payée")).toBeTruthy();
  expect(within(summary).getByText("Remis le 20 février 2026")).toBeTruthy();
  expect(screen.getByTestId("slip-box-14-amount")).toHaveTextContent(fr("68 000,00 $"));
});

test("Requests: leave ranges and claim amounts and dates in French", async () => {
  await renderEmployeeApp("/requests", "fr-CA");
  expect(
    await screen.findByText("11 janv. 2027 – 13 janv. 2027 · 3 jours ouvrables", {}, SLOW),
  ).toBeTruthy();
  expect(screen.getByText("Demandes de remboursement")).toBeTruthy();
  expect(screen.getByText(fr("56,50 $"))).toBeTruthy();
  expect(screen.getByText("Remboursée le 11 déc. 2026")).toBeTruthy();
  expect(screen.getByText("Remboursement prévu d’ici le 5 janv. 2027")).toBeTruthy();
});

test("Leave balances: indemnité de vacances in French money; the accrual line", async () => {
  await renderEmployeeApp("/leave/balances", "fr-CA");
  expect(await screen.findByText("Indemnité de vacances accumulée", {}, SLOW)).toBeTruthy();
  expect(screen.getByTestId(`balance-${VACATION}-amount`)).toHaveTextContent(fr("1 356,00 $"));
  expect(screen.getByText(/indemnité de vacances de 4[\u00a0\u202f ]%/)).toBeTruthy();
});

test("Claim detail: submitted / reimbursed dates and receipt line", async () => {
  await renderEmployeeApp(`/claims/${CLAIM_PAID}`, "fr-CA");
  expect(await screen.findByText("Soumise le 1 déc. 2026", {}, SLOW)).toBeTruthy();
  expect(screen.getByText("1 déc. 2026 · Office supplies")).toBeTruthy();
  expect(screen.getByText(fr("86,40 $"))).toBeTruthy();
});

test("Time: the week heading in French", async () => {
  await renderEmployeeApp("/time", "fr-CA");
  expect(await screen.findByText(/^Semaine du \d{1,2} [a-zéû]+\.? \d{4}$/, {}, SLOW)).toBeTruthy();
  expect(screen.getByText("Total de la semaine")).toBeTruthy();
});
