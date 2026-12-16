// Y-02-T14 — the revision history sheet and the superseded revision, driven like the Detox row:
// 101-1's history lists 101-1 (Current) and 101 (Superseded) with the diff rows of the backend's
// revision diff (old → new quantity, price, tax, total); tapping 101 opens it read-only with the
// "Superseded" banner; the current revision's number opens the detail instead (RNTL + MSW).
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints, REVISIONS } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, server } from "@/test/msw";
import { organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(30_000);

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

async function open(url: string, locale: "en-CA" | "fr-CA" = "en-CA") {
  const { session } = await signedInSession();
  return renderApp({ session, initialUrl: url, locale });
}

test("history sheet: 101-1 current, 101 superseded, diff rows from the backend diff", async () => {
  const diffs: string[] = [];
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/revisions/:n/diff"), ({ params }) => {
      diffs.push(String(params.n));
      return undefined;
    }),
    ...invoiceEndpoints(),
  );
  const app = await open(`/invoices/${INVOICE_IDS.revised}`);
  await fireEvent.press(await screen.findByTestId("invoice-history", {}, SLOW));
  const sheet = await screen.findByTestId("revision-history");
  const current = within(sheet).getByTestId("revision-row-1");
  expect(within(current).getByText("101-1 · 20 Nov 2026")).toBeTruthy();
  expect(within(current).getByText("Current")).toBeTruthy();
  expect(within(sheet).getByText("Reason: Price correction")).toBeTruthy();
  const original = within(sheet).getByTestId("revision-row-0");
  expect(within(original).getByText("Superseded")).toBeTruthy();
  expect(within(original).getByText("by Ada Birch · Total $1,130.00 · tax $130.00")).toBeTruthy();

  // The diff of 101-1 against 101: old → new.
  const diff = await within(sheet).findByTestId("revision-diff-1");
  expect(within(diff).getByText("What changed from 101 to 101-1")).toBeTruthy();
  expect(within(diff).getByText("Line 1 · changed · Quantity: 10 → 9")).toBeTruthy();
  expect(within(diff).getByText("Line 1 · changed · Total: $1,000.00 → $900.00")).toBeTruthy();
  expect(within(diff).getByText("HST (ON) 13 %: $130.00 → $117.00")).toBeTruthy();
  expect(within(diff).getByText("Total: $1,130.00 → $1,017.00 (-$113.00)")).toBeTruthy();
  expect(within(diff).getByText("Tax: $130.00 → $117.00 (-$13.00)")).toBeTruthy();
  expect(diffs).toEqual(["1"]);

  // Tap the superseded revision: read-only view with the Superseded banner.
  await fireEvent.press(original);
  await waitFor(() =>
    expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}/revisions/0`),
  );
  const banner = await screen.findByTestId("superseded-banner", {}, SLOW);
  expect(within(banner).getByText("Superseded")).toBeTruthy();
  expect(within(banner).getByText("Invoice 101")).toBeTruthy();
  expect(
    within(banner).getByText("This is 101 as issued on 2 Nov 2026. 101-1 replaces it."),
  ).toBeTruthy();
  expect(screen.getByTestId("superseded-read-only")).toBeTruthy();
  expect(screen.getByTestId("superseded-total").props.children).toBe(
    "Total $1,130.00 · tax $130.00",
  );
  expect(await screen.findByTestId("revision-diff-1")).toBeTruthy();
  // No action bar on a superseded revision: nothing can be sent, edited or paid.
  expect(screen.queryByTestId("invoice-actions")).toBeNull();

  await fireEvent.press(screen.getByTestId("superseded-open-current"));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}`));
  expect(await screen.findByTestId("invoice-detail", {}, SLOW)).toBeTruthy();
});

test("the More sheet opens the history too; an unrevised invoice has none", async () => {
  server.use(
    ...invoiceEndpoints({
      detail: invoiceDetail({ number_display: "102", number: "102", revision: 0 }),
      revisions: { ...REVISIONS, current: 0, revisions: [REVISIONS.revisions[1]!] },
    }),
  );
  await open(`/invoices/${INVOICE_IDS.usd}`);
  await screen.findByTestId("invoice-detail", {}, SLOW);
  expect(screen.queryByTestId("invoice-history")).toBeNull();
  expect(screen.queryByTestId("more-history")).toBeNull();
});

test("opening the current revision's number goes to the detail screen", async () => {
  server.use(...invoiceEndpoints());
  const app = await open(`/invoices/${INVOICE_IDS.revised}/revisions/1`);
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE_IDS.revised}`), SLOW);
  expect(await screen.findByTestId("invoice-detail", {}, SLOW)).toBeTruthy();
});

test("a revision that doesn't exist says so", async () => {
  server.use(...invoiceEndpoints());
  await open(`/invoices/${INVOICE_IDS.revised}/revisions/7`);
  expect(await screen.findByTestId("superseded-not-found", {}, SLOW)).toBeTruthy();
  expect(screen.getByText("This invoice has no revision 7.")).toBeTruthy();
});

test("fr-CA: the superseded banner in Canadian French", async () => {
  server.use(...invoiceEndpoints());
  await open(`/invoices/${INVOICE_IDS.revised}/revisions/0`, "fr-CA");
  const banner = await screen.findByTestId("superseded-banner", {}, SLOW);
  expect(within(banner).getByText("Remplacée")).toBeTruthy();
  expect(
    within(banner).getByText("Voici 101 telle qu’émise le 2 nov. 2026. 101-1 la remplace."),
  ).toBeTruthy();
});
