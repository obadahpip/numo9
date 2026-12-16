// Y-02-T15 — a link to an old revision (email, push, web "?revision=n") opens the CURRENT
// revision with the visible banner "Updated to 101-2", never stale data (the speed cache is not
// shown while the fresh answer loads); "View 101-1" opens the superseded revision (RNTL + MSW).
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import { router } from "expo-router";

import { linkRoute, parseRecordLink, recordRoute, redirectLink, usePendingLink } from "@/links";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { INVOICE_IDS, invoiceDetail, invoiceEndpoints, REVISIONS } from "@/test/invoices";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, delay, http, HttpResponse, server } from "@/test/msw";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

const birch = organisation();
const SLOW = { timeout: 5000 };
jest.setTimeout(30_000);
const ID = INVOICE_IDS.revised;

beforeEach(() => {
  resetMockMMKV();
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
  useOrgStore.getState().setActiveOrg(birch.id, "owner");
  server.use(...shellEndpoints({ organisations: [birch] }));
});

describe("invoice links keep the revision they named", () => {
  test.each([
    `https://app.numo9.ca/o/${ORG_IDS.birch}/sales/invoices/${ID}?revision=1`,
    `numo9://org/${ORG_IDS.birch}/invoices/${ID}?revision=1`,
    `/org/${ORG_IDS.birch}/invoices/${ID}?revision=1`,
  ])("%s", (input) => {
    const link = parseRecordLink(input);
    expect(link).toEqual({ orgId: ORG_IDS.birch, kind: "invoices", id: ID, revision: 1 });
    expect(linkRoute(link!)).toBe(`/org/${ORG_IDS.birch}/invoices/${ID}?revision=1`);
    expect(recordRoute("invoices", ID, 1)).toBe(`/invoices/${ID}?revision=1`);
  });

  test("other kinds and bad values ignore it", () => {
    expect(parseRecordLink(`/org/${ORG_IDS.birch}/bills/${ID}?revision=1`)).toEqual({
      orgId: ORG_IDS.birch,
      kind: "bills",
      id: ID,
    });
    expect(parseRecordLink(`/org/${ORG_IDS.birch}/invoices/${ID}?revision=x`)?.revision).toBe(
      undefined,
    );
  });
});

const REVISED_TWICE = {
  ...REVISIONS,
  current: 2,
  revisions: [
    {
      ...REVISIONS.revisions[0]!,
      id: "r-2",
      revision: 2,
      number_display: "101-2",
      reason: "Quantity",
      created_at: "2026-12-10T15:00:00Z",
      issued_on: "2026-12-10",
    },
    { ...REVISIONS.revisions[0]!, current: false, superseded_at: "2026-12-10T15:00:00Z" },
    REVISIONS.revisions[1]!,
  ],
};

test("an email link to 101 → the app shows 101-1 with “Updated to 101-1”", async () => {
  server.use(...invoiceEndpoints());
  const { session } = await signedInSession();
  const start = redirectLink(
    `https://app.numo9.ca/o/${ORG_IDS.birch}/sales/invoices/${ID}?revision=0`,
  );
  const app = await renderApp({ session, initialUrl: start });
  const banner = await screen.findByTestId("invoice-updated-banner", {}, SLOW);
  expect(app.getPathname()).toBe(`/invoices/${ID}`);
  expect(within(banner).getByText("Updated to 101-1")).toBeTruthy();
  expect(
    within(banner).getByText("The link you opened was for 101. This is the current revision."),
  ).toBeTruthy();
  expect(within(screen.getByTestId("invoice-header")).getByText("Invoice 101-1")).toBeTruthy();

  await fireEvent.press(within(banner).getByTestId("invoice-view-old"));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${ID}/revisions/0`));
  expect(await screen.findByTestId("superseded-banner", {}, SLOW)).toBeTruthy();
});

test("never stale: a cached 101-1 is not shown when the link names 101-1 and 101-2 exists", async () => {
  let current = invoiceDetail();
  let revisions = REVISIONS;
  let slow = false;
  server.use(
    http.get(apiUrl("/api/v1/o/:org/invoices/:id"), async () => {
      if (slow) await delay(400);
      return HttpResponse.json(current);
    }),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/revisions"), () => HttpResponse.json(revisions)),
    ...invoiceEndpoints(),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${ID}` });
  await screen.findByText("Invoice 101-1", {}, SLOW); // 101-1 is now in the cache

  // Someone revises it again; a push for 101-1 arrives and is opened within the stale time.
  current = invoiceDetail({ number_display: "101-2", revision: 2, total: "904.00", version: 4 });
  revisions = REVISED_TWICE;
  slow = true;
  await act(async () => {
    router.push(`/invoices/${ID}?revision=1`);
  });
  await screen.findByTestId("invoice-loading", {}, SLOW);
  expect(screen.queryByTestId("invoice-updated-banner")).toBeNull();
  const banner = await screen.findByTestId("invoice-updated-banner", {}, SLOW);
  expect(within(banner).getByText("Updated to 101-2")).toBeTruthy();
  expect(within(banner).getByText("View 101-1")).toBeTruthy();
  const headers = screen.getAllByTestId("invoice-header");
  expect(within(headers.at(-1)!).getByText("Invoice 101-2")).toBeTruthy();
});

test("a link to the current revision shows no banner", async () => {
  server.use(...invoiceEndpoints());
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${ID}?revision=1` });
  await screen.findByTestId("invoice-detail", {}, SLOW);
  expect(screen.queryByTestId("invoice-updated-banner")).toBeNull();
});

test("fr-CA: the banner in Canadian French", async () => {
  server.use(...invoiceEndpoints());
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/invoices/${ID}?revision=0`, locale: "fr-CA" });
  const banner = await screen.findByTestId("invoice-updated-banner", {}, SLOW);
  expect(within(banner).getByText("Mise à jour : 101-1")).toBeTruthy();
  expect(within(banner).getByText("Voir 101")).toBeTruthy();
});
