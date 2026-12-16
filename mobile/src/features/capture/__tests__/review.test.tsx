// Y-02-T34: the capture review screen (/captures/:id) against the E-05 endpoints (MSW):
// confidence chips, gap-32 (a LOW field blocks Create until touched), duplicate warning and the
// "similar bill" confirmation, Create bill / Create expense / Attach to existing, reading / failed /
// handled states, offline "Needs connection", not found, and the push "Receipt ready to review"
// opening the screen.
import { fireEvent, screen, waitFor, within } from "@testing-library/react-native";

import { usePendingLink } from "@/links";
import { resetConnectivityForTests } from "@/net";
import { useShellPrefs } from "@/shell";
import { useOrgStore } from "@/state";
import { resetMockMMKV } from "@/test/mmkv";
import { apiUrl, http, HttpResponse, server } from "@/test/msw";
import { goOnline, setNetworkOnline } from "@/test/net";
import { tapPush } from "@/test/push";
import { ORG_IDS, organisation, renderApp, shellEndpoints, signedInSession } from "@/test/shell";

import type { Band, CaptureItem } from "../review/model";

jest.setTimeout(30_000);

const ORG = ORG_IDS.birch;
const ITEM = "c4c4c4c4-0000-4000-8000-000000000001";
const DOC = "d0c00000-0000-4000-8000-000000000001";
const SUPPLIER = "5a5a5a5a-0000-4000-8000-000000000001";
const BILL = "b1b1b1b1-0000-4000-8000-000000000042";
const EXISTING_BILL = "b1b1b1b1-0000-4000-8000-000000000007";
const base = `/api/v1/o/${ORG}/capture/items/${ITEM}`;

function field(name: string, value: string, band: Band) {
  return {
    name,
    value,
    raw_text: value,
    confidence: band === "high" ? "0.970" : band === "medium" ? "0.720" : "0.410",
    band,
    source: "ocr",
    corrected: false,
  };
}

function item(overrides: Partial<CaptureItem> = {}): CaptureItem {
  return {
    id: ITEM,
    document: { id: DOC, name: "Receipt 2026-12-16 10.42.00.jpg", mime: "image/jpeg", size: 1000 },
    status: "done",
    review_status: "pending",
    error_code: "",
    error_message: "",
    supplier: { id: SUPPLIER, name: "Canadian Tire" },
    summary: {
      supplier_name: "Canadian Tire",
      date: "2026-12-15",
      total: "45.20",
      currency: "CAD",
      invoice_number: "INV-88",
    },
    band: "low",
    created: null,
    fields: [
      field("supplier_name", "Canadian Tire", "high"),
      field("invoice_number", "INV-88", "high"),
      field("date", "2026-12-15", "medium"),
      field("total", "45.20", "low"),
      // tax_total not read → low (must be entered or confirmed)
    ],
    supplier_match: { match: "bn", candidates: [] },
    notes: [],
    duplicates: { existing: null, suspects: [] },
    document_date: "2026-12-15",
    ...overrides,
  };
}

interface Calls {
  confirm: Record<string, unknown>[];
  attach: Record<string, unknown>[];
  dismiss: number;
  retry: number;
}

