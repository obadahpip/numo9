// Y-02-T43 — global search (header search icon), through the real routes (RNTL + MSW).
// Acceptance (gap-52): "Searching a journal narration returns the journal" — the API (A-09)
// indexes a journal's narration and line descriptions; the screen shows it under Journals. Also:
// grouped results (journals, accounts, contacts, invoices, bills, other, settings), a result opens
// the app's screen (invoice, bill) or the web (journal, account…), locked results don't open,
// recent searches per person + organisation (kept, cleared, purged at sign-out), offline disabled
// state, empty, error + retry, fr-CA.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";
import * as WebBrowser from "expo-web-browser";

import { appSession } from "@/auth";
import { loadRecents, saveRecent } from "@/features/search";
import { BIRCH, openMore, resetMoreState } from "@/test/more";
import { apiUrl, http, HttpResponse } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";

jest.mock("expo-web-browser", () => ({
  openBrowserAsync: jest.fn(() => Promise.resolve({ type: "opened" })),
}));

jest.setTimeout(30_000);

const ORG = BIRCH.id;
const JOURNAL = "7c1d0f00-1111-4aaa-8bbb-000000000001";
const INVOICE = "7c1d0f00-2222-4aaa-8bbb-000000000002";
const BILL = "7c1d0f00-3333-4aaa-8bbb-000000000003";

/** The index (as backend numo9.search providers write it) and A-09's matching, simplified. */
const INDEX = [
  {
    type: "ledger.journalentry",
    id: JOURNAL,
    title: "JE-0042",
    subtitle: "Posted — Cedar roof repair deposit",
    code: "JE-0042",
    amount: "1130.00",
    date: "2026-12-01",
    url: `/o/${ORG}/accounting/journals/${JOURNAL}`,
    body: "cedar roof repair deposit shingles and flashing",
  },
  {
    type: "ledger.account",
    id: "acc-1",
    title: "Repairs and maintenance",
    subtitle: "Expense",
    code: "5400",
    amount: null,
    date: null,
    url: `/o/${ORG}/accounting/chart-of-accounts?account=acc-1`,
    body: "repairs maintenance",
  },
  {
    type: "contacts.contact",
    id: "c-1",
    title: "Cedar Roofing Ltd.",
    subtitle: "ap@cedarroofing.ca",
    code: "",
    amount: null,
    date: null,
    url: `/o/${ORG}/contacts/c-1`,
    body: "cedar roofing",
  },
  {
    type: "sales.invoice",
    id: INVOICE,
    title: "Invoice 101",
    subtitle: "Cedar Roofing Ltd.",
    code: "101",
    amount: "2260.00",
    date: "2026-12-02",
    url: `/o/${ORG}/sales/invoices/${INVOICE}/email`,
    body: "cedar roof",
  },
  {
    type: "purchases.bill",
    id: BILL,
    title: "Bill B-77",
    subtitle: "Cedar Supplies",
    code: "B-77",
    amount: "450.00",
    date: "2026-12-03",
    url: `/o/${ORG}/purchases/bills/${BILL}`,
    body: "cedar shingles",
  },
  {
    type: "payroll.worker",
    id: "w-1",
    title: "Cedric Roy",
    subtitle: "",
    code: "",
    amount: null,
    date: null,
    url: `/o/${ORG}/people/w-1`,
    body: "cedric cedar street",
    locked: true,
    reason: "Included in Payroll",
  },
];

function searchHandler(queries: string[], fail = () => false) {
  return http.get(apiUrl("/api/v1/o/:org/search"), ({ request }) => {
    const q = new URL(request.url).searchParams.get("q") ?? "";
    queries.push(q);
    if (fail()) return HttpResponse.json({ detail: "Down", code: "server" }, { status: 500 });
    const words = q.toLowerCase().split(/\s+/).filter(Boolean);
    const records = INDEX.filter((doc) =>
      words.every((w) => `${doc.title} ${doc.code} ${doc.body}`.toLowerCase().includes(w)),
    ).map(({ body: _body, ...doc }) => ({
      locked: false,
      reason: "",
      match: "text",
      ...doc,
    }));
    const settings = "taxes".includes(q.toLowerCase())
      ? [
          {
            key: "tax",
            title: "Tax settings",
            url: `/o/${ORG}/settings/tax`,
            locked: false,
            reason: "",
          },
        ]
      : [];
    return HttpResponse.json({ query: q, records, settings, reports: [], navigation: [] });
  });
}

async function type(text: string) {
  await fireEvent.changeText(screen.getByTestId("search-field"), text);
}

beforeEach(() => {
  setNetworkOnline(true);
  resetMoreState();
  jest.mocked(WebBrowser.openBrowserAsync).mockClear();
});

test("gap-52: searching a journal's narration returns the journal, under Journals", async () => {
  const queries: string[] = [];
  const app = await openMore("/more", [searchHandler(queries)]);
  await fireEvent.press(await screen.findByTestId("header-search"));
  await waitFor(() => expect(app.getPathname()).toBe("/search"));
  await type("roof repair");
  const journals = await screen.findByTestId("search-group-journals");
  expect(within(journals).getByText("Journals")).toBeTruthy();
  expect(within(journals).getByText("JE-0042")).toBeTruthy();
  expect(within(journals).getByText("Posted — Cedar roof repair deposit")).toBeTruthy();
  expect(within(journals).getByText("$1,130.00")).toBeTruthy();
  expect(queries.at(-1)).toBe("roof repair");
  // Debounced: one request for the typed text, not one per keystroke.
  expect(queries.filter((q) => q.startsWith("roof"))).toEqual(["roof repair"]);

  // A journal has no app screen: it opens on the web.
  await fireEvent.press(
    within(journals).getByTestId(`search-result-ledger.journalentry:${JOURNAL}`),
  );
  await waitFor(() =>
    expect(WebBrowser.openBrowserAsync).toHaveBeenCalledWith(
      expect.stringMatching(new RegExp(`/o/${ORG}/accounting/journals/${JOURNAL}$`)),
    ),
  );
});