function endpoints(
  current: () => CaptureItem,
  calls: Calls,
  confirmAnswer?: (body: Record<string, unknown>) => Response,
) {
  return [
    http.get(apiUrl(base), () => HttpResponse.json(current())),
    http.post(apiUrl(`${base}/confirm`), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>;
      calls.confirm.push(body);
      if (confirmAnswer) return confirmAnswer(body);
      const kind = body.kind as string;
      return HttpResponse.json(
        { item: current(), created: { kind, id: BILL, url: `/o/${ORG}/purchases/bills/${BILL}` } },
        { status: 201 },
      );
    }),
    http.post(apiUrl(`${base}/dismiss`), () => {
      calls.dismiss += 1;
      return HttpResponse.json(current());
    }),
    http.post(apiUrl(`${base}/retry`), () => {
      calls.retry += 1;
      return HttpResponse.json(current(), { status: 202 });
    }),
    http.post(apiUrl(`/api/v1/o/${ORG}/files/attachments`), async ({ request }) => {
      calls.attach.push((await request.json()) as Record<string, unknown>);
      return HttpResponse.json({ id: "att-1" }, { status: 201 });
    }),
    http.get(apiUrl(`/api/v1/o/${ORG}/contacts`), () =>
      HttpResponse.json({ results: [{ id: SUPPLIER, display_name: "Canadian Tire" }], count: 1 }),
    ),
    http.get(apiUrl(`/api/v1/o/${ORG}/bills`), () =>
      HttpResponse.json({
        results: [
          {
            id: EXISTING_BILL,
            number: "B-0007",
            supplier: { id: SUPPLIER, name: "Canadian Tire" },
            supplier_invoice_no: "INV-88",
            date: "2026-12-15",
            total: "45.20",
            status: "draft",
            status_label: "Draft",
          },
        ],
      }),
    ),
    // Where the screen goes after creating (other features' screens).
    http.get(apiUrl(`/api/v1/o/${ORG}/bills/:id`), () => HttpResponse.json({}, { status: 404 })),
  ];
}

let calls: Calls;

beforeEach(() => {
  resetMockMMKV();
  resetConnectivityForTests();
  setNetworkOnline(true);
  useOrgStore.getState().clear();
  useShellPrefs.getState().clear();
  usePendingLink.setState({ path: null });
  useOrgStore.getState().setActiveOrg(ORG, "owner");
  server.use(...shellEndpoints({ organisations: [organisation()] }));
  calls = { confirm: [], attach: [], dismiss: 0, retry: 0 };
});

async function open(
  current: () => CaptureItem,
  confirmAnswer?: (body: Record<string, unknown>) => Response,
) {
  server.use(...endpoints(current, calls, confirmAnswer));
  const { session } = await signedInSession();
  const app = await renderApp({ session, initialUrl: `/captures/${ITEM}` });
  await screen.findByTestId("capture-review", {}, { timeout: 10_000 });
  return app;
}

const submit = () => screen.getByTestId("capture-review-submit");

test("confidence chips; a LOW field blocks Create until it is touched (gap-32), then a draft bill", async () => {
  const app = await open(() => item());
  expect(
    within(screen.getByTestId("capture-field-supplier")).getByText("High confidence"),
  ).toBeTruthy();
  expect(
    within(screen.getByTestId("capture-field-date")).getByText("Medium confidence"),
  ).toBeTruthy();
  expect(
    within(screen.getByTestId("capture-field-total")).getByText("Low confidence"),
  ).toBeTruthy();
  expect(within(screen.getByTestId("capture-field-tax")).getByText("Low confidence")).toBeTruthy();
  expect(screen.getByText("2 fields to check before you create anything")).toBeTruthy();

  // Blocked, with the reason read to the person; pressing does nothing.
  expect(submit().props.accessibilityState).toMatchObject({ disabled: true });
  expect(submit().props.accessibilityHint).toBe("Check the 2 highlighted fields first");
  await fireEvent.press(submit());
  expect(screen.queryByText("Create this draft bill?")).toBeNull();

  // "Looks right" on the total; typing the tax touches it.
  await fireEvent.press(screen.getByTestId("capture-field-total-confirm"));
  expect(screen.getByText("1 field to check before you create anything")).toBeTruthy();
  expect(submit().props.accessibilityState).toMatchObject({ disabled: true });
  await fireEvent.changeText(screen.getByTestId("capture-review-tax"), "5.20");
  expect(await screen.findByText("Every highlighted field is checked.")).toBeTruthy();
  await waitFor(() => expect(submit().props.accessibilityState?.disabled).toBeFalsy());

  await fireEvent.press(submit());
  const sheet = await screen.findByTestId("capture-review-confirm");
  expect(within(sheet).getByText("Create this draft bill?")).toBeTruthy();
  expect(within(sheet).getByText("$45.20")).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Create draft bill"));

  await waitFor(() => expect(calls.confirm).toHaveLength(1));
  expect(calls.confirm[0]).toEqual({
    kind: "bill",
    supplier: SUPPLIER,
    supplier_name: "Canadian Tire",
    invoice_number: "INV-88",
    date: "2026-12-15",
    total: "45.20",
    tax_total: "5.20",
    currency: "CAD",
    acknowledge_similar: false,
  });
  await waitFor(() => expect(app.getPathname()).toBe(`/bills/${BILL}`));
});