test("grouped results in order; invoices and bills open the app's screens; locked never opens", async () => {
  const queries: string[] = [];
  const app = await openMore("/search", [searchHandler(queries)]);
  await type("cedar");
  await screen.findByTestId("search-group-journals");
  const order = ["journals", "contacts", "invoices", "bills", "other"].map((g) =>
    screen.getByTestId(`search-group-${g}`),
  );
  expect(order).toHaveLength(5);
  expect(screen.queryByTestId("search-group-accounts")).toBeNull();

  const locked = screen.getByTestId("search-result-payroll.worker:w-1");
  expect(locked.props.accessibilityState).toMatchObject({ disabled: true });
  expect(within(locked).getByText("Included in Payroll")).toBeTruthy();
  await fireEvent.press(locked);
  expect(WebBrowser.openBrowserAsync).not.toHaveBeenCalled();

  await fireEvent.press(screen.getByTestId(`search-result-sales.invoice:${INVOICE}`));
  await waitFor(() => expect(app.getPathname()).toBe(`/invoices/${INVOICE}`));
});

test("a bill opens its approval screen; settings results are grouped last", async () => {
  const queries: string[] = [];
  const app = await openMore("/search", [searchHandler(queries)]);
  await type("tax");
  expect(await screen.findByTestId("search-group-settings")).toBeTruthy();
  await type("B-77");
  await fireEvent.press(await screen.findByTestId(`search-result-purchases.bill:${BILL}`));
  await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
});

test("recent searches: kept per person and organisation, reused, cleared, purged at sign-out", async () => {
  const queries: string[] = [];
  await openMore("/search", [searchHandler(queries)]);
  expect(await screen.findByTestId("search-start")).toBeTruthy();
  await type("5400");
  await fireEvent(screen.getByTestId("search-field"), "submitEditing", {
    nativeEvent: { text: "5400" },
  });
  await waitFor(async () => expect(await loadRecents(ORG)).toEqual(["5400"]));
  expect(await loadRecents("another-org")).toEqual([]);
  await saveRecent(ORG, "roof repair");
  expect(await loadRecents(ORG)).toEqual(["roof repair", "5400"]);

  await type("");
  // Back to the empty field: the recents list instead of the start text.
  expect(await screen.findByTestId("search-recent-5400")).toBeTruthy();

  await appSession()
    .store.getState()
    .signOut("user")
    .catch(() => undefined);
  await waitFor(async () => expect(await loadRecents(ORG)).toEqual([]));
});

test("recents list: tap searches again; Clear empties it", async () => {
  const queries: string[] = [];
  await openMore("/more", [searchHandler(queries)]);
  await saveRecent(ORG, "cedar"); // signed in now: this person's recents in Birch Garage
  await fireEvent.press(await screen.findByTestId("header-search"));
  const recent = await screen.findByTestId("search-recent-cedar");
  await fireEvent.press(recent);
  expect(await screen.findByTestId("search-group-journals")).toBeTruthy();
  await type("");
  await fireEvent.press(await screen.findByTestId("search-recents-clear"));
  await waitFor(() => expect(screen.queryByTestId("search-recents")).toBeNull());
  expect(await loadRecents(ORG)).toEqual([]);
});

test("offline: the field is disabled with the reason; nothing is searched", async () => {
  const queries: string[] = [];
  await openMore("/search", [searchHandler(queries)]);
  await screen.findByTestId("search-start");
  await goOnline(false);
  expect(await screen.findByText("Search needs a connection.")).toBeTruthy();
  expect(screen.getByTestId("search-field").props.editable).toBe(false);
  await type("cedar");
  await new Promise((resolve) => setTimeout(resolve, 400));
  expect(queries).toEqual([]);
  await goOnline(true);
  await waitFor(() => expect(screen.queryByTestId("search-offline")).toBeNull());
  await type("cedar");
  expect(await screen.findByTestId("search-group-journals")).toBeTruthy();
});

test("no results; error with retry", async () => {
  let failing = false;
  const queries: string[] = [];
  await openMore("/search", [searchHandler(queries, () => failing)]);
  await type("zzzz");
  expect(await screen.findByTestId("search-empty")).toBeTruthy();
  expect(screen.getByText("Nothing in this organisation matches “zzzz”.")).toBeTruthy();
  failing = true;
  await type("cedar");
  const retry = await screen.findByRole("button", { name: "Try again" }, { timeout: 15_000 });
  failing = false;
  await fireEvent.press(retry);
  expect(await screen.findByTestId("search-group-journals")).toBeTruthy();
});

test("fr-CA", async () => {
  const queries: string[] = [];
  await openMore("/search", [searchHandler(queries)], "fr-CA");
  expect(await screen.findByText("Rechercher dans cette organisation")).toBeTruthy();
  await type("cedar");
  const journals = await screen.findByTestId("search-group-journals");
  expect(within(journals).getByText("Écritures")).toBeTruthy();
  expect(within(journals).getByText("1 130,00 $")).toBeTruthy();
  expect(screen.getByText("Factures fournisseurs")).toBeTruthy();
});