test("duplicate warning, and a 'similar bill' refusal asks before creating anyway", async () => {
  await open(
    () =>
      item({
        fields: [
          field("supplier_name", "Canadian Tire", "high"),
          field("date", "2026-12-15", "high"),
          field("total", "45.20", "high"),
          field("tax_total", "5.20", "high"),
        ],
        duplicates: {
          existing: {
            id: EXISTING_BILL,
            number: "B-0007",
            supplier_invoice_no: "INV-88",
            date: "2026-12-15",
            total: "45.20",
            status: "draft",
            url: "/x",
          },
          suspects: [],
        },
      }),
    (body) =>
      body.acknowledge_similar
        ? HttpResponse.json(
            { item: {}, created: { kind: "bill", id: BILL, url: "/x" } },
            { status: 201 },
          )
        : HttpResponse.json(
            {
              code: "capture.duplicate.similar",
              detail: "Looks like a bill already entered.",
              suspects: [
                { id: EXISTING_BILL, message: "B-0007 — Canadian Tire, $45.20 on Dec 15, 2026" },
              ],
            },
            { status: 409 },
          ),
  );
  expect(screen.getByText("Possible duplicate")).toBeTruthy();
  expect(screen.getByText("Bill B-0007 already has supplier invoice no. INV-88.")).toBeTruthy();
  await fireEvent.press(submit());
  await fireEvent.press(
    within(await screen.findByTestId("capture-review-confirm")).getByText("Create draft bill"),
  );
  expect(await screen.findByText("Looks like a bill already entered")).toBeTruthy();
  expect(screen.getByText(/B-0007 — Canadian Tire/)).toBeTruthy();
  await fireEvent.press(screen.getByText("It's a different bill — create it"));
  await waitFor(() => expect(calls.confirm).toHaveLength(2));
  expect(calls.confirm[1]).toMatchObject({ acknowledge_similar: true });
});

test("Create expense makes a draft expense claim", async () => {
  const app = await open(() =>
    item({
      fields: [
        field("supplier_name", "Tim Hortons", "high"),
        field("date", "2026-12-15", "high"),
        field("total", "8.75", "high"),
        field("tax_total", "1.01", "high"),
      ],
      supplier: null,
      supplier_match: {},
    }),
  );
  await fireEvent.press(screen.getByText("Create expense"));
  await fireEvent.press(submit());
  await fireEvent.press(
    within(await screen.findByTestId("capture-review-confirm")).getByText(
      "Create draft expense claim",
    ),
  );
  await waitFor(() => expect(calls.confirm).toHaveLength(1));
  expect(calls.confirm[0]).toMatchObject({
    kind: "expense",
    supplier_name: "Tim Hortons",
    total: "8.75",
  });
  expect(calls.confirm[0]).not.toHaveProperty("create_supplier");
  await waitFor(() => expect(app.getPathname()).toBe(`/expense-claims/${BILL}`));
});

test("Attach to existing: the receipt is attached to the chosen bill and leaves the inbox", async () => {
  const app = await open(() => item());
  await fireEvent.press(screen.getByText("Attach to existing"));
  await fireEvent.press(await screen.findByTestId(`capture-review-bill-${EXISTING_BILL}`));
  const sheet = await screen.findByTestId("capture-review-attach-confirm");
  expect(within(sheet).getByText("Attach to bill B-0007?")).toBeTruthy();
  await fireEvent.press(within(sheet).getByText("Attach receipt"));
  await waitFor(() => expect(calls.dismiss).toBe(1));
  expect(calls.attach).toEqual([
    { document: DOC, record_type: "purchases.Bill", record_id: EXISTING_BILL },
  ]);
  await waitFor(() => expect(app.getPathname()).toBe(`/bills/${EXISTING_BILL}`));
});

test("still reading → 'Reading the receipt…'; read failed → reason, Read again, manual form", async () => {
  let current = item({ status: "running", fields: [] });
  server.use(...endpoints(() => current, calls));
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/captures/${ITEM}` });
  expect(await screen.findByText("Reading the receipt…", {}, { timeout: 10_000 })).toBeTruthy();

  current = item({
    status: "failed",
    fields: [],
    error_message: "This PDF is locked with a password. Ask the sender for an unlocked copy.",
    supplier: null,
    supplier_match: {},
  });
  // the screen refreshes by itself while reading
  expect(await screen.findByTestId("capture-review-failed", {}, { timeout: 8000 })).toBeTruthy();
  expect(
    screen.getByText("This PDF is locked with a password. Ask the sender for an unlocked copy."),
  ).toBeTruthy();
  expect(screen.getByText("4 fields to check before you create anything")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("capture-review-retry"));
  await waitFor(() => expect(calls.retry).toBe(1));
});

test("already handled: says what was created", async () => {
  server.use(
    ...endpoints(
      () => item({ review_status: "confirmed", created: { kind: "bill", id: BILL, url: "/x" } }),
      calls,
    ),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/captures/${ITEM}` });
  expect(
    await screen.findByText("This receipt was already confirmed", {}, { timeout: 10_000 }),
  ).toBeTruthy();
  expect(screen.getByText("A draft bill was made from it.")).toBeTruthy();
});

test("offline: Create needs a connection", async () => {
  await open(() =>
    item({
      fields: [
        field("supplier_name", "Canadian Tire", "high"),
        field("date", "2026-12-15", "high"),
        field("total", "45.20", "high"),
        field("tax_total", "5.20", "high"),
      ],
    }),
  );
  await waitFor(() => expect(submit().props.accessibilityState?.disabled).toBeFalsy());
  await goOnline(false);
  await waitFor(() => expect(submit().props.accessibilityState).toMatchObject({ disabled: true }));
  expect(submit().props.accessibilityHint).toBe("Needs connection");
  await goOnline(true); // the query layer's online state is global: leave it online
});

test("another organisation's item: Not found in this organisation", async () => {
  server.use(
    http.get(apiUrl(base), () =>
      HttpResponse.json(
        { detail: "There's no capture item with this id in this organisation.", code: "not_found" },
        { status: 404 },
      ),
    ),
  );
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/captures/${ITEM}` });
  expect(await screen.findByTestId("not-found-state", {}, { timeout: 10_000 })).toBeTruthy();
  expect(screen.getByText("Not found in this organisation")).toBeTruthy();
});

test("the push 'Receipt ready to review' opens the review", async () => {
  server.use(...endpoints(() => item(), calls));
  const { session } = await signedInSession();
  const app = await renderApp({ session });
  await waitFor(() => expect(app.getPathname()).toBe("/home"), { timeout: 10_000 });
  await tapPush({
    title: "Receipt ready to review",
    data: {
      link: `/o/${ORG}/purchases/capture/${ITEM}`,
      event: "capture.item.ready",
      organisation: ORG,
    },
  });
  await waitFor(() => expect(app.getPathname()).toBe(`/captures/${ITEM}`));
  expect(await screen.findByTestId("capture-review")).toBeTruthy();
});

test("Y-02-T47 fr-CA: date and amount in Canadian French, bill = facture fournisseur", async () => {
  server.use(...endpoints(() => item(), calls));
  const { session } = await signedInSession();
  await renderApp({ session, initialUrl: `/captures/${ITEM}`, locale: "fr-CA" });
  await screen.findByTestId("capture-review", {}, { timeout: 10_000 });
  expect(within(screen.getByTestId("capture-field-date")).getByText("15 déc. 2026")).toBeTruthy();
  expect(within(screen.getByTestId("capture-field-total")).getByDisplayValue("45,20")).toBeTruthy();
  expect(screen.getByText("Créer une facture fournisseur")).toBeTruthy();
  expect(screen.getByText("Créer la facture fournisseur en brouillon")).toBeTruthy();
  expect(screen.getByText("2 champs à vérifier avant de créer quoi que ce soit")).toBeTruthy();
});
